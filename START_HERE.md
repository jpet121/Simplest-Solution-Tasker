# Use Simplest Solution Tasker

Open this folder in a capable file-access agent.
Supply requirements, or the Requirements Tasker's handoff with supporting traceability and decisions.
Use Python 3.10+ for file controls and the agent or a person for judgment.

## Copy a request

**Fresh task:**
> Read TASKER.md. Start solution selection for <requirements and sources>.
> Preserve IDs and exclusions. Compare adequate mechanisms, obtain fresh review, and deliver the repaired solution and build handoff.
> Stop before product implementation.

**List:**
> Read TASKER.md. List existing runs without changing anything.

**Resume:**
> Read TASKER.md. Resume run <run-id>. Apply operative decisions and inspect changed inputs and current evidence.

**Debug:**
> Read TASKER.md. Debug run <run-id>: <expected versus observed result>. Preserve sources and verify the correction.

**Relevant lessons:**
> Inventory this run's project facts. Retrieve applicable current lessons and explain conflicts or justified local exceptions.

Find current work under runs/<run-id>/.
Read the selected run’s SOLUTION.md and its BUILD_HANDOFF.md for the selected design and next implementation destination.
Keep actual implementation separate from solution selection.

## Run controls

Use `py -3` on Windows or `python3` on Debian, from this folder.

```text
py -3 scripts/tasker.py list
py -3 scripts/tasker.py start --request "Select a solution for these requirements" --input "path/to/REQUIREMENTS.md"
py -3 scripts/tasker.py resume --id <run-id> --summary --indexed
py -3 scripts/tasker.py --help
```

With --indexed, read docs/DECISIONS.md if root_decisions.index_current is true. Otherwise inspect the returned full text. Read all applicable entries and run choices. Never pass a known hash for an index-only read.

Use --request-file for UTF-8 request bytes and repeat --input for relevant files or folders.
Choose Archive, Delete, Keep, or Cancel when existing runs appear.
Review exact cleanup contents and separately confirm the selected action and scope.
Repeat the unchanged preview command with --confirm only after actual owner confirmation.
Use --action keep to start alongside existing work and --action cancel to leave it unchanged.
Account for referenced lesson evidence before choosing permanent deletion.
Keep separately exported product files outside managed cleanup.

## Save, recover, and move

```text
py -3 scripts/tasker.py checkpoint --id <run-id> --stage review --completed "Draft saved" --next "Obtain fresh review"
py -3 scripts/tasker.py recover --archive <filename.zip>
py -3 scripts/scaffold.py --target "path/to/Simplest Solution Tasker"
```

Supply canonical SOLUTION.md and actual current review evidence before completing a run.
Assert user validation and owner approval only from substantive current run-relative evidence.
Use --decision-ref only for an actual applicable entry.
Inspect unlock before confirming release of a dead local-process lock; investigate live or foreign locks separately.
Copy the complete folder to transfer existing work, including learning and history.
Use scaffold for a clean installation or preservation-aware comparison; preserve user edits and an empty fresh lesson registry.
Follow [record formats](docs/RECORDS.md) and [the file map](docs/FILES.md) when maintaining this package.

## If verifying the public source

Follow [verification](BUILD_VERIFICATION.md) for current source checks and evidence limits.
