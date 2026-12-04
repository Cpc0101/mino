---
name: design-test-cases
description: Design or incrementally maintain manual QA cases from multiple requirement and technical documents plus reviewed application knowledge, preserving versions and traceability. Existing-case script conversion uses analyze-test-case; do not expand locked execution scope or activate for product development.
---

# Multi-document and history-based case design

Read [feedback-driven review](../mino/references/feedback-driven-review.md) for negative-action matrices/human corrections.

Start only explicit QA through [mino](../mino/SKILL.md). Product development, architecture discussion, and independent knowledge maintenance do not create test boards. Check actual `quality_*` MCP schemas; report missing deployment capabilities rather than claiming stored data.

## Business identity and sources

- Use stable `quality_feature_save` feature IDs and per-release `requirement_save` requirement IDs/feature_id. Multiple app documents about the same requirement share its identity.
- Read `quality_requirement_documents`; register requirement/technical/API/config/model-table/decision/case sources per app with role/app_ids/relation. Unread links are not complete documentation.
- Read Feishu documents through the official native Lark skill; sheets use wiki +node-get → sheets +sheet-list → sheets +cells-get. Follow current help/schema for commands/pages/ranges. Other sources use supported machine-reading tools.
- `quality_document_save` stores actual content, 2D tables, source_url, and provenance (revision/sheet/range/full-reading basis). Updates require document_id/expected_revision; bind exact revision_id with `quality_requirement_document_bind`. Preserve stable request_id for unknown responses; query/retry the same request, not a new identity.
- Mark completeness honestly: failed/partial/unknown/not_read are not complete. Locate conflicting statements and applicable surfaces; apply source authority before blocking, never current code behavior.

## Freeze this design context

Use `quality_context_build(mode="design")` with requirement/apps/platform/environment/channel/build; historical reproduction uses baseline_id/exact target. Keep returned context_id/content_hash; do not mix later “latest” revisions.

1. Paginate `quality_context_get` rules/documents/cases/memories/issues using offset/limit through each total.
2. For each document revision, paginate `quality_document_get` content and table to complete; use next_offset, not client UTF-16 string length.
3. Applicable approved business rules are not semantic top-K truncated. Strategies/defects/fixtures use memory_selection_limit; inspect memory_total_applicable and build another focused package if needed. Selected memory is not the whole library.
4. For ready_for_generation=false, separate concrete gaps. Independent cases may become drafts; cases depending on unknown expectations remain unresolved, not published acceptance cases.

## Design and incremental revisions

Decompose states/rules/cross-surface differences; use actual table axis values for matrices. Each case retains stable case_id, setup/data/actions/expectations, source revision/anchor, business_rule_ids, applicable targets, and evidence channel.

- Business rules define expectations. Technical documents and fixed-commit mappings explain APIs/state/risk; historical behavior never changes expectations.
- Version model/config lists as datasets, covering real selectable/explicitly forbidden options. Do not invent model IDs/sizes/prices/production rules.
- Read historical `quality_baseline_get` fully. Before publication, compare old baseline with frozen after_context_id through `quality_impact` when supported; after publication use after_id. Code changes specify repository/full base/head commits/paths. `analysis_complete=false` means suggested cases cannot justify scope reduction.
- Stable IDs survive renaming. Separate additions/revisions/retirements; preserve old baselines and unchanged core regression. Explain changes and count user-requested subsets separately from the full source set.
- Propose confirmed code/rule/case implementation mappings through [retain-test-knowledge](../retain-test-knowledge/SKILL.md). Unreviewed mappings are not regression-completeness evidence.

## Publication and execution

When writeback is requested, publish manual cases through supported external document CLI and read back the same range. Only those returned original IDs lock expected_units. Without destination/write support, deliver importable content and concrete gaps; no browser substitution or draft-as-published claims.

For independent pre-testing design delivery, supported `quality_baseline_publish(kind="design")` fixes analysis_summary, requirement revision, apps/surfaces/optional channels, cases/rules without build/environment/script SHA. Read back baseline; conclusion is `not_requested`, not execution. If unsupported, deliver an unpublished design, not fabricated parameters.

After scripts/static checks/full SHA, separately publish an execution baseline with expected_requirement_revision/parent_id/targets/script_commit/case_ids/retirements/case_rule_links. Unresolved conflicts/unknown completeness/source-removal candidates block publication; link counts are not verified coverage.

Historical Sheets: Workbench multi-version XLSX export, or `quality_baseline_sheet_plan` followed by actual external Sheet CLI writes/new-page readback. `external_write_performed=false` means no external write; do not overwrite history.

Existing source → [analyze-test-case](../analyze-test-case/SKILL.md) → [write-test-cases](../write-test-cases/SKILL.md); formal execution → [run-test-cases](../run-test-cases/SKILL.md). Context readiness/baseline publication/static checks are not PASS.

Link independent design deliverables with `agent_task_link(kind="design_baseline", reference=<baseline ID>)` before completing the task. Use case_revision_ids to lock reused/revised cases and expected_design_baseline_id (empty for first publication) to confirm the current design baseline. On conflicts, read/review differences; do not silently adopt latest.

For an existing design baseline, freeze current inputs, then call `quality_design_route(before_id,after_context_id,task_id)`. `reuse_design` requires unchanged revisions/material/rules/known impact; otherwise revise_design registers changes. Retry identical inputs with original task_id. Unknown impact is not “no regression”; compare published baselines to establish actual case changes.

## Source understanding and tool contracts

For new/changed requirements or missing page-entry knowledge, read [product context](../product-context/SKILL.md) before UI probing. For the selected Feishu/Figma operation use [tool knowledge](../tool-knowledge/SKILL.md); installed CLI contracts and frozen source versions are authoritative. Existing execute-only work never rereads these sources.

## Conflicting or pending expectations

Resolve source differences using [source authority](../product-context/references/source-authority.md): functional logic uses confirmed chat > PRD > technical > Figma > cases; UI interaction uses confirmed chat > Figma > PRD > technical > cases. Adopt the highest applicable explicit decision and continue, preserving adopted/overridden anchors, revisions, target/timezone and affected case IDs. Only unresolved highest-rank contradictions or missing decisions block dependent cases (requirement_conflict/requirement_pending); observations are not an oracle, and independent untouched cases remain not-executed.

Do not publish the dependent draft as a confirmed expectation or silently remove it from locked expected_units. It cannot be a smoke acceptance gate until resolved. If smoke scope is not yet locked, select only confirmed independently runnable cases and disclose exclusions/counts. If already locked, preserve the blocked member and partial coverage; changing smoke selection requires explicit audited scope correction, not silent removal. Escalate the source decision, version the approved answer and re-lock the affected expectation before formal verification. Never use a pending member's exclusion to claim complete release coverage.

## Case-first and standards

For new work apply [case-first execution](../mino/references/case-first.md) and [user standards](../quality-standards/SKILL.md). Freeze the whole source but prepare only the current case; ask immediately for business gaps, read the answer inbox at boundaries and verify before resuming affected cases. Native third-party sources use [official entrypoints](../tool-knowledge/SKILL.md), not Mino execution proxies. Existing execute-only source/script/profile bindings remain unchanged.
