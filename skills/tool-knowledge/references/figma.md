# Native Figma design delivery

Use Figma's official MCP/skill entry from `entrypoints.json`. Agent owns the connection and invocation; Scout no longer stores Figma PATs or executes Figma REST requests.

Read only relevant roots and follow upstream paging. Retain file identity, exact revision/version, selected node IDs, prototype interactions, explicit missing/out-of-scope edges, machine-readable output and source references. Mark completeness only for the selected subtree, never for an unread whole file.

Save complete design content through `quality_document_save`, then bind its immutable document revision as `role=design` through `quality_requirement_document_bind`. Preserve the original source link and version in provenance. If supplying the existing `schema_version=1, kind=figma` normalized snapshot, keep its original file/version/scope, nodes/interactions/gaps, canonical hash, `test_result=not_executed` and `business_rules=not_inferred`; malformed or partial snapshots cannot be marked complete.

Figma layer IDs/bounds are not runtime locators. Design renders are not actual-app screenshots. Historical/design observations do not supply PASS. Missing design content is a source gap, not proof of a missing application feature.

On provider errors follow the official skill: repair auth/file access, preserve the original resource identity, honor rate-limit hints and report concrete failures. Do not substitute a target browser probe for failed source reads.
