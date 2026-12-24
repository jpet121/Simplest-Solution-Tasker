# Manage work

Run python3 scripts/tasker.py on Linux or py -3 scripts/tasker.py on Windows. Append a command below.

- list shows saved IDs and next actions.
- start --request "Your request" copies evidence supplied by repeated --input PATH. Substitute --request-file PATH for exact UTF-8 bytes.
- resume --id ID --summary reports current evidence. Expand truncated changes using --all-changes or --group-changes. Omit --summary for full history.
- checkpoint --id ID --stage review --completed "Draft saved" --next "Collect observations" records progress. Reference actual decisions with --decision-ref.

With active runs, obtain the owner's choice. Use --action keep to preserve them or --action cancel to stop. Archive and delete require --ids ID ... or --all. Deletion creates no backup. Inspect the exact preview. After explicit confirmation repeat the same command with --confirm TOKEN within 24 hours. Retry interrupted work with the same token after checking changes. Never remove new work.

Use recover --archive NAME.zip to restore a verified archive under a new ID. Inspect unlock before using unlock --confirm TOKEN for a dead local writer. Investigate foreign or live locks separately. Run python scripts/scaffold.py --target PATH for a clean installation or missing files. Existing files stay untouched.

Use resume --id ID --summary --indexed for the current decision index. Supply --known-root-sha256 or --known-run-sha256 only for complete retained reads. Reopen changed ledgers before acting.

Ask your agent to start from selected requirements or list runs without changes. Name a run to resume or a mismatch to debug. For lessons, supply facts and ask for a read-only match before deciding whether any advice applies.
