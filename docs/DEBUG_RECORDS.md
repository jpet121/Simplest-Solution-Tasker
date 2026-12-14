# Record a concrete defect

Save an issue record with actual values:

```json
{
  "id": "DBG-001",
  "status": "investigating",
  "severity": "blocker",
  "affected_ids": ["R-003", "AC-003"],
  "expected": "State the required result",
  "observed": "State the actual mismatch",
  "cause": "Label the current hypothesis",
  "cause_confirmed": false,
  "evidence": ["debug/reproduction.md"],
  "next_action": "Run a distinguishing check"
}
```

```text
py -3 scripts/tasker.py debug --id <run-id> --action record --record debug/issue.json
py -3 scripts/tasker.py debug --id <run-id> --action status
```

Use the same issue ID for investigation updates.
Supply a concrete continuation with kind new_evidence, failed_check, or material_assumption and a substantive detail.
For changed checks or assumptions, identify genuinely new distinction evidence:

```json
{
  "continuation": {
    "kind": "failed_check",
    "detail": "Explain the actual changed check",
    "distinction": ["debug/changed-check.md"]
  }
}
```

Treat copied, renamed, reordered, or replayed bytes as unchanged evidence.
Allow three investigating rounds per issue by default.
After that budget, obtain a real owner extension in run DECISIONS.md before another investigating round.
Consume each extension once for one additional round; obtain a new actual extension for later rounds.
Reference that actual entry with --extend-decision; avoid inventing consent or resetting the issue ID.
Keep unresolved blockers visible; reserve backlog for advisory work.

For resolved status, add correction, verification, valid_case, and failure_case with actual checks and outcomes.
Confirm the cause, set cause_confirmed true, and state remaining limits.
Preserve earlier issue revisions and supporting evidence.
Finish local repairs without requiring global lesson promotion.
