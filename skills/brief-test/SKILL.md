---
name: brief-test
description: Turn an explicit QA request into a factual brief covering environment, target surfaces, scope, matrices, operational prerequisites, and result writeback. Use for new testing prompts, empty cases, or incremental/environment-specific QA; not generic requirements or product development. Continue only the next steps the user requested.
---

# Testing brief

For traversal/environment differences/full acceptance read [testing plan](../mino/references/testing-plan.md); do not claim unsupported deployment capabilities. Read [execution discipline](../mino/references/execution-discipline.md); never invent environments/packages/model IDs/expectations.

The brief replaces manual organization, not approval. Publish it visibly, then continue the already-requested next actions without redundant permission questions. Unknown cells are recorded/skipped while independent work proceeds. A brief-only request does not authorize script execution or external writeback. Ask when continuing would choose the wrong object (unmatched projects, unresolved destination/write capability), not about facts already supplied or verified. Locked-source script edits/receipt reads skip a new brief.

## Read actual sources

1. project_list: use a unique/matching project; ask only when none matches.
2. requirement_list: align title/links or register the known requirement below.
3. resource_env_get: use existing environment names alongside config.yaml envs.
4. repo_apps_get: align app keys/platform/environment identity.
5. Official native Lark skill: documents use `docs +fetch`, doc=<URL>, doc-format=markdown; sheets use wiki +node-get → sheets +sheet-list → sheets +cells-get. Keep token/sheet_id/range/revision; use actual CLI help options.
6. When operational configuration is explicitly requested, read available `zhw-ops-shared` and query/write/read back test/qa within this task.

Preserve actual permission/truncation/CLI errors; failed reading is not an empty sheet. Continue independent work.

## Multiple documents and releases

Share requirement_id across app documents and feature_id across releases. Read quality_requirement_documents; machine-read/save provenance/completeness and bind exact revisions. A single source_url is not all sources. Freeze app/platform/environment/build using quality_context_build; read all context sections and document content/tables. Record gaps/conflicts. Historical baselines retain their targets/rules; current code/title does not overwrite them. Missing tools are explicit gaps, not fictitious team-memory use. Empty/new/incremental cases use [design-test-cases](../design-test-cases/SKILL.md); existing-source scope uses analyze-test-case.

## Visible brief, then requested work

```text
Requirement:
Feature / release / baseline:
Context ID / hash:
Documents: type / applicable targets / revision / completeness
Case sheet / data sheet:
revision / sheet_id / range:
Environment: name / source evidence
Targets: surface / app key / platform / intended fact / evidence channel
Scope: test / skip / regression / blocked / execution order
Matrix: cell ID / axes / expectation source / evidence / prerequisite / disposition
Prerequisites: action / system / affected cells
Writeback: requested destination
Unknown/skipped: gap / checked sources / independent work
```

Only these evidence channels:

| Channel | Proves |
|---|---|
| fabric_ui | Target UI facts recorded through CCG Fabric + `mino-runner` |
| ops_readback | Operational query/write readback |
| external_measure | Exported-file/slicer/other non-UI measurements |

Do not use UI evidence as slicer dimensions or operational-field evidence.

Register requirement_save immediately once project/title/links/app_ids are known. Existing agent_task_id uses agent_workflow_draft with a brief note up to 2000 characters. A verified empty sheet follows bootstrap → draft → requested case write → readback → init/full-set locking; never lock before successful readback.

## Environment and targets

Use the named environment mapped to actual resource_env/app envs; “test is undeployed, use pre” means pre. Missing known app identity goes through repo-config; unresolved identity stays unknown while other targets proceed. No invented URLs/packages/environment names.

Each requested surface has a target row. Unmatched UI targets are unknown/skipped. Slicer/export measurements use external_measure with specified quantity/source, independently of UI cases.

## Coverage matrix

Build axes only when source prompt/requirements/tables supply them (model IDs/plans/types/dimension rules). Values come from actual cells/statements, not guesses. Missing axis/expectation means unknown/skipped for that cell, not a whole-task halt.

Each cell has stable ID (case ID when available, otherwise stable axis combination), expectation/source anchor, evidence channel, prerequisite `none|ops_config|data_missing`, and disposition `in_scope|skip|regression|blocked`. Explicit user exclusions/source-not-ready items are skip. An unread screenshot-based exclusion is an unresolved statement, not permission to stop other cases.

## Incremental scope

Compare current revision/rows with original workflow via agent_workflow_get only when this request actually resumes that test task. New/changed-only requests use those rows in_scope; unchanged core rows are recorded regression but not run. New-first/core-regression-next requests continue regression after new cases reach terminal states. Without an earlier revision, treat the complete readable sheet as inventory; approximate prompt counts are clues, not totals. analyze-test-case locks full expected_units; current execution uses in_scope and reports the actual subset.

## Prerequisites and writeback

For prep=ops_config, perform requested configuration first and read back, then validate UI. Use zhw-ops-shared for test/qa; production keeps existing ops-cli boundaries. Successful readback proves preparation, not business PASS. Failed dependent cells remain blocked; others proceed.

When case design/writeback is requested and the sheet is empty or matrix expectations lack rows, use official native Lark skill writes with original-source expectations. Check help/schema before writing; include required CLI confirmation flags for already-authorized writes. Read back the same range before analyze-test-case. Write result rows to the user's requested sheet without editing original expectations. Missing write capability becomes a concrete gap; no browser substitution.

## Handoff

Do not ask “shall I start?” after an already-authorized brief. Brief-only stops at the requested artifact; missing known app identity uses repo-config; existing/read-back cases use analyze-test-case with in_scope; prerequisites and independent cells proceed separately; requested scripts use write-test-cases and requested execution uses run-test-cases, respecting the brief's scope/regression order.

## Source understanding and tool contracts

For new/changed requirements or missing page-entry knowledge, read [product context](../product-context/SKILL.md) before UI probing. For the selected Feishu/Figma operation use [tool knowledge](../tool-knowledge/SKILL.md); installed CLI contracts and frozen source versions are authoritative. Existing execute-only work never rereads these sources.
