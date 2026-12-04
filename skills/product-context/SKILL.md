---
name: product-context
description: Build or read a source-traceable product context from requirements, Figma designs/prototypes, code and reviewed application knowledge before QA planning or test-script authoring. Reuse frozen context for execute-only work; do not infer missing business rules or replace Scout evidence with design data.
---

# Understand the product before probing its UI

This skill does not itself activate a test workflow or expand the user's case set. Current intent is classified by [mino](../mino/SKILL.md). Use [tool-knowledge](../tool-knowledge/SKILL.md) only for the selected source operation.

## Reuse before reading

An execute-only/resume request keeps its original workflow, source, complete IDs, script SHA, target and frozen context. Missing bindings are gaps, not permission to reanalyze requirements. For new/incremental design or authoring, read the existing requirement documents and reviewed context first. Fetch only new/changed/missing sources; no full product UI exploration.

Read requirement and decision text, not just titles. Where a Figma link exists, read exact node structure **and** a rendered reference, plus configured prototype interactions. Keep file key/version/root scope/node ID. Read code only when accessible and relevant; keep repository/commit/path/symbol. Do not claim unavailable code was checked.

## Keep three evidence layers separate

| Layer | Establishes | Does not establish |
|---|---|---|
| Requirement/approved decision | Explicit business expectation and applicable roles/conditions | Current deployment behavior |
| Figma design/prototype | Declared layout/components/text/trigger/actions | Implemented routes, permissions, runtime selectors, PASS |
| Code / Scout runtime | Implementation mapping / actual observed behavior | Authority to silently rewrite an expectation |

Represent each relevant path as entry → role/precondition → current state → action/trigger → expected state → assertion. Each nonempty field needs its source anchor. Missing role, entry, branch or expectation stays unknown; conflicts retain both statements and follow source authority before requesting a missing decision. No drawn interaction does not mean no behavior.

## Freeze and consume the existing Nexus package

Machine-read source content through the appropriate official native Agent skill. Save immutable `quality_document_save` revisions and bind exact IDs; record failed/partial sources honestly. Existing reviewed application knowledge stays in Nexus, not this generic skill.

Build `quality_context_build` with requirement/apps/platform/environment/channel/build, retaining context_id/content_hash. Read required rules/documents/cases/memories/issues and relevant `design_nodes`, `design_interactions`, `design_flows`, `design_gaps` through next_offset/total. Legacy servers lacking design sections expose the exact document revision instead; disclose that no structured server integration exists.

Design gaps are independent from business-readiness issues. A selected subtree may be complete while an outside destination remains unresolved. A context package never proves the requirement implemented or tests passed. For incremental versions, `quality_impact` exposes declared `design_changes` for matching file/root scopes. Changed root scope is unresolved, not removal of every omitted node; no automatic regression shrinkage without case/rule mappings.

## Targeted exploration and reusable paths

Before Scout UI probing, state which case/fact is blocked, the source-backed candidate path, expected new evidence and stop condition. Use an existing verified public page/action where applicable; otherwise verify one candidate through `debug_case` before building the next batch.

A failed probe gets one evidence-based correction. If the next bounded probe still supplies no new fact, stop that path and record sources checked, actual role/environment/build, observations, missing clue and the next needed input. Do not rename the same search, try guessed routes, or switch models to reset the budget. Independent cases continue. Server-returned workflow budgets remain authoritative.

After a path is verified, reuse stable object/page/action identities in existing pages/shared helpers and propose source-linked application knowledge through the normal review flow. Figma nodes/bounds never become verified runtime locators. Formal assertions remain on Scout and retain the original case expectations.

Source/UI drift, mapping repair or stalled probes: read [source/runtime calibration](references/source-runtime-calibration.md). This does not activate a testing workflow for product development.

## Source authority for conflicting expectations

Apply [source authority](references/source-authority.md) before treating a source disagreement as a blocker. Functional logic: confirmed chat > PRD > technical > Figma > cases. UI interaction: confirmed chat > Figma > PRD > technical > cases. Preserve the decision audit; same-rank conflicts need explicit replacement evidence, not timestamps or runtime behavior. Only unresolved decisions block dependent cases. Frozen source/revision changes use the supported change mechanism, not silent baseline edits.

## Case-first and standards

For new work apply [case-first execution](../mino/references/case-first.md) and [user standards](../quality-standards/SKILL.md). Freeze the whole source but prepare only the current case; ask immediately for business gaps, read the answer inbox at boundaries and verify before resuming affected cases. Native third-party sources use [official entrypoints](../tool-knowledge/SKILL.md), not Mino execution proxies. Existing execute-only source/script/profile bindings remain unchanged.
