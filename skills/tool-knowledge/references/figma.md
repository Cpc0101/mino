# Figma source-reading contract

Official sources: [MCP guide and skills](https://github.com/figma/mcp-server-guide/tree/b87e166152958ad0cac17c709db63c7cf0e40e56), [REST OpenAPI](https://github.com/figma/rest-api-spec/blob/af027cd20aca8326a41115e4d15bbdf875158e81/openapi/openapi.yaml). Figma skills are published under Figma's developer terms; they are not copied or relabeled as MIT in this bundle.

## Current Mino implementation

The Scout's `mcp/figma` plugin stores a personal access token privately. Workbench configures it under node → design sources. Neither requests nor context documents carry it. This plugin uses fixed official HTTPS GET endpoints, not arbitrary MCP servers or executable scripts. A saved credential is not proof of its scopes or file access; the check operation only proves basic identity access.

1. Discover `figma_read`. `operation=index` with the design URL returns page/frame IDs, flow starts and `version`; follow `next_offset` to `complete`, retaining the same returned version for later pages. Use index `section=flow_starting_points` to page through page-level prototype starts; frame snapshots cannot claim those parent-page fields were read.
2. Choose only relevant root nodes. `operation=snapshot` requires `version` and root IDs (or the link's node-id). Page `section=nodes|interactions|flow_starting_points|gaps`. `complete` refers to that page's section; `scope.complete` refers only to selected subtrees, never the entire file. No root → use index, not a full-file dump.
3. `operation=images` with the same node IDs/version returns temporary PNG render URLs. Treat them as design references; do not retain signed URLs as durable provenance. The node/version is the durable reference.
4. For a new QA design context, `quality_document_figma` saves the complete normalized subtree snapshot as an immutable project document; then `quality_requirement_document_bind(role=design)` binds the revision. Stable request_id replays the original import without rereading the source. Updates use document_id and expected_revision.
5. Read `quality_context_get` design sections from the frozen context. Design is declared, not runtime-verified. Comment and version-list reads are current/unpinned and expose upstream pagination; they are not an acceptance rule. For versions, finish the local page, then use next_cursor with offset=0; only all_pages_complete proves the upstream list is exhausted.

Interactions come only from explicit Figma `interactions` (trigger/actions); legacy transitionNodeID has an unknown trigger. An edge outside selected roots is a gap, not a missing product feature. No prototype interaction is not evidence that an element is inert. Node ID/bounds/layer text are not DOM selectors or runtime coordinates.

Pinned snapshot pages share a credential-scoped, hash-checked Scout cache for up to ten minutes. `cache_hit` means reuse of previously read design data, not fresh authorization or a running-app observation. Switching credentials changes the cache identity; index/current comments are not cached. Existing execute-only workflows use their frozen context, not a fresh Figma read.

401/403: repair credential/scope/file sharing; 404: verify exact file/node/version; 429: honor retry_after and stop sustained retries; oversized response: select smaller roots; version/scope mismatch: preserve the gap. Do not click through a browser as a substitute for a failed source API.
