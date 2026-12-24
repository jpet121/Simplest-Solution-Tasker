"""Create a fresh project or restore missing program files without overwriting edits."""
import sys
sys.dont_write_bytecode=True
import argparse
import json
from pathlib import Path
import tasker as t

PROGRAM="""AGENTS.md TASKER.md README.md START_HERE.md LICENSE DECISIONS.md example.json .tasker.json
docs/DECISIONS.md docs/RECORDS.md docs/DEBUG-LEARNING.md docs/FILES.md docs/REVIEW_RECORDS.md
docs/LESSON_RECORDS.md docs/DEBUG_RECORDS.md references/README.md stages/01-draft.md
stages/02-review-repair.md scripts/tasker.py scripts/scaffold.py scripts/quality.py scripts/options.py
docs/EXPERTS-TOOLS.md docs/REQUIREMENTS.md docs/SOFTWARE-ROUTE.md
learning/lessons.json""".split()


def template_files(source,target):
    files={}
    for name in PROGRAM:
        src,dst=source/name,target/name
        t.safe_tree(src)
        t.safe_tree(dst)
        t.require(src.is_file() and (not dst.exists() or dst.is_file()),'Invalid template path: '+name)
        files[name]=src.read_bytes()
    files['learning/lessons.json']=b'{"format":1,"lessons":[],"history":[]}\n'
    for marker in (source/'.tasker.json',target/'.tasker.json'):
        if marker.exists():
            t.require(t.read_json(marker)['kind']==t.KIND,'Wrong project type')
    return files


def add_missing(p,data):
    if p.exists():
        category='preserved' if data==p.read_bytes() else 'different_preserved'
    else:
        p.parent.mkdir(exist_ok=True,parents=True)
        with p.open('xb') as f:
            f.write(data)
        category='added'
    return category


def install(source,target):
    source,target=Path(source).absolute(),Path(target).absolute()
    t.safe_tree(source)
    t.safe_tree(target)
    files=template_files(source,target)
    dirs=[target/x for x in ('runs','archives','.control','verification','build/checkpoints')]
    for d in dirs:
        t.safe_tree(d)
        t.require(not d.exists() or d.is_dir(),'Expected directory')
    for d in dirs:
        d.mkdir(exist_ok=True,parents=True)
    result=dict(added=[],preserved=[],different_preserved=[])
    with t.writer(target):
        for name,data in files.items():
            category=add_missing(target/name,data)
            result[category].append(name)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',required=True)
    try:
        print(json.dumps(install(t.ROOT,parser.parse_args().target)))
    except (ValueError,KeyError,OSError) as exc:
        parser.error(str(exc))
