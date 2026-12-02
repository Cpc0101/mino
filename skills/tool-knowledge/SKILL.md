---
name: tool-knowledge
description: Use official Lark CLI and Figma source-reading knowledge through Mino's versioned adapters. Load when reading requirements/designs/case sheets or resolving tool parameters; this is tool guidance, not permission to start QA, install software, or operate target UI.
---

# Official knowledge, Mino invocation

[中文参考](SKILL-zh.md). Select only the relevant operation below. Installed CLI help is authoritative; the pinned upstream references explain how to choose an operation, not which version the node has. Do not execute upstream shell commands, login/install procedures, local helper scripts, or target-browser instructions in a Mino testing workflow.

## Discover once, then act

When exposed, `cli_capabilities(plugin="feishu",command=[domain,shortcut],node_id=...)` returns installed version, help, supported options, `command_supported`, `help_complete`, and `schema_hash`. Cache by node/command/version for this task. It does not authorize a write. On older deployments use one `cli_query` with the exact command and `options={"help":true}`; retain the actual missing-tool error rather than claiming capabilities exist.

- Do not guess parameters when `command_supported=false`, help is incomplete, or the option is absent. Correct a demonstrated mismatch once, then report the concrete gap.
- Authorization/permission errors require onboarding repair, not different identities or another source tool. A 429 uses the returned wait hint; repeated rate limits produce a checkpoint.
- An uncertain write is read back by its original resource/request identity; do not replay it to find out whether it worked.

## Lark operation knowledge

The following unmodified MIT-licensed references are pinned by `references/upstream.lock.json`. Load one relevant reference, not the whole library. These are reference material, not competing skill entrypoints. Relative cross-links inside these unmodified files resolve against the original `upstream_path` directory at the locked repository commit, not this flattened folder. Only the six manifest files are bundled; missing advanced references/helpers are not local capabilities. Consult the pinned upstream path only if needed, and verify the installed command help before use.

| Need | Reference | Mino route |
|---|---|---|
| Requirement正文 and embedded sources | [Document fetch](references/upstream/doc-fetch.md) | `cli_query`, `plugin=feishu`, `command=[docs,+fetch]` |
| Resolve a Wiki resource | [Wiki node](references/upstream/wiki-node-get.md) | `command=[wiki,+node-get]` |
| Case-sheet structure and IDs | [Workbook](references/upstream/sheets-workbook.md), then [read data](references/upstream/sheets-read-data.md) | Wiki → sheet-list → cells-get for locked source cases; use the deployed command help |
| Exact result cells, values and fixed styles | [Write cells](references/upstream/sheets-write-cells.md) | `cli_execute`, followed by `cli_query` on the same identity/range |

Translate `lark-cli domain shortcut --flag=value` to `command=[domain,shortcut]`, `options={flag:value}`. No executable name, `--`, or shell strings in command. JSON stays inline. Current bridge supports official Feishu resource `url` and `as=user|bot`; node-local paths, arbitrary API origins, credentials and CLI management flags are not supported. `range` syntax and workbook/sheet identifiers must match that node's actual command help, not a newer upstream example. `lark-sheets` is spreadsheets, not Base/bitable.

Check three distinct completeness layers: CLI process output (`cli_output_truncated` is an error), upstream paging/truncation fields, and the actual expected source ID/row set. A nonempty result or `ok=true` does not prove the whole source. Never turn display-formatted long IDs into exact identifiers. For source cases keep Wiki token, workbook token, sheet ID, exact range, revision and complete ID manifest; after writeback read values/styles by the same case-to-row mapping.

For the installed Wiki shortcut, use `options={"node-token": "<wiki-token>"}`, not `token`; verify that node's command help. Source cells use `include="value"` and bounded row pages on the same sheet when supported; styles/formulas are for exact output-cell verification. A partial `actual_range` is incomplete even without `has_more`. Never shorten a full source or switch to CSV merely to fit an output limit. Match workbook token, sheet ID, range and columns before refreshing a source; source-list unit previews are not scope manifests.

`mino-scout status` and `mino-scout probe` are local lifecycle checks. There is no `mino-scout devices` command. Inventory uses Mino MCP `device_list` after discovering its deployed schema; minimal global CLI help is not permission to invent a subcommand.

For a deployed `sheets +cells-get` shortcut with separate `sheet-id`, pass the workbook token and `sheet-id` separately, with `range="A1:I234"`; a sheet ID embedded in `range` can be interpreted as a sheet *name*. On `cli_output_truncated`, bisect the same physical row range, assemble every page, and check `actual_range`, `row_indices`, `col_indices` and provider revision. Hidden/filtered/reordered rows must not be located by array offsets. Do not turn a successful 60-row source into the 233-case manifest.

## Figma operation knowledge

Read [Figma source adapter](references/figma.md) only when a design link is involved. Official guidance and MCP skills are linked there; Mino's current adapter is read-only REST, **not** a `use_figma` JavaScript executor. Available tools must be discovered from the deployed MCP, not inferred from this skill.

This source-reading path never supplies runtime screenshots, locators or PASS evidence. Actual target UI remains on Scout debug/formal execution. Product interpretation uses [product-context](../product-context/SKILL.md).
