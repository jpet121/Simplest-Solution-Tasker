# Record independent review

Save review/execution.md with actual session/tool identity, no-history creation, authorized context, start time, and limits.
Set freshness false and explain unavailable isolation.
Register the reviewer.

```json
{
  "id": "practitioner",
  "session": "ACTUAL-REVIEWER-ID",
  "author_session": "ACTUAL-AUTHOR-ID",
  "kind": "practitioner",
  "perspective": "AI-modeled relevant operator",
  "rationale": "Explain relevance to this request",
  "fresh_context_verified": true,
  "isolation_evidence": "review/execution.md",
  "context": ["REQUEST.md", "DECISIONS.md", "inputs/001-source.md"]
}
```

Include all relevant inventoried sources and governing owner amendments.
Match the registered remit to practitioner, outside, or specialist.
Avoid legitimizing drafts or lessons by copying them into inputs/.

```text
py -3 scripts/tasker.py review --id <run-id> --action prepare --record review/registration.json
```

Record the source reading.

```text
py -3 scripts/tasker.py review --id <run-id> --action observe --reviewer practitioner --file review/observations/practitioner.md
```

Release the draft after recording observations.

```text
py -3 scripts/tasker.py review --id <run-id> --action release --reviewer practitioner
```

Give the fresh reviewer only its review/contexts/<id>/ folder and manifest initially.
Preserve the reviewer's actual independent observations before recording observe and releasing candidate material.
After release, supply the preserved DRAFT.md, saved review/releases/ trace, and relevant lessons.
Repeat with a separate outside reviewer and useful specialists.
Preserve actual original-reviewer rechecks after supported repair.

Before closure, check SOLUTION.md, TRACEABILITY.md, FAILURE_REGISTER.md and BUILD_HANDOFF.md. Check review/FINDINGS.md and review/COVERAGE.md too.

```json
{
  "session": "ACTUAL-REVIEWER-ID",
  "report": "review/actual-closeout.md",
  "disposition": "ready",
  "open_ids": []
}
```

Use ready, blocked, or provisional with actual remaining IDs.
Keep reviewed provisional work distinct from readiness for implementation.

```text
py -3 scripts/tasker.py review --id <run-id> --action close --reviewer practitioner --record review/close.json
```

Check the saved status.

```text
py -3 scripts/tasker.py review --id <run-id> --action status
```

Save rechecks under new report paths; retain closure history.
For changed decisions or operating methods, add this field using the current status signature:

```json
{
  "change_classification": {
    "kind": "engineering_or_operating_change",
    "reason": "Explain the change and unchanged governing requirements",
    "affected_ids": ["R-001"],
    "validation_signature": "CURRENT-STATUS-VALUE"
  }
}
```

Preserve material owner requirement changes as inventoried amendments and obtain new independent source interpretation.
Reuse original reviewers for routine engineering rechecks only after they actually inspect current affected work.
Keep old-source reviewers historical; retain their observations and original source bytes.

Keep recorded review, actual product verification, user validation, and owner approval separate.
