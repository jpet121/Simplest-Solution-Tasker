# Simplest Solution Tasker

Compare solution design options against every acceptance case before choosing what to build.

## Start a workspace

Use Python 3.10 or later. From a fresh checkout, run the following commands.

```sh
python -B scripts/scaffold.py --target .
python -B scripts/tasker.py list
```

A new workspace lists no active runs. Keep run data, lessons and archives private.

Start with the reviewed requirements. List every acceptance case, including exceptions. Compare what each option can do before choosing how to build it.

## Compare options

Save the case IDs, checks and estimated burden in a UTF-8 file such as `options.json`.

```json
{
  "cases": ["A", "B"],
  "options": [
    {"name": "Paper", "burden": [2, 0, 1], "checks": {"A": "Mark a row", "B": "Undo offline"}},
    {"name": "Portal", "burden": [1, 1, 1], "checks": {"A": "Submit a row"}}
  ]
}
```

Run `python -B scripts/options.py options.json`. Each burden lists the number of user steps, dependencies and maintainers in that order. Use the same workload for every option. If a count is unknown, investigate it before comparing. Never enter zero for missing data.

Read `missing` first. Here the portal lacks B. Compare only options covering every case. Check `dominated_by` for alternatives that reduce at least one count without increasing any other. Ties and tradeoffs stay on the shortlist. Correct unknown or repeated IDs in your input and rerun.

The tool leaves your file unchanged. Check that each planned test actually covers its case. Verify the case list against the requirements and weigh constraints such as safety and accessibility separately. Record the choice and reasons in the draft. No approval or implementation follows automatically.

## Prepare the handoff

Run `python scripts/tasker.py start --request "Choose a design" --input REQUIREMENTS.md`. Use [the operator guide](TASKER.md). To preview all four design documents from a complete plan, run `python scripts/options.py example.json --draft`. Substitute your own plan. Previewing preserves the run. Save reviewed documents only after checking actual source coverage.
