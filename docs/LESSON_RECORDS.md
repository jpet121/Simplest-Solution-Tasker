# Record and use advisory lessons

Save concise sanitized candidate text and local evidence references:

```json
{
  "family": "selection-ambiguity",
  "trigger": "A boundary phrase leaves membership unclear",
  "action": "Confirm intended membership before expanding scope",
  "scope": {"task": "collection", "selection": "ambiguous"},
  "exclude": [{"selection": "explicit-range"}],
  "limits": "Preserve explicitly requested ranges",
  "evidence": ["debug/reproduction.md", "debug/verification.md"],
  "author_session": "ACTUAL-AUTHOR-ID"
}
```

```text
py -3 scripts/tasker.py lessons --id <run-id> --action candidate --record debug/lesson.json
py -3 scripts/tasker.py lessons --action list
```

Use the returned exact signature and related IDs for independent review.
Preserve symbols, case, punctuation, operators, and internal spacing; apply only NFC normalization and outer trimming.
Treat wording/family overlap as a review hint rather than proof of duplicate meaning.
Keep exact duplicates canonical; independently review changed content or new evidence before acceptance.
Preserve all evidence contributors and their distinct identities.

Give the candidate to a genuinely fresh registered reviewer after source-first observations and draft release.
Exclude every canonical evidence contributor from accepting that revision.
Obtain an actual separate report, inspect sanitization, and explain every related hint or conflict.
Preserve original context, sources, release, isolation, and observation evidence through active or archived reuse.
Save an acceptance record:

```json
{
  "reviewer": "outside",
  "signature": "EXACT-CURRENT-CANDIDATE-SIGNATURE",
  "report": "review/lesson-review.md",
  "sanitized": true,
  "related_dispositions": {},
  "conflicts": []
}
```

For each related ID, provide a substantive disposition.
For each conflict, provide id, reason, and applicability_difference.
Use the review guide's change_classification when engineering or operating decisions changed.
Retain full source interpretation for material owner changes.

```text
py -3 scripts/tasker.py lessons --id <run-id> --action accept --lesson LSN-001 --record review/accept.json
py -3 scripts/tasker.py lessons --id <run-id> --action match --facts facts.json
```

Save facts.json as an object of inventoried text facts.
Preserve exact meaningful case and symbols; avoid inferred aliases or assumed missing facts.
Inspect the returned advice and conflict conditions against current requirements.
Save a local use record:

```json
{
  "decision": "exception",
  "affected_ids": "R-003, AC-003",
  "reason": "Explain the current requirements and justified exception"
}
```

```text
py -3 scripts/tasker.py lessons --id <run-id> --action use --lesson LSN-001 --facts facts.json --record debug/use.json
```

Choose apply, exception, or reject; retain the shared lesson unchanged.
For retire, supply a reason record; for supersede, also name a distinct current accepted replacement.
Preserve previous revisions, acceptance metadata, and history.
Keep distinct approval/report paths when reviewing separate lessons.
Treat older identity versions as historical; reconstruct candidates only from actual original evidence.
Keep private raw contents outside shared prose and fresh distributions.
