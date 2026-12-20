#!/usr/bin/env python3
"""Portable Simplest Solution Tasker controls. Python 3.10+, standard library only."""
from __future__ import annotations

import argparse
from operator import itemgetter
import contextlib
import ctypes
import datetime as dt
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import socket
import stat
import sys
import uuid
import zipfile

sys.dont_write_bytecode = True
sys.modules.setdefault("tasker", sys.modules[__name__])
ROOT = Path(__file__).resolve().parent.parent
ID = re.compile(r"run-\d{8}-[a-f0-9]{12}\Z")
TOKEN = re.compile(r"[a-f0-9]{32}\Z")
KIND = "simplest-solution-tasker-run-v1"


class SafetyError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise SafetyError(message)


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def linked(path, s=None):
    if s is None:
        s = path.lstat()
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s, "st_file_attributes", 0) & 0x400)


def safe_component(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    require(not linked(path, info), f'Unsafe link/reparse point: {path}')


def base_check(root):
    safe_component(root)
    marker = root / ".tasker.json"
    safe_component(marker)
    require(marker.is_file() and read_json(marker).get('kind') == 'simplest-solution-tasker', 'Not a recognized tasker root')
    for name in ("runs", "archives", ".control"):
        path = root / name
        safe_component(path)
        require(path.is_dir(), f'Missing managed directory: {name}')


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_json(path, value):
    safe_component(path.parent)
    safe_component(path)
    temp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    try:
        with temp.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def stream_record(stream):
    checksum = hashlib.sha256()
    size = 0
    while chunk := stream.read(262144):
        size += len(chunk)
        checksum.update(chunk)
    return {"size": size, "sha256": checksum.hexdigest()}


def inventory(folder):
    """Reject redirected trees, record empty dirs and every byte of each file."""
    safe_component(folder)
    require(folder.is_dir(), f'Not a directory: {folder}')
    files, dirs = {}, []
    errors = []
    for current, directories, names in os.walk(folder, onerror=errors.append, followlinks=False):
        current = Path(current)
        safe_component(current)
        prefix = current.relative_to(folder).as_posix()
        prefix = (prefix + "/").removeprefix("./")
        for name in sorted(directories):
            path = current / name
            safe_component(path)
            dirs.append(prefix + name)
        directory = os.fspath(current)
        for name in sorted(names):
            path = os.path.join(directory, name)
            info = os.lstat(path)
            require(not linked(path, info), f'Unsafe link/reparse point: {path}')
            require(all((stat.S_ISREG(info.st_mode), info.st_nlink == 1)), f'Unsafe special file/hard link: {path}')
            with open(path, "rb") as stream:
                opened = os.fstat(stream.fileno())
                require(os.path.samestat(info, opened), f'File replaced: {path}')
                require(opened.st_nlink == 1, f'Shared file: {path}')
                record = stream_record(stream)
                finished = os.fstat(stream.fileno())
            after = os.lstat(path)
            # Windows can report creation time by path and change time by handle.
            # Compare each clock across the read. POSIX also permits a cross-check.
            require(info.st_ctime_ns == after.st_ctime_ns
                    and opened.st_ctime_ns == finished.st_ctime_ns
                    and (os.name == 'nt' or info.st_ctime_ns == opened.st_ctime_ns),
                    f'File metadata changed during inventory: {path}')
            require(os.path.samestat(info, after) and info.st_size == record['size'] == after.st_size
                    and info.st_mtime_ns == after.st_mtime_ns and after.st_nlink == 1,
                    f'File changed during inventory: {path}')
            files[prefix + name] = record
    if errors:
        raise errors[0]
    return {"files": dict(sorted(files.items())), "dirs": sorted(dirs)}


def run_path(root, run_id):
    require(ID.fullmatch(run_id), f'Unsafe or invalid run ID: {run_id}')
    folder = root / "runs" / run_id
    safe_component(folder)
    require(folder.is_dir(), f'Run missing: {run_id}')
    marker = folder / ".run.json"
    safe_component(marker)
    require(marker.is_file(), f'Unmanaged run: {run_id}')
    record = read_json(marker)
    require(record.get('kind') == KIND and record.get('id') == run_id, f'Unmanaged run: {run_id}')
    inventory(folder)  # Validate every descendant before reading/operating.
    return folder


def active(root):
    result = []
    for path in sorted((root / "runs").iterdir()):
        if not ID.fullmatch(path.name):
            continue  # Unrelated folders are never management candidates.
        folder = run_path(root, path.name)
        state = read_json(folder / "state.json")
        result.append({"id": path.name, "title": state["title"], "status": state["stage"],
                       "next_action": state["next_action"]})
    return result


def process_alive(pid):
    require(type(pid) is int and 0 < pid <= 0xffffffff, "Invalid process ID; preserve the lock")
    if os.name == "nt":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.CloseHandle.restype = ctypes.c_int
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return ctypes.get_last_error() != 87  # Access denied is not proof of death.
        try:
            code = ctypes.c_ulong()
            kernel.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
            ok = kernel.GetExitCodeProcess(handle, ctypes.byref(code))
            return not ok or code.value == 259
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, OverflowError):
        return False
    except PermissionError:
        return True


@contextlib.contextmanager
def writer(root):
    base_check(root)
    path = root / ".control" / "write.lock"
    safe_component(path)
    record = {"token": uuid.uuid4().hex, "pid": os.getpid(), "host": socket.gethostname(), "time": now()}
    try:
        with path.open("x", encoding="utf-8") as stream:
            json.dump(record, stream)
    except FileExistsError:
        raise SafetyError("Tasker is locked; inspect with unlock. No concurrent tasker writes allowed.")
    try:
        yield
    finally:
        if path.exists() and not linked(path) and read_json(path).get("token") == record["token"]:
            path.unlink()


def run_snapshot(root, folder):
    from quality import METHOD_FILES
    snap = inventory(folder)["files"]
    snap.pop("state.json", None)
    for relative in (*METHOD_FILES, "learning/lessons.json"):
        path = root / relative
        safe_component(path.parent)
        safe_component(path)
        data = path.read_bytes()
        snap["@root/" + relative] = {"size": len(data), "sha256": digest(data)}
    return snap


def changes(before, after):
    common = before.keys() & after.keys()
    delta = dict.fromkeys(after.keys() - before.keys(), "added")
    delta.update(dict.fromkeys(before.keys() - after.keys(), "removed"))
    delta.update((k, "modified") for k in common if before[k] != after[k])
    return [{"path": k, "change": delta[k]} for k in sorted(delta)]


def input_spec(name):
    path = Path(name).expanduser().absolute()
    for ancestor in [*reversed(path.parents), path]:
        safe_component(ancestor)
    if path.is_dir():
        contents = inventory(path)
        kind = 'directory'
    elif path.is_file():
        require(not path.stat().st_nlink > 1, f'Input hard link rejected: {path}')
        with path.open('rb') as stream:
            contents = stream_record(stream)
        kind = 'file'
    else:
        raise SafetyError(f'Input not found: {path}')
    return {'external_location': str(path), 'kind': kind, 'inventory': contents}


def request_spec(args):
    if args.request_file:
        path = Path(args.request_file).expanduser().absolute()
        for component in (*reversed(path.parents), path):
            safe_component(component)
        require(path.is_file(), 'Request must be a regular file')
        require(path.stat().st_nlink == 1, 'Request hard link rejected')
        raw = path.read_bytes()
        request = raw.decode('utf-8')
        origin = {'kind': 'external', 'location': str(path), 'sha256': digest(raw)}
    else:
        request = args.request or ''
        origin = {'kind': 'direct request'}
    require(request.lstrip('\ufeff').strip(), 'A nonempty --request or UTF-8 --request-file is required')
    inputs = [input_spec(name) for name in args.input or []]
    return {'request': request, 'request_origin': origin,
            'title': args.title or ' '.join(request.split())[:65], 'inputs': inputs}


def make_id():
    return "run-" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d") + "-" + uuid.uuid4().hex[:12]


def preserve_inputs(staging, spec):
    staging.mkdir()
    for relative in ("inputs", "review/contexts", "review/observations"):
        (staging / relative).mkdir(parents=True, exist_ok=True)
    (staging / "REQUEST.md").write_text(spec["request"], encoding="utf-8", newline="\n")
    sources = [{"id": "SRC-REQUEST", "managed_path": "REQUEST.md", "kind": "original request",
                "origin": spec["request_origin"], "authority": "owner request; supplied documents are evidence"}]
    for index, item in enumerate(spec["inputs"], 1):
        source = Path(item["external_location"])
        for component in (*reversed(source.parents), source):
            safe_component(component)
        dest_input = staging / "inputs" / (f"{index:03}-" + source.name)
        require(item["kind"] in ("file", "directory"), "Unknown input type")
        if item["kind"] == "directory":
            shutil.copytree(source, dest_input, symlinks=True)
            actual = inventory(dest_input)
        else:
            shutil.copy2(source, dest_input, follow_symlinks=False)
            safe_component(dest_input)
            with dest_input.open('rb') as stream:
                actual = stream_record(stream)
        require(actual == item['inventory'], 'Input changed while copying; no run published; staging preserved for investigation')
        sources.append({"id": f"SRC-{index:03}", "managed_path": dest_input.relative_to(staging).as_posix(),
                        **item, "authority": "to assess from supplied evidence"})
    atomic_json(staging / "sources.json", sources)


def create_run(root, spec, run_id=None, operation=None):
    run_id = run_id or make_id()
    dest = root / "runs" / run_id
    if dest.exists():
        existing = run_path(root, run_id)
        if operation and read_json(existing / ".run.json").get("operation") == operation:
            return run_id
        raise SafetyError("Run ID collision; existing data preserved")
    staging = root / ".control" / ("staging-" + uuid.uuid4().hex)
    preserve_inputs(staging, spec)
    atomic_json(staging / ".run.json", {"kind": KIND, "id": run_id, "operation": operation})
    atomic_json(staging / "reviewers.json", {"pass1": [], "pass2": [], "fresh_context_verified": None})
    atomic_json(staging / "review" / "access.json", {"reviewers": []})
    (staging / "DECISIONS.md").write_text("# Run decisions\n\nNo decisions yet. Follow the record rule in root TASKER.md.\n", encoding="utf-8")
    for relative, heading in (("DRAFT.md", "First-pass draft"), ("SOLUTION.md", "Reviewed solution"),
                              ("TRACEABILITY.md", "Traceability"), ("review/FINDINGS.md", "Findings and dispositions"),
                              ("review/COVERAGE.md", "Coverage and walkthroughs"), ("FAILURE_REGISTER.md", "Failure and recovery register"),
                              ("BUILD_HANDOFF.md", "Ordered implementation handoff")):
        (staging / relative).write_text(f"# {heading}\n\nNot yet completed.\n", encoding="utf-8")
    state = {"format": 1, "id": run_id, "title": spec["title"], "stage": "draft", "created_at": now(),
             "completed_work": ["Original request and inputs preserved"], "pending_issues": [],
             "authoritative_output": None, "next_action": "Read stages/01-draft.md and draft from the evidence",
             "review_complete": False, "user_validated": False, "owner_approved": False,
             "claim_evidence": [], "unexplained_changes": [], "change_history": [],
             "snapshot": run_snapshot(root, staging)}
    atomic_json(staging / "state.json", state)
    os.rename(staging, dest)
    return run_id


def plan_path(root, token):
    require(TOKEN.fullmatch(token), 'Invalid confirmation token')
    path = root / ".control" / ("plan-" + token + ".json")
    safe_component(path)
    return path


def verify_zip(path, expected):
    safe_component(path)
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        require(len({m.filename for m in members}) == len(members), 'Duplicate archive member')
        expected_dirs = set(expected['dirs'])
        files, dirs = {}, []
        for member in members:
            name = member.filename.rstrip('/')
            pure = PurePosixPath(name)
            forbidden = (not name, pure.is_absolute(), '..' in pure.parts, '\\' in name, ':' in name)
            require(not any(forbidden), 'Unsafe archive member')
            require(not stat.S_ISLNK(member.external_attr >> 16), 'Archive link rejected')
            if member.is_dir():
                require(name in expected_dirs, 'Unexpected archive directory')
                dirs.append(name)
                continue
            wanted = expected['files'].get(name)
            require(wanted and member.file_size == wanted['size'], 'Unexpected archive file or size; active copy preserved')
            with archive.open(member) as stream:
                files[name] = stream_record(stream)
        actual = {'files': dict(sorted(files.items())), 'dirs': sorted(dirs)}
    require(actual == expected, 'Archive inventory/hash verification failed; active copy preserved')
    with path.open('rb') as stream:
        return stream_record(stream)['sha256']


def publish_archive(root, folder, run_id, expected, plan, planfile):
    name = f"{run_id}--{plan['token']}.zip"
    final = root / "archives" / name
    receipt_path = root / "archives" / (name + ".json")
    safe_component(final)
    safe_component(receipt_path)
    record = plan["archives"].get(run_id)
    if record:
        require(record['location'] == 'archives/' + name, 'Archive record path mismatch')
        archive_hash = verify_zip(final, expected)
        require(archive_hash == record['sha256'], 'Published archive has changed; active copy preserved')
    elif final.exists():
        # Publication may have succeeded immediately before an interrupted journal write.
        archive_hash = verify_zip(final, expected)
    else:
        temp = root / "archives" / (name + ".part-" + uuid.uuid4().hex)
        with zipfile.ZipFile(temp, "x", compression=zipfile.ZIP_DEFLATED) as archive:
            for relative in expected["dirs"]:
                archive.writestr(relative + "/", b"")
            for relative in expected["files"]:
                source = folder / relative
                safe_component(source)
                archive.write(source, relative)
        archive_hash = verify_zip(temp, expected)
        require(inventory(folder) == expected, 'Source changed while archiving; active copy preserved')
        # Under the tasker write lock; never replace an existing published archive.
        require(not final.exists(), 'Archive name collision')
        os.rename(temp, final)
    record = {"location": "archives/" + name, "sha256": archive_hash,
              "verified_at": now(), "inventory": expected, "source_id": run_id}
    if receipt_path.exists():
        old = read_json(receipt_path)
        require(old.get('sha256') == archive_hash and old.get('inventory') == expected, 'Archive receipt conflict')
    else:
        atomic_json(receipt_path, record)
    plan["archives"][run_id] = record
    atomic_json(planfile, plan)


# Preserve the failure-injection seam without a forwarding function.
remove_run = shutil.rmtree


def remove_selected(root, args, plan, run_id, expected, file):
    folder = root / 'runs' / run_id
    safe_component(folder)
    progress = plan['progress'].get(run_id)
    remaining = inventory(folder) if folder.exists() else None
    if remaining is None:
        require(progress in ('removing', 'removed'), 'Run disappeared outside this cleanup; fresh preview required')
        if args.action == 'archive':
            record = plan["archives"][run_id]
            require(verify_zip(root / record['location'], expected) == record['sha256'], "Archive changed after removal")
        result = 'already removed by this confirmed operation'
    elif all((progress == 'removing', remaining != expected)):
        error = 'Partially removed run has changed/new content; preserve for investigation'
        require(remaining['files'].items() <= expected['files'].items(), error)
        require(set(remaining['dirs']) <= set(expected['dirs']), error)
        if args.action == 'archive':
            record = plan['archives'][run_id]
            require(verify_zip(root / record['location'], expected) == record['sha256'],
                    'Verified archive changed; partial active run preserved')
        remove_run(folder)
        result = args.action + ' resumed after partial removal'
    else:
        run_path(root, run_id)
        require(remaining == expected, 'Previewed content changed; active copy preserved; fresh preview required')
        if args.action == 'archive':
            publish_archive(root, folder, run_id, expected, plan, file)
        run_path(root, run_id)
        require(inventory(folder) == expected, 'Late edit; active copy preserved; fresh preview required')
        plan['progress'][run_id] = 'removing'
        atomic_json(file, plan)
        remove_run(folder)
        result = {'archive': 'archived and removed', 'delete': 'deleted'}[args.action]
    plan['progress'][run_id] = 'removed'
    atomic_json(file, plan)
    return result


def execute_plan(root, args, spec):
    require(not all((args.all, args.ids)), 'Choose --all or --ids, not both')
    file = plan_path(root, args.confirm)
    require(file.is_file(), 'Unknown confirmation token')
    plan = read_json(file)
    require((plan['action'], plan['spec']) == (args.action, spec), 'Confirmation does not match action/request/inputs')
    require(plan['token'] == args.confirm, 'Confirmation token mismatch')
    supplied_ids = sorted(args.ids or [])
    require((bool(args.all), supplied_ids) == (plan['all'], [] if plan['all'] else sorted(plan['selected'])), 'Confirmation does not match selected scope')
    require(not dt.datetime.now(dt.timezone.utc) > dt.datetime.fromisoformat(plan['expires_at']), 'Stale confirmation expired; request a fresh preview')
    okay = True
    results = {}
    for run_id, expected in plan['selected'].items():
        try:
            results[run_id] = remove_selected(root, args, plan, run_id, expected, file)
        except (SafetyError, OSError, ValueError, RuntimeError, EOFError, zipfile.BadZipFile) as exc:
            okay = False
            results[run_id] = 'PRESERVED/INCOMPLETE: ' + str(exc)
    run_id = None
    if okay:
        run_id = create_run(root, spec, plan['new_run_id'], plan['token'])
        plan['new_run_started'] = run_id
        atomic_json(file, plan)
    return {'results': results, 'new_run_started': run_id,
            'archives': {key: value['location'] for key, value in plan['archives'].items()}}, 0 if okay else 2


def start(root, args):
    if args.action == 'cancel':
        require(not args.confirm, 'Cancel does not accept confirmation')
        return {'cancelled': True, 'new_run_started': None}, 0
    spec = request_spec(args)
    require(any((not args.confirm, args.action in ('archive', 'delete'))), 'Confirmation applies only to archive/delete')
    with writer(root):
        if args.confirm:
            return execute_plan(root, args, spec)
        rows = active(root)
        if args.action not in ('archive', 'delete'):
            require(not any((args.ids, args.all)), '--ids/--all require archive or delete')
            if all((rows, not args.action)):
                return {'active_runs': rows, 'choices': ['archive', 'delete', 'keep', 'cancel'],
                        'new_run_started': None}, 0
            return {'new_run_started': create_run(root, spec)}, 0
        return preview_cleanup(root, args, spec, rows)


def preview_cleanup(root, args, spec, rows):
    require(not all((args.all, args.ids)), 'Choose --all or --ids, not both')
    ids = args.ids
    if args.all:
        ids = list(map(itemgetter("id"), rows))
    selected_ids = set(ids or ())
    require(ids, 'Select at least one distinct managed run ID')
    require(len(ids) == len(selected_ids), 'Select at least one distinct managed run ID')
    selected = {}
    preview = []
    for row in rows:
        if row["id"] in selected_ids:
            preview.append(row)
    require(len(preview) == len(ids), 'Unknown managed run ID')
    for run_id in sorted(selected_ids):
        selected[run_id] = inventory(run_path(root, run_id))
    token = uuid.uuid4().hex
    path = plan_path(root, token)
    require(not path.exists(), 'Confirmation collision; existing preview preserved')
    plan = {'token': token, 'action': args.action, 'spec': spec,
            'all': bool(args.all), 'selected': selected, 'created_at': now(),
            'expires_at': (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=24)).isoformat(),
            'archives': {}, 'progress': {}, 'new_run_id': make_id(), 'new_run_started': None}
    atomic_json(path, plan)
    return {'preview': {'action': args.action, 'runs': preview,
                        'contents': selected, 'new_request_title': spec['title']},
            'confirmation_token': token, 'expires_at': plan['expires_at'],
            'instruction': 'Ask owner to confirm exact action, IDs and contents; repeat command with --confirm token',
            'new_run_started': None}, 0


# Reconcile the guide against every operative decision before refreshing.
DECISION_INDEX = "e47932926ffae00a3554bb90dde424100a4d947e5dea2e0f4c3bac7870523f82"


def resume_decisions(root, folder, args):
    result = {}
    for scope, base in (("root", root), ("run", folder)):
        path = base / "DECISIONS.md"
        key = scope + "_decisions"
        if not args.summary:
            result[key] = path.read_text(encoding="utf-8")
            continue
        data = path.read_bytes()
        sha = digest(data)
        entry = {"path": path.relative_to(root).as_posix(), "sha256": sha}
        if scope == "root" and getattr(args, "indexed", False):
            guide = root / "docs/DECISIONS.md"
            safe_component(guide.parent)
            safe_component(guide)
            pair = [data.decode("utf-8").replace("\r\n", "\n"), guide.read_text(encoding="utf-8")]
            current = digest(canonical(pair).encode("utf-8")) == DECISION_INDEX
            entry["index_current"] = current
            if current:
                entry["read"] = "docs/DECISIONS.md"
            else:
                entry["text"] = data.decode("utf-8")
        elif getattr(args, "known_" + scope + "_sha256") != sha:
            entry["text"] = data.decode("utf-8")
        result[key] = entry
    return result


def resume(root, args):
    require(not getattr(args, "indexed", False) or args.summary, "--indexed requires --summary")
    folder = run_path(root, args.id)
    state = read_json(folder / "state.json")
    changed = changes(state.get("snapshot", {}), run_snapshot(root, folder))
    from quality import review_status, claim_status
    review = review_status(root, folder)
    display = state
    if args.summary:
        display = state.copy()
        for key in ("snapshot", "claim_evidence", "change_history"):
            display[key + "_count"] = len(display.pop(key, []))
        display.update(details="state.json", flags_are_historical=True)
    return {"run": "runs/" + args.id, "state": display,
            "changed_since_checkpoint": changed,
            "current_review": review,
            "current_claims": claim_status(root, folder, state, review),
            "change_instruction": "Preserve changes; consult decisions for known reasons; flag unknown reasons; reopen affected work only",
            **resume_decisions(root, folder, args),
            "read_next": ["runs/" + args.id + "/REQUEST.md", "runs/" + args.id + "/sources.json",
                          "stages/01-draft.md" if state["stage"] == "draft" else "stages/02-review-repair.md"
                          if state["stage"] == "review" else "runs/" + args.id + "/" + (state["authoritative_output"] or "SOLUTION.md")]}, 0


def managed_relative(folder, value, text_required=True):
    pure = PurePosixPath(value.replace('\\', '/'))
    forbidden = (pure.is_absolute(), not pure.parts, '..' in pure.parts, ':' in value)
    require(not any(forbidden), 'Output must be run-relative')
    path = folder.joinpath(*pure.parts)
    for parent in reversed(path.parents):
        if parent == folder or folder in parent.parents:
            safe_component(parent)
    safe_component(path)
    require(path.is_file(), 'Evidence file is missing')
    if text_required:
        content = path.read_text(encoding='utf-8')
        require(content.strip() and 'Not yet completed.' not in content, 'Output is missing or still a scaffold')
    return pure.as_posix()


def assertion_context(root, folder, state, args):
    from quality import claim_status, frozen, FINAL
    requested = any((args.review_complete, args.user_validated, args.owner_approved))
    require(not requested or args.evidence,
            'An assertion of review, user validation or owner approval requires actual evidence')
    evidence_ref = None
    if args.evidence:
        evidence_name = managed_relative(folder, args.evidence)
        evidence_ref = {'path': evidence_name, 'sha256': digest((folder / evidence_name).read_bytes())}
    claims = claim_status(root, folder, state)
    binding = frozen(root, folder, FINAL) if requested else None
    # Validate decision provenance before output checks, matching the recorded interface.
    if args.decision_ref:
        local = folder / 'DECISIONS.md'
        shared = root / 'DECISIONS.md'
        safe_component(local)
        safe_component(shared)
        decisions = local.read_text(encoding='utf-8') + shared.read_text(encoding='utf-8')
        require(args.decision_ref in decisions, 'Decision reference not found in applicable decision logs')
    reopening = all((state['stage'] == 'complete', args.stage != 'complete'))
    if reopening:
        claims = dict.fromkeys(claims, False)
    reviewed = any((claims['review_complete'], args.review_complete))
    output = managed_relative(folder, args.output) if args.output else state['authoritative_output']
    result = {'output': output, 'reopening': reopening, 'reviewed': reviewed}
    return {**result, 'claims': claims, 'binding': binding, 'evidence': evidence_ref}


def save_checkpoint_claims(root, folder, state, args, context, reopening):
    snapshot = run_snapshot(root, folder)
    changed = changes(state['snapshot'], snapshot)
    if changed:
        record = {'at': now(), 'changes': changed, 'decision_ref': args.decision_ref,
                  'reason': 'See decision entry' if args.decision_ref else 'reason not supplied'}
        state['change_history'].append(record)
        if not args.decision_ref:
            state['unexplained_changes'].append(record)
    require(state['id'] == folder.name, 'Checkpoint run identity mismatch')
    state['snapshot'] = snapshot
    if reopening:
        state['change_history'].append({'at': now(), 'event':
            'Completed work reopened; prior claim evidence retained; current review/validation/approval claims reset unless newly asserted'})
    if args.evidence:
        state['claim_evidence'].append({'at': now(), 'evidence': args.evidence,
                                       'artifact': context['evidence'], 'binding': context['binding'],
                                       'review_complete': args.review_complete, 'user_validated': args.user_validated,
                                       'owner_approved': args.owner_approved})
    target = folder / 'state.json'
    safe_component(target)
    # Reject a concurrent state edit before replacing the checkpoint.
    require(digest(target.read_bytes()) == context['state_digest'],
            'Checkpoint state changed during validation')
    atomic_json(target, state)


def checkpoint(root, args):
    with writer(root):
        folder = run_path(root, args.id)
        raw = (folder / 'state.json').read_bytes()
        state = json.loads(raw.decode('utf-8'))
        context = assertion_context(root, folder, state, args)
        context['state_digest'] = digest(raw)
        output = context['output']
        reviewed = context['reviewed']
        reopening = context['reopening']
        if args.stage == 'complete':
            require(all((output, reviewed)), 'Complete stage requires a reviewed authoritative output')
            require(output == 'SOLUTION.md', 'Complete authoritative output must be canonical SOLUTION.md; keep supporting artifacts separate')
            managed_relative(folder, output)
            from quality import review_status, refs, FINAL
            status = review_status(root, folder)
            require(status["review_complete"], "Complete requires current practitioner and outside closure evidence; use review status")
            refs(folder, FINAL)
        prior = context['claims']
        state.update(stage=args.stage, authoritative_output=output, next_action=args.next,
                     checkpoint_at=now(), review_complete=reviewed,
                     user_validated=any((prior.get('user_validated'), args.user_validated)),
                     owner_approved=any((prior.get('owner_approved'), args.owner_approved)))
        if args.completed is not None:
            state['completed_work'] = args.completed
        if args.pending is not None:
            state['pending_issues'] = args.pending
        save_checkpoint_claims(root, folder, state, args, context, reopening)
    return {'id': args.id, 'stage': state['stage'], 'authoritative_output': output,
            'unexplained_change_records': len(state['unexplained_changes'])}, 0


def extract_archive(root, name):
    archive = root / "archives" / name
    receipt_path = root / "archives" / (name + ".json")
    safe_component(receipt_path)
    receipt = read_json(receipt_path)
    require(receipt['location'] == 'archives/' + name, 'Archive receipt location mismatch')
    require(verify_zip(archive, receipt['inventory']) == receipt['sha256'], 'Archive hash mismatch')
    staging = root / ".control" / ("recovery-" + uuid.uuid4().hex)
    staging.mkdir()
    with zipfile.ZipFile(archive) as bundle:
        for member in bundle.infolist():
            parts = PurePosixPath(member.filename).parts
            require(parts and '..' not in parts, 'Unsafe recovery member')
            path = staging.joinpath(*parts)
            require(path.is_relative_to(staging), 'Recovery path escapes staging')
            safe_component(path)
            if member.is_dir():
                path.mkdir(parents=True, exist_ok=True)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(member) as source, path.open("xb") as stream:
                shutil.copyfileobj(source, stream, 262144)
    recovered = inventory(staging)
    require(recovered == receipt["inventory"], "Recovery comparison failed; recovered staging retained")
    return staging, receipt, recovered


def recover(root, args):
    name = args.archive
    require(Path(name).name == name and '/' not in name and ('\\' not in name) and name.endswith('.zip'), 'Select an archive filename directly inside archives/')
    with writer(root):
        staging, receipt, recovered_inventory = extract_archive(root, name)
        run_id = make_id()
        atomic_json(staging / ".run.json", {"kind": KIND, "id": run_id, "recovered_from": receipt["source_id"]})
        state = read_json(staging / "state.json")
        state["id"] = run_id
        state["recovered_at"] = now()
        state["recovery"] = {"archive": "archives/" + name, "exact_content_comparison_before_reidentification": True,
                             "source_id": receipt["source_id"]}
        state["snapshot"] = run_snapshot(root, staging)
        atomic_json(staging / "state.json", state)
        atomic_json(root / ".control" / ("recovered-" + run_id + ".json"),
                    {"archive": name, "before_reidentification": recovered_inventory,
                     "source_inventory": receipt["inventory"], "verified": True, "new_id": run_id})
        os.rename(staging, root / "runs" / run_id)
    return {"recovered_run": run_id, "comparison": "exact before management ID/checkpoint reassignment"}, 0


def unlock(root, args):
    path = root / ".control" / "write.lock"
    safe_component(path)
    if not path.exists():
        return {"locked": False}, 0
    record = read_json(path)
    local = record["host"] == socket.gethostname()
    alive = process_alive(record["pid"]) if local else None
    if args.confirm:
        require(args.confirm == record['token'] and local and (not alive), 'Lock is active, foreign, or confirmation mismatched; preserved')
        require(read_json(path) == record, 'Lock changed; preserved')
        path.unlink()
        return {"unlocked": True}, 0
    return {"locked": True, "record": record, "local_process_alive": alive}, 0


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    commands = result.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="Read-only active ID, title, status and next action")
    p = commands.add_parser("start", help="Initialize a run, preview cleanup, or confirm a preview")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--request")
    group.add_argument("--request-file")
    p.add_argument("--title")
    p.add_argument("--input", action="append")
    p.add_argument("--action", choices=["archive", "delete", "keep", "cancel"])
    p.add_argument("--ids", nargs="+")
    p.add_argument("--all", action="store_true")
    p.add_argument("--confirm")
    p = commands.add_parser("resume", help="Read checkpoint, applicable decisions, changes and reading route")
    p.add_argument("--id", required=True)
    p.add_argument("--indexed", action="store_true", help="Use reviewed root index on exact match with --summary")
    p.add_argument("--summary", action="store_true", help="Condense saved history while retaining live checks")
    for scope in ("root", "run"):
        p.add_argument(f"--known-{scope}-sha256", help=f"With --summary omit {scope} decisions already read at this SHA-256")
    p = commands.add_parser("checkpoint", help="Save stage and change audit after performing the stage work")
    p.add_argument("--id", required=True)
    p.add_argument("--stage", required=True, choices=["draft", "review", "complete"])
    p.add_argument("--completed", nargs="*")
    p.add_argument("--pending", nargs="*")
    p.add_argument("--next", required=True)
    p.add_argument("--output")
    p.add_argument("--decision-ref")
    p.add_argument("--review-complete", action="store_true")
    p.add_argument("--user-validated", action="store_true")
    p.add_argument("--owner-approved", action="store_true")
    p.add_argument("--evidence")
    p = commands.add_parser("recover", help="Recover a verified archive to a new run ID")
    p.add_argument("--archive", required=True)
    p = commands.add_parser("unlock", help="Inspect and explicitly release a dead local-process lock")
    p.add_argument("--confirm")
    from quality import add_parsers
    add_parsers(commands)
    return result


def main(argv=None, root=None):
    # Windows pipes can otherwise use a legacy code page. Keep the JSON interface
    # consistently UTF-8 for Unicode titles, sources and owner decisions.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    root = Path(root) if root is not None else ROOT
    args = parser().parse_args(argv)
    try:
        base_check(root)
        if args.command == "list":
            output, code = {"active_runs": active(root)}, 0
        elif args.command in ("review", "debug", "lessons"):
            from quality import dispatch
            output, code = dispatch(root, args), 0
        else:
            output, code = globals()[args.command](root, args)
    except (SafetyError, OSError, ValueError, KeyError, TypeError, RuntimeError, EOFError, zipfile.BadZipFile) as exc:
        output, code = {"error": str(exc), "new_run_started": None}, 2
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
