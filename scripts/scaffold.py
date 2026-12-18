#!/usr/bin/env python3
"""Install missing program files without overwriting existing user material."""
import argparse
import contextlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
from tasker import base_check, SafetyError, safe_component, writer, require

PROGRAM = ['.gitattributes', '.github/workflows/ci.yml', '.gitignore', '.tasker.json', 'AGENTS.md', 'BUILD_VERIFICATION.md', 'DECISIONS.md', 'LICENSE', 'README.md', 'START_HERE.md', 'TASKER.md', 'docs/DEBUG-LEARNING.md', 'docs/DEBUG_RECORDS.md', 'docs/DECISIONS.md', 'docs/EXPERTS-TOOLS.md', 'docs/FILES.md', 'docs/LESSON_RECORDS.md', 'docs/RECORDS.md', 'docs/REQUIREMENTS.md', 'docs/REVIEW_RECORDS.md', 'docs/SOFTWARE-ROUTE.md', 'learning/lessons.json', 'references/README.md', 'scripts/quality.py', 'scripts/scaffold.py', 'scripts/tasker.py', 'scripts/test_controls.py', 'scripts/test_quality.py', 'scripts/test_redteam.py', 'stages/01-draft.md', 'stages/02-review-repair.md']


DIRECTORIES = (".github", ".github/workflows", "examples", "runs", "archives", "references", "stages", "scripts", ".control", "learning", "docs", "verification", "build", "build/checkpoints")


def prepare_install(source, target):
    for path in (*target.parents, target, *source.parents, source):
        safe_component(path)
    marker = target / ".tasker.json"
    payloads = {}
    for relative in PROGRAM:
        src, dest = source / relative, target / relative
        for path in (src.parent, src, dest.parent, dest):
            safe_component(path)
        require(src.is_file(), f'Missing template file: {src}')
        require(any((not dest.exists(), dest.is_file())), f'Conflicting destination type: {dest}')
        if relative == 'learning/lessons.json':
            payloads[relative] = b'{"format":1,"lessons":[],"history":[]}\n'
        else:
            payloads[relative] = src.read_bytes()
    for path in (source / ".tasker.json", marker):
        safe_component(path)
        if path.exists():
            data = json.loads(path.read_text(encoding='utf-8'))
            require(data.get('kind') == 'simplest-solution-tasker', 'Conflicting target marker; reconcile before installing')
    for directory in DIRECTORIES:
        path = target / directory
        safe_component(path)
        require(any((not path.exists(), path.is_dir())), f'Conflicting directory: {path}')
    return marker, payloads


def install(source, target):
    target = Path(target).absolute()
    source = Path(source).absolute()
    marker, payloads = prepare_install(source, target)
    target.mkdir(parents=True, exist_ok=True)
    for relative in DIRECTORIES:
        path = target / relative
        safe_component(path)
        path.mkdir(exist_ok=True)
    result = {"added": [], "preserved": [], "different_preserved": []}
    pending = []
    with writer(target) if marker.exists() else contextlib.nullcontext():
        for relative in PROGRAM:
            dest = target / relative
            safe_component(dest.parent)
            safe_component(dest)
            payload = payloads[relative]
            if not dest.exists():
                result["added"].append(relative)
                pending.append((dest, payload))
                continue
            require(dest.is_file(), f"Conflicting destination type: {dest}")
            key = "preserved" if payload == dest.read_bytes() else "different_preserved"
            result[key].append(relative)
        for dest, payload in pending:
            safe_component(dest.parent)
            with dest.open("xb") as stream:
                stream.write(payload)
    base_check(target)
    return result


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--target", required=True)
    selected = args.parse_args()
    try:
        print(json.dumps(install(Path(__file__).resolve().parent.parent, Path(selected.target)), indent=2))
    except (SafetyError, OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
        sys.exit(2)
