---
name: tool-knowledge
description: Locate official Lark CLI, Meegle CLI and Figma MCP skills and deliver their machine-read sources to Mino. The Agent owns connection, authentication and native tool invocation; Mino owns no execution proxy.
---

# Official skills, native agent invocation

Read [entrypoints](references/entrypoints.json) or discover `integration_entries`. Load only the official skill needed for the current source. Use that tool's installation, connection, authentication, help and paging instructions. Mino does not install these tools or accept their credentials; do not call retired `cli_query`, `cli_execute`, `cli_capabilities`, `figma_read` or `quality_document_figma` proxies.

Native source reading is distinct from target UI testing. Target screenshots, hierarchy, locators, actions and execution evidence remain on Mino Scout through debug/formal execution. Native provider output is requirement/design/source evidence, not runtime PASS.

## Deliver sources, not screenshots or copied fragments

For a NEW whole-source task:

1. Machine-read the original source through its official skill. Resolve resource identity, metadata and every page; preserve original revision and physical positions. Do not assume a displayed fragment or local script count is the full source.
2. Save the original machine-read table and exact complete case-ID manifest. Use [delivery preparation](scripts/prepare_delivery.py) to validate IDs and compute the canonical hash; it does not contact the provider or infer upstream completeness.
3. `source_deliver` receives `provider`, `source_ref`, `source_revision`, truthful `completeness`, `table`, `columns`, `header_rows`, `expected_units`, hash and provenance. A partial source cannot become a locked workflow. Its successful receipt's `read_id` feeds `agent_workflow_init`; scope includes every original case, while attention/preparation are per case.
4. A lost receipt is recovered with `source_delivery_receipt` using the original request ID. Never rebuild the source or replay upstream writes to discover the outcome.

Existing execute-only/resume work uses the frozen source receipt and script revision without rereading providers or reinitializing scope.

For requirement/design content use `quality_document_save` with original link, fixed revision, content and truthful completeness/provenance. Figma uses [the design delivery contract](references/figma.md), not a provider executor.

For upstream create/update/delete, retain the original resource/request identity and read back that exact object/range. Submit `source_write_receipt` with write/readback references and expected/actual hashes. Unknown writes remain unknown and must be reconciled through the native skill, never blindly retried. Source and runtime evidence remain separate.

## One-case Scout binding

Read `agent_workflow_get(section="work_package")` for the current case. A complete `source_case` contains original text/hash, source receipt/content hash and reference. Generate its native literal with `scripts/prepare_case_binding.py <saved-work-package.json>`; merge that declaration into the one case implementation, not a duplicate sidecar. Omitted/truncated work-package text requires the supported exact source section, never a guessed or later provider read. This helper uses supplied bytes only.
