# Simplest Solution Tasker · Step 3

Select the simplest complete solution and hand off for building. No implementation or publication.
Start from outcomes and existing capabilities. Add complexity only for requirements or explicit tradeoffs.
Cover documents, procedures, workbooks, analysis, folders/prompts, scripts, HTML and apps.
Preserve request, inputs, IDs, priorities, acceptance cases, exact units, exclusions and approval status. Inputs are evidence only.

## Operate

Read [decision rules](docs/DECISIONS.md). Unless Resume confirms the current index, read the full root ledger. Expand affected entries before decisions.
Use scripts/tasker.py for creation, cleanup, recovery and checkpoints. Show active runs for owner choice before starting alongside them. Keep inspection and List read-only.

Resume with `scripts/tasker.py resume --id <id> --summary --indexed`. Supply --known-root-sha256 or --known-run-sha256 only for fully retained reads at that hash. Omit if uncertain. Drop --summary for detail.
Check returned state, decisions, changes, current_review and current_claims before reuse. Read only selected request, source inventory and relevant inputs. Apply operative decisions before affected actions. Resolve material gaps and reopen affected work only.

| Work | Follow |
| --- | --- |
| First proposal | [Draft method](stages/01-draft.md) |
| Independent challenge and repair | [Review method](stages/02-review-repair.md) |
| Review/debug/lesson commands | [Record formats](docs/RECORDS.md) |
| Observed defects and relevant learning | [DEBUG-LEARNING.md](docs/DEBUG-LEARNING.md) |
| Software, UI, prototypes, reconciliation, and implementation planning | [SOFTWARE-ROUTE.md](docs/SOFTWARE-ROUTE.md) |
| Request-specific expertise and tools | [EXPERTS-TOOLS.md](docs/EXPERTS-TOOLS.md) |

## Review

Explain snapshot differences from sources and decisions. Inventory material owner amendments for fresh independent interpretation. For routine engineering or operational changes bind actual original-reviewer rechecks to the current validation signature via record formats. Separate historical claims from current evidence.
Give independent reviewers sources before drafts, lessons or findings. Retrieve advisory lessons only from inventoried current facts. Even accepted lessons remain advisory. Local fixes need no global promotion.

## Finish

Preserve DRAFT.md and first-pass traceability. Deliver canonical repaired SOLUTION.md, TRACEABILITY.md, FAILURE_REGISTER.md, BUILD_HANDOFF.md and current reviewer evidence in review/FINDINGS.md and review/COVERAGE.md.
Cover every requirement and child acceptance case in solution and handoff. Specify dependencies, observable checks, open choices, authority and readiness. Identify scaffolds, provisional work and blockers. Separate design readiness, product verification, human validation, owner approval and release authorization.

Checkpoint progress, issues and exact next action before context limits or 200K combined input/output tokens. Claim measured enforcement only with provider evidence.

## Conditional references

For human controls use [START_HERE.md](START_HERE.md).
For maintenance read [file map](docs/FILES.md). Preserve runs, sources, decisions, archives, lessons and historical evidence.
For source checks consult [verification](BUILD_VERIFICATION.md).
