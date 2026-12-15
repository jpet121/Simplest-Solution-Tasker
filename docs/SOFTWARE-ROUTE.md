# Select the conditional product route

Choose the simplest adequate form from the current requirements.
Prefer existing tools when they reduce delivery and operating burden without losing required behavior.
Consider documents, procedures, workbooks, folders/prompts, scripts, HTML, and applications as warranted.

For software, establish data/interfaces, ownership, environment, prerequisites, and feasible mechanisms.

## Decide execution form and primary languages

Read approved requirements and solution evidence before implementation planning.
Select existing tools, scripts, or an application.
Choose Python only, Rust only, or Python + Rust for custom software; justify each language's necessary responsibility.
Mark primary language not applicable when existing tools or ordinary files need no custom software.
Honor source mandates; cite deciding requirements, existing interfaces, deployment, performance, and maintenance constraints.
Separate primary languages, incidental utilities, compilers, developer dependencies, and end-user runtimes.
Record prerequisite versions and timing: needed now or at a later build/run task.
Save rationale, source IDs, assumptions, and revisit trigger once in the run decision ledger.
Reference that decision in SOLUTION.md and BUILD_HANDOFF.md; carry unresolved conflicts as affected blockers.
Probe consequential uncertainty with the smallest authorized check.
Derive acceptance from requirements rather than the first implementation.

For required screens, forms, or navigation, follow this order:

1. Prepare the preliminary solution.
2. Derive the UI from actual tasks, roles, and states.
3. Exercise a runnable prototype and inspect real interactions.
4. Reconcile functional and UI obligations.
5. Challenge the final solution's simplicity and failure behavior.
6. Prepare the build handoff.

Preserve accessibility, first use, error/recovery, and relevant platform contracts.
Label simulations and distinguish working-slice evidence from production verification.
Keep headless interfaces concrete without adding unnecessary screens.
Return changed agreed behavior to its requirement IDs and actual owner decisions.
Avoid discarding reviewed UI obligations under the label of simplicity.

Read selected formal schemas, policies, validators, and independent-review obligations when applicable.
Avoid imposing an older application policy on every document or non-software task.
Identify destination, dependencies, useful increments, IDs, design/data contracts, mitigations, and observable done conditions in BUILD_HANDOFF.md.
Mark preliminary designs provisional while required UI or reconciliation work remains.
Keep compile, schema, or prototype success distinct from a verified finished product.
Continue actual product implementation only under its separate authorization.
Carry known limits and unperformed checks to that continuation.
