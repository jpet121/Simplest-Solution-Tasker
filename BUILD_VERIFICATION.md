# Verify the public source

Run checks from this folder with Python 3.10 or newer:

```sh
python -B -m unittest discover -s scripts -p "test_*.py" -v
python -B scripts/scaffold.py --target .
python -B scripts/tasker.py list
```

Inspect actual pass, failure, and skip results.
Use isolated fictional fixtures; preserve real runs and sources.
Keep technical tests separate from genuine reviewer independence, intended-person validation, and owner approval.
Use GitHub Actions for commit-specific Windows and Ubuntu results.
Retain native Debian desktop validation as unperformed until actually exercised.
Exclude private historical reports and machine paths from this public package.

## Locate requirement checks

Follow docs/REQUIREMENTS.md for the historical R1–R10 contract and TASKER.md for current scoped operation.
Use these implementation and check pointers:

| Requirement | Implementation | Check |
| --- | --- | --- |
| R1 Portable folder | scripts/scaffold.py; START_HERE.md | scripts/test_controls.py |
| R2 Input fidelity | scripts/tasker.py | scripts/test_controls.py |
| R3 Solution selection | stages/01-draft.md; docs/EXPERTS-TOOLS.md | Exercise the selected job's actual requirements and handoff |
| R4 Fresh review | stages/02-review-repair.md; scripts/quality.py | scripts/test_quality.py; actual fresh source-first reviewer evidence |
| R5 Handoff | stages/02-review-repair.md; docs/SOFTWARE-ROUTE.md | Inspect the actual job's canonical solution and build handoff |
| R6 Human controls | scripts/tasker.py | scripts/test_controls.py |
| R7 Debug | docs/DEBUG-LEARNING.md; scripts/quality.py | scripts/test_quality.py; scripts/test_redteam.py |
| R8 Learning | docs/LESSON_RECORDS.md; scripts/quality.py | scripts/test_quality.py; scripts/test_redteam.py |
| R9 Continuity | docs/DECISIONS.md; scripts/tasker.py; scripts/quality.py | scripts/test_controls.py; scripts/test_redteam.py |
| R10 Usability and evidence | START_HERE.md; docs/RECORDS.md | Exercise actual start/resume/handoff; inspect full suite results |

Keep real method exercises and fresh-review provenance separate from synthetic protocol fixtures.
Infer no actual user acceptance, fresh reviewer execution, or completed project from these pointers.
