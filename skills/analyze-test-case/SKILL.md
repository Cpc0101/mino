---
name: analyze-test-case
description: Analyze existing manual test cases into automatable preconditions, actions, expectations, and evidence plans; lock the source snapshot and identify gaps. Use for case conversion or incomplete script coverage, not product development or unrequested scope expansion.
---

# Analyze existing cases

Respond in the user's language; retain source text and UI literals.

Read [feedback-driven review](../mino/references/feedback-driven-review.md) when reviewing negative-action triggers or missing batch coverage, and [execution discipline](../mino/references/execution-discipline.md) for testing. Investigate/ask about gaps immediately; do not invent accounts/change source expectations. Formal terminal receipts are visible; debugging/preparation is not PASS.

Convert existing manual cases into executable, reusable Python: fix WHAT to verify first, then determine HOW on real Scout devices. Python/flows/scripts remain available; the snapshot describes manual cases, not a new action language. A prompt, empty sheet, or unresolved environment/surfaces/scope goes through [brief-test](../brief-test/SKILL.md) first. Preserve its `in_scope` while locking the original full case set.

## Source versus implementation

`requirement_list`/`case_list` are indexes/source entrances, not the full source. Machine-read the source_url or supplied file and confirm content/scope. Retain provenance and original expectations; do not infer new expectations from current UI.

## Full-set gate before the first script

“All cases” means the original source details, not current `tests/` files or the runnable device subset. Read and lock the full manifest first. Feishu must use MCP `cli_query` with `feishu`:

1. `wiki +node-get` resolves the actual node/object token.
2. `sheets +sheet-list` supplies sheets, row bounds, and revision.
3. `sheets +cells-get` reads the COMPLETE range; deduplicate stable IDs into `expected_case_ids`.

Use current CLI help for options. Do not expose credentials/tokens or dump full documents in replies/repositories. Other source types also require complete machine reading and version/hash.

Record source_url; spreadsheet_token/sheet_id/range/revision or file hash; complete unique expected_case_ids/expected_total; implemented/path_validated/formal_verified/blocked/missing; missing/verification_missing/blocked_units/next_units; implementation_complete/verification_complete; all_implemented/all_verified (`complete` is only an implementation_complete compatibility alias).

Obtain a successful `read_id` through `case_source_list → case_source_read`. Initialize using `source_read_id` and the full `target_matrix` (app/platform/environment/channel/build; language/input variants use full inputs_hash). Nexus locks source/expected_units from that receipt. `units` may be a subset, defaulting to all; the rest remain visible pending. Duplicate/empty IDs, truncated reading, or unconfirmed scope block locking—never guess. Compare current scripts against expected IDs, not vice versa. Any total claim must equal expected_total or explicitly disclose blocked/remaining IDs.

For each case:

- Preconditions: environment/build/account identity/state/permissions/data; distinguish known, device-verifiable, and unavailable prerequisites.
- Actions: source goal/apps/pages/data. Text labels are not selectors; verify real locators through Scout.
- Expectations: check requirement/technical design/decisions and distinguish headers, filters, business groups, forms, and historical data. Split all atomic checks into facts, observable evidence, and assertions. Opening/clicking is not the expected business result.
- Cleanup: changes, provably reversible operations, and writes that must not be blindly repeated.

Use node/text/data/visual evidence for every expectation. Ask only about concrete ambiguity that changes the verdict; continue independent analysis/collection. Source gaps and product nonconformance are distinct, not both script failure.

## Source variables and execution snapshots

Feishu is the source-of-truth authoring entrance. New cases use top-level literal `CASE_SOURCE`, not duplicate YAML:

```python
CASE_SOURCE = {
    "kind": "feishu_sheet",
    "url": "https://example.feishu.cn/wiki/TOKEN?sheet=SHEET_ID",
    "sheet_id": "SHEET_ID",
    "range": "A2:H1000",
    "case_id": "order_total",
    "columns": {"case_id": "A", "preconditions": "D", "steps": "E", "expectations": "F"},
}
```

Use actual source URL/sheet/range/ID/columns. Match the unique cell ID, not a movable row number. Each precondition/action/expectation occupies one line; use stable `P1:`/`S1:`/`E1:` IDs or nonempty-line order when absent.

Scout reads current source through its authorized local Feishu plugin before each execution, fixes content hash/location/read time, and archives it in that run. Users maintain Feishu and Python, not snapshot files. Failed/incomplete reading, duplicate IDs, absent expectations, or reference mismatch blocks execution; do not fall back to old snapshots.

Map `prep/do/check(title, source_ref="P1/S1/E1")` to source items. Multiple blocks may reference one source item; changed source structure requires Python/business-assertion review. Static checking validates variable configuration; execution records prove source coverage/assertions. Existing same-name YAML is compatible, but delete it when migrating to CASE_SOURCE; never maintain two sources. Credentials/OTPs come from project account resources, not source variables/sheets.

## Authoring handoff and completion levels

Map every source item to setup/action/effective assertions, dependencies, and missing data; determine target app/device and continue with [write-test-cases](../write-test-cases/SKILL.md). Verify reused prerequisites actually establish this case's state.

- Static mapping complete: references/files validate.
- Path executed: real-device actions have observation records.
- Expectations verified: every expectation has an effective executed assertion and evidence. A credible product failure is a valid automation artifact; report its failure evidence.

Screenshots/titles/static checks alone are not complete testing. Preserve blocked/probe records and continue fixing locators/assertions; collection is not PASS.

For multi-round work, use [workflow ledger](../mino/references/workflow-ledger.md) via Nexus MCP to track analysis/authoring/preparation/verification separately. Record concrete repeated/source gaps; analysis completion is not path/expectation verification.

Separate source prerequisites, required data, tested behavior, and auxiliary labels. Missing asset inventory does not add inventory/label approval gates. Track data producers/consumers/runtime references and cross-page/app relationships. Prepare within authorization; repository scripts execute explicit operations, not autonomous replenishment policies. Analysis-only requests do not run cases.

## Source authority for conflicting expectations

Apply [source authority](../product-context/references/source-authority.md) before treating a source disagreement as a blocker. Functional logic: confirmed chat > PRD > technical > Figma > cases. UI interaction: confirmed chat > Figma > PRD > technical > cases. Preserve the decision audit; same-rank conflicts need explicit replacement evidence, not timestamps or runtime behavior. Only unresolved decisions block dependent cases. Frozen source/revision changes use the supported change mechanism, not silent baseline edits.
