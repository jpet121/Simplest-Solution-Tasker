#!/usr/bin/env python3
"""Install missing program files without overwriting existing user material."""
import argparse
import contextlib
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
from tasker import SafetyError, safe_component, writer, require

PROGRAM = ['.gitattributes', '.github/workflows/ci.yml', '.gitignore', '.tasker.json', 'AGENTS.md', 'BUILD_VERIFICATION.md', 'DECISIONS.md', 'LICENSE', 'README.md', 'START_HERE.md', 'TASKER.md', 'docs/DEBUG-LEARNING.md', 'docs/DEBUG_RECORDS.md', 'docs/DECISIONS.md', 'docs/EXPERTS-TOOLS.md', 'docs/FILES.md', 'docs/LESSON_RECORDS.md', 'docs/RECORDS.md', 'docs/REQUIREMENTS.md', 'docs/REVIEW_RECORDS.md', 'docs/SOFTWARE-ROUTE.md', 'docs/VERIFICATION.md', 'learning/lessons.json', 'references/README.md', 'scripts/quality.py', 'scripts/scaffold.py', 'scripts/tasker.py', 'scripts/test_controls.py', 'scripts/test_quality.py', 'scripts/test_redteam.py', 'stages/01-draft.md', 'stages/02-review-repair.md']


def copy_program(source, target):
    result = {"added": [], "preserved": [], "different_preserved": []}
    for relative in PROGRAM:
        src, dest = source / relative, target / relative
        for parent in dest.relative_to(target).parents:
            safe_component(target / parent)
        safe_component(dest)
        if not src.is_file():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        payload = (b'{"format":1,"lessons":[],"history":[]}\n'
                   if relative == 'learning/lessons.json' else src.read_bytes())
        if dest.exists():
            require(dest.is_file(), f'Conflicting destination type: {dest}')
            key = "preserved" if hashlib.sha256(payload).digest() == hashlib.sha256(dest.read_bytes()).digest() else "different_preserved"
            result[key].append(relative)
            continue
        with dest.open("xb") as stream:
            stream.write(payload)
        result["added"].append(relative)
    return result


def install(source, target):
    target = Path(target).absolute()
    for path in [*reversed(target.parents), target]:
        safe_component(path)
    if (target / ".tasker.json").exists():
        marker = json.loads((target / ".tasker.json").read_text(encoding="utf-8"))
        require(marker.get('kind') == 'simplest-solution-tasker', 'Conflicting target marker; reconcile before installing')
    target.mkdir(parents=True, exist_ok=True)
    for relative in ("runs", "archives", "references", "stages", "scripts", ".control", "learning", "docs", "verification", "build", "build/checkpoints"):
        path = target / relative
        safe_component(path)
        path.mkdir(exist_ok=True)
    guard = writer(target) if (target / ".tasker.json").exists() else contextlib.nullcontext()
    with guard:
        return copy_program(source, target)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--target", required=True)
    selected = args.parse_args()
    try:
        print(json.dumps(install(Path(__file__).resolve().parent.parent, Path(selected.target)), indent=2))
    except (SafetyError, OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
        sys.exit(2)
