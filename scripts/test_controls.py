#!/usr/bin/env python3
"""Isolated behavioral checks. Never targets the operator's real runs."""
from __future__ import annotations
import argparse
from functools import partial
import contextlib
import datetime as dt
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import unittest
from unittest import mock

sys.dont_write_bytecode = True
import tasker
from scaffold import install
from test_quality import seed_reviews, setup_workspace

SOURCE = Path(__file__).resolve().parent.parent
WINDOWS = os.name == "nt"
WORKSPACE = Path.cwd() / "work"


def interrupt_removal(path, *, remove_marker=False):
    if remove_marker:
        (path / '.run.json').unlink()
    (path / 'DRAFT.md').unlink()
    raise OSError('Injected interruption during recursive removal')


class Controls(unittest.TestCase):
    def test_inventory_accepts_a_file_edited_before_the_read(self):
        folder = self.base / "edited"
        folder.mkdir()
        path = folder / "request.txt"
        path.write_bytes(b"draft")
        time.sleep(0.05)  # Separate creation and modification on Windows.
        path.write_bytes(b"reviewed")
        self.assertEqual(tasker.inventory(folder)["files"]["request.txt"]["sha256"],
                         tasker.digest(b"reviewed"))

    def test_inventory_rejects_handle_metadata_change_during_read(self):
        folder = self.base / "changed"
        folder.mkdir()
        path = folder / "request.txt"
        path.write_bytes(b"stable bytes")
        original = path.stat()
        changed = mock.Mock(wraps=original, st_ctime_ns=original.st_ctime_ns + 1)
        with mock.patch.object(os, "fstat", side_effect=[original, changed]):
            with self.assertRaisesRegex(tasker.SafetyError, "metadata changed"):
                tasker.inventory(folder)

    def test_archive_tampering_during_partial_removal(self):
        first = self.start()
        args = self.cleanup_args('archive', [first])
        token = self.cli(*args)['confirmation_token']
        with mock.patch.object(tasker, 'remove_run', side_effect=interrupt_removal):
            result = self.direct(*args, '--confirm', token, code=2)
        folder = self.root / 'runs' / first
        remaining = tasker.inventory(folder)
        (self.root / result['archives'][first]).write_bytes(b'corrupt')
        retry = self.cli(*args, '--confirm', token, code=2)
        self.assertIsNone(retry['new_run_started'])
        self.assertEqual(remaining, tasker.inventory(folder))

    workspace = WORKSPACE
    setUp = setup_workspace

    def cli(self, *args, code=0, root=None):
        root = root or self.root
        proc = subprocess.run([sys.executable, "-B", str(root / "scripts/tasker.py"), *args],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        return json.loads(proc.stdout)

    def direct(self, *args, code=0):
        # Same documented parser/main as CLI, allowing failure injection at a narrow boundary.
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            actual = tasker.main(list(args), root=self.root)
        self.assertEqual(actual, code, stream.getvalue())
        return json.loads(stream.getvalue())

    def start(self, title="Fixture", action=None):
        args = ["start", "--request", title, "--title", title]
        if action:
            args += ["--action", action]
        return self.cli(*args)["new_run_started"]

    @staticmethod
    def cleanup_args(action, ids=None, all_runs=False):
        result = ["start", "--request", "Next request", "--action", action]
        return result + (["--all"] if all_runs else ["--ids", *ids])

    def confirm(self, args, code=0):
        preview = self.cli(*args)
        result = self.cli(*args, "--confirm", preview["confirmation_token"], code=code)
        return preview, result

    def test_index_drift(self):
        args = ("resume", "--id", self.start(), "--indexed")
        self.cli(*args, code=2)
        brief = self.cli(*args, "--summary")
        self.assertTrue(brief["root_decisions"]["index_current"])
        self.assertNotIn("text", brief["root_decisions"])
        self.assertIn("text", brief["run_decisions"])
        for name in ("docs/DECISIONS.md", "DECISIONS.md"):
            path = self.root / name
            old = path.read_bytes()
            path.write_bytes(old + b" amended")
            entry = self.cli(*args, "--summary")["root_decisions"]
            self.assertFalse(entry["index_current"])
            self.assertIn("text", entry)
            path.write_bytes(old)

    def test_resume_summary(self):
        run = self.start()
        args = ("resume", "--id", run)
        before = tasker.inventory(self.root)
        full = self.cli(*args)
        brief = self.cli(*args, "--summary")
        known = []
        for scope in ("root", "run"):
            key = scope + "_decisions"
            self.assertEqual(brief[key]["text"].splitlines(), full[key].splitlines())
            known.extend([f"--known-{scope}-sha256", brief[key]["sha256"]])
        again = self.cli(*args, "--summary", *known)
        for key in ("root_decisions", "run_decisions"):
            self.assertNotIn("text", again[key])
        for key in ("snapshot", "claim_evidence", "change_history"):
            self.assertNotIn(key, brief["state"])
            self.assertEqual(brief["state"][key + "_count"], len(full["state"][key]))
        for key in ("current_review", "current_claims", "changed_since_checkpoint", "read_next"):
            self.assertEqual(again[key], full[key])
        self.assertEqual(before, tasker.inventory(self.root))
        path = self.root / "runs" / run / "DECISIONS.md"
        path.write_text("Updated Ω", encoding="utf-8")
        changed = self.cli(*args, "--summary", *known)
        self.assertEqual(changed["run_decisions"]["text"], "Updated Ω")
        self.assertNotIn("text", changed["root_decisions"])
        self.assertTrue(changed["changed_since_checkpoint"])
        self.assertIn("text", self.cli(*args, "--summary", "--known-root-sha256", "bad")["root_decisions"])

    def test_incomplete_template_leaves_destination_untouched(self):
        (self.root / "scripts/quality.py").unlink()
        destination = self.base / "fresh"
        with self.assertRaises(tasker.SafetyError):
            install(self.root, destination)
        self.assertFalse(destination.exists())

    def test_list_is_read_only(self):
        self.start()
        before = tasker.inventory(self.root)
        result = self.cli("list")
        self.assertEqual(len(result["active_runs"]), 1)
        self.assertEqual(before, tasker.inventory(self.root))

    def test_unicode_title_and_decisions_round_trip_through_cli(self):
        title = "Local files \u2014 \u5e74\u5ea6\u5831\u544a"
        run_id = self.start(title)
        listed = self.cli("list")
        self.assertEqual(listed["active_runs"][0]["title"], title)
        decision = self.root / "runs" / run_id / "DECISIONS.md"
        decision.write_text("# LOCAL-UNICODE\nOwner: \u201cKeep originals\u201d; \u4fdd\u7559\u539f\u6587\u4ef6.\n", encoding="utf-8")
        resumed = self.cli("resume", "--id", run_id)
        self.assertEqual(resumed["state"]["title"], title)
        self.assertIn("\u4fdd\u7559\u539f\u6587\u4ef6", resumed["run_decisions"])

    def test_start_menu_keep_cancel(self):
        first = self.start()
        before = tasker.inventory(self.root)
        menu = self.cli("start", "--request", "Second")
        self.assertIsNone(menu["new_run_started"])
        self.assertEqual(menu["choices"], ["archive", "delete", "keep", "cancel"])
        self.assertEqual(before, tasker.inventory(self.root))
        self.cli("start", "--action", "cancel")
        self.assertEqual(before, tasker.inventory(self.root))
        second = self.start("Second", "keep")
        self.assertNotEqual(first, second)
        self.assertEqual(len(self.cli("list")["active_runs"]), 2)

    def test_input_preservation_and_zero_blank(self):
        source = self.base / "inventory.csv"
        raw = b"item,count\nBolts,0\nNuts,\n"
        source.write_bytes(raw)
        result = self.cli("start", "--request", "Inventory report", "--input", str(source))
        folder = self.root / "runs" / result["new_run_started"]
        self.assertEqual((folder / "inputs/001-inventory.csv").read_bytes(), raw)
        sources = tasker.read_json(folder / "sources.json")
        self.assertEqual(sources[1]["inventory"]["sha256"], tasker.digest(raw))
        self.assertEqual(sources[1]["external_location"], str(source))

    def test_request_file_and_directory_input(self):
        request = self.base / "request.txt"
        request.write_text("Define a procedure.\nPreserve handoffs.\n", encoding="utf-8")
        source = self.base / "input-folder"
        (source / "empty").mkdir(parents=True)
        (source / "note.txt").write_text("Evidence", encoding="utf-8")
        result = self.cli("start", "--request-file", str(request), "--input", str(source))
        folder = self.root / "runs" / result["new_run_started"]
        self.assertEqual((folder / "REQUEST.md").read_bytes(), request.read_bytes())
        self.assertEqual(tasker.inventory(source), tasker.inventory(folder / "inputs/001-input-folder"))

    def test_new_process_resume_checkpoint_and_local_decision(self):
        first, second = self.start(), self.start("Other", "keep")
        folder = self.root / "runs" / first
        decision = folder / "DECISIONS.md"
        decision.write_text("# RUN-LOCAL-1\nOwner: exclude prices. Reason not supplied.\n", encoding="utf-8")
        other_before = tasker.inventory(self.root / "runs" / second)
        self.cli("checkpoint", "--id", first, "--stage", "review", "--completed", "Draft saved",
                 "--pending", "Fresh review", "--next", "Collect observations", "--decision-ref", "RUN-LOCAL-1")
        resumed = self.cli("resume", "--id", first)
        self.assertEqual(resumed["state"]["stage"], "review")
        self.assertIn("RUN-LOCAL-1", resumed["run_decisions"])
        self.assertNotIn("RUN-LOCAL-1", resumed["root_decisions"])
        self.assertEqual(resumed["changed_since_checkpoint"], [])
        self.assertEqual(other_before, tasker.inventory(self.root / "runs" / second))

    def test_unexplained_changes_stay_in_audit(self):
        run_id = self.start()
        (self.root / "runs" / run_id / "DRAFT.md").write_text("Edited draft", encoding="utf-8")
        resumed = self.cli("resume", "--id", run_id)
        self.assertIn({"path": "DRAFT.md", "change": "modified"}, resumed["changed_since_checkpoint"])
        self.cli("checkpoint", "--id", run_id, "--stage", "review", "--next", "Review")
        state = self.cli("resume", "--id", run_id)["state"]
        self.assertEqual(state["unexplained_changes"][0]["reason"], "reason not supplied")

    def test_renamed_folder_list_start_resume(self):
        first = self.start()
        renamed = self.base / "A renamed tasker"
        self.root.rename(renamed)
        self.root = renamed
        self.assertEqual(self.cli("list")["active_runs"][0]["id"], first)
        second = self.start("Second", "keep")
        self.assertEqual(self.cli("resume", "--id", second)["state"]["id"], second)

    def test_selected_archive_verified_and_recoverable(self):
        first, second = self.start(), self.start("Other", "keep")
        before = tasker.inventory(self.root / "runs" / first)
        other_before = tasker.inventory(self.root / "runs" / second)
        _, result = self.confirm(self.cleanup_args("archive", [first]))
        self.assertFalse((self.root / "runs" / first).exists())
        archive = result["archives"][first]
        self.assertTrue(result["new_run_started"])
        tasker.verify_zip(self.root / archive, before)
        recovered = self.cli("recover", "--archive", Path(archive).name)["recovered_run"]
        record = tasker.read_json(self.root / ".control" / ("recovered-" + recovered + ".json"))
        self.assertEqual(before, record["before_reidentification"])
        self.assertEqual(other_before, tasker.inventory(self.root / "runs" / second))

    def test_selected_delete_preserves_unrelated(self):
        first, second = self.start(), self.start("Other", "keep")
        unrelated = self.root / "runs" / "personal-folder"
        unrelated.mkdir()
        (unrelated / "keep.txt").write_text("Keep", encoding="utf-8")
        protected = {name: tasker.inventory(self.root / name) for name in ("scripts", "archives", "references")}
        _, result = self.confirm(self.cleanup_args("delete", [first]))
        self.assertFalse((self.root / "runs" / first).exists())
        self.assertTrue((self.root / "runs" / second).exists())
        self.assertTrue((unrelated / "keep.txt").exists())
        self.assertTrue(result["new_run_started"])
        for name, before in protected.items():
            self.assertEqual(before, tasker.inventory(self.root / name))

    def test_delete_all_preserves_run_created_after_preview(self):
        first, second = self.start(), self.start("Second", "keep")
        args = self.cleanup_args("delete", all_runs=True)
        preview = self.cli(*args)
        late = self.start("After preview", "keep")
        result = self.cli(*args, "--confirm", preview["confirmation_token"])
        self.assertFalse((self.root / "runs" / first).exists())
        self.assertFalse((self.root / "runs" / second).exists())
        self.assertTrue((self.root / "runs" / late).exists())
        self.assertEqual(len(result["results"]), 2)

    def test_late_edit_preserves_run(self):
        first = self.start()
        args = self.cleanup_args("delete", [first])
        preview = self.cli(*args)
        (self.root / "runs" / first / "DRAFT.md").write_text("Late edit", encoding="utf-8")
        result = self.cli(*args, "--confirm", preview["confirmation_token"], code=2)
        self.assertIsNone(result["new_run_started"])
        self.assertIn("changed", result["results"][first])
        self.assertTrue((self.root / "runs" / first).exists())

    def test_stale_confirmation_and_scope_mismatch(self):
        first = self.start()
        args = self.cleanup_args("delete", [first])
        preview = self.cli(*args)
        token = preview["confirmation_token"]
        wrong = ["start", "--request", "Wrong request", "--action", "delete", "--ids", first, "--confirm", token]
        self.cli(*wrong, code=2)
        planfile = tasker.plan_path(self.root, token)
        plan = tasker.read_json(planfile)
        plan["expires_at"] = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=1)).isoformat()
        tasker.atomic_json(planfile, plan)
        result = self.cli(*args, "--confirm", token, code=2)
        self.assertIn("Stale", result["error"])
        self.assertTrue((self.root / "runs" / first).exists())

    def test_failed_archive_verification_preserves_active(self):
        first = self.start()
        args = self.cleanup_args("archive", [first])
        preview = self.cli(*args)
        with mock.patch.object(tasker, "verify_zip", side_effect=tasker.SafetyError("Injected verification failure")):
            result = self.direct(*args, "--confirm", preview["confirmation_token"], code=2)
        self.assertTrue((self.root / "runs" / first).exists())
        self.assertIsNone(result["new_run_started"])

    def test_interruption_after_publication_retry_and_replay(self):
        first = self.start()
        args = self.cleanup_args("archive", [first])
        preview = self.cli(*args)
        token = preview["confirmation_token"]
        with mock.patch.object(tasker, "remove_run", side_effect=OSError("Interrupted before active cleanup")):
            result = self.direct(*args, "--confirm", token, code=2)
        self.assertTrue((self.root / "runs" / first).exists())
        archive = self.root / result["archives"][first]
        archive_before = archive.read_bytes()
        retry = self.cli(*args, "--confirm", token)
        self.assertEqual(archive_before, archive.read_bytes())
        replay = self.cli(*args, "--confirm", token)
        self.assertEqual(retry["new_run_started"], replay["new_run_started"])
        self.assertEqual(len(self.cli("list")["active_runs"]), 1)

    def test_changed_active_after_archive_publication_preserved(self):
        first = self.start()
        args = self.cleanup_args("archive", [first])
        preview = self.cli(*args)
        token = preview["confirmation_token"]
        with mock.patch.object(tasker, "remove_run", side_effect=OSError("Interrupted")):
            self.direct(*args, "--confirm", token, code=2)
        folder = self.root / "runs" / first
        (folder / "DRAFT.md").write_text("New material", encoding="utf-8")
        result = self.cli(*args, "--confirm", token, code=2)
        self.assertIsNone(result["new_run_started"])
        self.assertEqual((folder / "DRAFT.md").read_text(encoding="utf-8"), "New material")

    def test_tampered_published_archive_preserves_active(self):
        first = self.start()
        args = self.cleanup_args("archive", [first])
        preview = self.cli(*args)
        token = preview["confirmation_token"]
        with mock.patch.object(tasker, "remove_run", side_effect=OSError("Interrupted")):
            result = self.direct(*args, "--confirm", token, code=2)
        archive = self.root / result["archives"][first]
        archive.write_bytes(b"Corrupted")
        self.cli(*args, "--confirm", token, code=2)
        self.assertTrue((self.root / "runs" / first).exists())

    def test_path_traversal_unmanaged_folder_and_bad_archive(self):
        first = self.start()
        self.cli("resume", "--id", "../archives", code=2)
        self.cli("start", "--request", "Next", "--action", "delete", "--ids", "../scripts", code=2)
        fake = "run-20261209-000000000000"
        (self.root / "runs" / fake).mkdir()
        self.cli("start", "--request", "Next", "--action", "delete", "--ids", fake, code=2)
        self.cli("recover", "--archive", "../outside.zip", code=2)
        self.assertTrue((self.root / "runs" / first).exists())

    def test_windows_reparse_flag_without_symlink_mode(self):
        path = mock.Mock()
        path.lstat.return_value = mock.Mock(st_mode=0o100644, st_file_attributes=0x420)
        self.assertTrue(tasker.linked(path))

    def test_link_rejection(self):
        first = self.start()
        folder = self.root / "runs" / first
        external = self.base / "external.txt"
        external.write_text("Protected", encoding="utf-8")
        link = folder / "redirect.txt"
        try:
            os.symlink(external, link)
        except OSError:
            if not WINDOWS:
                raise
        else:
            try:
                result = self.cli("start", "--request", "Next", "--action", "delete", "--ids", first, code=2)
                self.assertIn("link/reparse", result["error"])
                self.assertEqual(external.read_text(encoding="utf-8"), "Protected")
            finally:
                link.unlink()

        # Exercise a directory redirect independently, even with file-link privileges.
        external_dir = self.base / "external-dir"
        external_dir.mkdir()
        (external_dir / "keep.txt").write_text("Protected", encoding="utf-8")
        junction = folder / "redirect-dir"
        if WINDOWS:
            proc = subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(external_dir)],
                                  capture_output=True, text=True)
            if proc.returncode:
                self.fail("Could not create a disposable link/junction fixture: " + proc.stdout + proc.stderr)
        else:
            os.symlink(external_dir, junction, target_is_directory=True)
        try:
            result = self.cli("start", "--request", "Next", "--action", "delete", "--ids", first, code=2)
            self.assertIn("link/reparse", result["error"])
            self.assertTrue((external_dir / "keep.txt").exists())
        finally:
            if WINDOWS:
                os.rmdir(junction)
            else:
                junction.unlink()

    def test_conflicting_writes_and_dead_lock_recovery(self):
        first = self.start()
        with tasker.writer(self.root):
            self.cli("start", "--request", "Conflict", "--action", "keep", code=2)
            locked = self.cli("unlock")
            self.assertTrue(locked["local_process_alive"])
            self.cli("unlock", "--confirm", locked["record"]["token"], code=2)
        token = "e" * 32
        with subprocess.Popen([sys.executable, "-B", "-c", "pass"]) as child:
            child.wait()
        tasker.atomic_json(self.root / ".control/write.lock",
                           {"token": token, "pid": child.pid, "host": socket.gethostname(), "time": tasker.now()})
        self.cli("unlock", "--confirm", token)
        self.assertEqual(self.cli("resume", "--id", first)["state"]["id"], first)

    def test_reapply_scaffold_preserves_all_material(self):
        first = self.start()
        _, archived = self.confirm(self.cleanup_args("archive", [first]))
        for relative in ("TASKER.md", "DECISIONS.md", "references/README.md"):
            path = self.root / relative
            path.write_text(path.read_text(encoding="utf-8") + "\nUser edit preserved.\n", encoding="utf-8")
        (self.root / "runs" / archived["new_run_started"] / "DECISIONS.md").write_text("Local decision", encoding="utf-8")
        before = tasker.inventory(self.root)
        result = install(SOURCE, self.root)
        self.assertIn("TASKER.md", result["different_preserved"])
        self.assertEqual(before, tasker.inventory(self.root))

    def test_completion_and_validation_claims_are_separate(self):
        first = self.start()
        base = ["checkpoint", "--id", first, "--stage", "complete", "--next", "Owner review"]
        self.cli(*base, code=2)
        folder = self.root / "runs" / first
        (folder / "SOLUTION.md").write_text("Scope\n1. R-001: Preserve input. AC-001: bytes match.\n", encoding="utf-8")
        self.cli(*base, "--output", "SOLUTION.md", "--review-complete", code=2)
        seed_reviews(self, first)
        self.cli(*base, "--output", "SOLUTION.md", "--review-complete", "--evidence", "review/access.json")
        state = self.cli("resume", "--id", first)["state"]
        self.assertTrue(state["review_complete"])
        self.assertFalse(state["owner_approved"])
        self.assertFalse(state["user_validated"])

    def test_reopening_retains_history_and_resets_current_claims(self):
        first = self.start()
        folder = self.root / "runs" / first
        (folder / "SOLUTION.md").write_text("Reviewed fixture requirements", encoding="utf-8")
        seed_reviews(self, first)
        self.cli("checkpoint", "--id", first, "--stage", "complete", "--next", "Handoff",
                 "--output", "SOLUTION.md", "--review-complete", "--owner-approved",
                 "--evidence", "review/execution.md")
        (folder / "REQUEST.md").write_text("Corrected source", encoding="utf-8")
        self.cli("checkpoint", "--id", first, "--stage", "review", "--next", "Review changed source")
        state = self.cli("resume", "--id", first)["state"]
        self.assertFalse(state["review_complete"])
        self.assertFalse(state["owner_approved"])
        self.assertTrue(state["claim_evidence"][0]["owner_approved"])

    def test_confirmation_cannot_change_action_or_scope(self):
        first, second = self.start(), self.start("Second", "keep")
        args = self.cleanup_args("delete", [first])
        token = self.cli(*args)["confirmation_token"]
        self.cli("start", "--request", "Next request", "--action", "archive", "--ids", first,
                 "--confirm", token, code=2)
        self.cli("start", "--request", "Next request", "--action", "delete", "--ids", second,
                 "--confirm", token, code=2)
        all_args = self.cleanup_args("delete", all_runs=True)
        token = self.cli(*all_args)["confirmation_token"]
        self.cli(*all_args, "--ids", second, "--confirm", token, code=2)
        self.assertEqual(len(self.cli("list")["active_runs"]), 2)

    def test_partial_cleanup_reports_each_run_and_does_not_start(self):
        first, second = self.start(), self.start("Second", "keep")
        args = self.cleanup_args("archive", [first, second])
        token = self.cli(*args)["confirmation_token"]
        (self.root / "runs" / second / "DRAFT.md").write_text("Late edit", encoding="utf-8")
        result = self.cli(*args, "--confirm", token, code=2)
        self.assertIn("archived and removed", result["results"][first])
        self.assertIn("PRESERVED", result["results"][second])
        self.assertIsNone(result["new_run_started"])
        self.assertTrue((self.root / "runs" / second).exists())

    def test_retry_after_interruption_inside_recursive_removal(self):
        for action in ('archive', 'delete'):
            first = self.start('Partial ' + action, 'keep')
            args = self.cleanup_args(action, [first])
            token = self.cli(*args)['confirmation_token']
            folder = self.root / 'runs' / first
            interruption = partial(interrupt_removal, remove_marker=True)
            with mock.patch.object(tasker, 'remove_run', side_effect=interruption):
                self.direct(*args, '--confirm', token, code=2)
            result = self.cli(*args, '--confirm', token)
            self.assertFalse(folder.exists())
            self.assertTrue(result['new_run_started'])

    def test_partial_removal_retry_preserves_new_or_changed_content(self):
        first = self.start()
        args = self.cleanup_args('archive', [first])
        token = self.cli(*args)['confirmation_token']
        folder = self.root / 'runs' / first
        with mock.patch.object(tasker, 'remove_run', side_effect=interrupt_removal):
            self.direct(*args, '--confirm', token, code=2)
        (folder / 'new-user-work.md').write_text('Preserve this new work', encoding='utf-8')
        self.cli(*args, '--confirm', token, code=2)
        self.assertEqual((folder / 'new-user-work.md').read_text(encoding='utf-8'), 'Preserve this new work')


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--workspace", type=Path, default=WORKSPACE)
    selected, rest = args.parse_known_args()
    Controls.workspace = selected.workspace.absolute()
    unittest.main(argv=[sys.argv[0], *rest], verbosity=2)
