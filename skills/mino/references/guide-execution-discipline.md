## Execution discipline

[中文参考](guide-execution-discipline-zh.md). English is the maintained agent reference.

- Execute/resume locked workflows with original task/workflow IDs, source snapshot, complete `expected_units`, and revision; do not reread/init. For NEW “write all/run all” work, machine-read the entire original ID list via MCP Feishu CLI (or configured source CLI), then init/lock. No screenshots or manual copying as source substitutes.
- Follow each batch's `coverage.next_actions` stage/action; `next_units` is only the first ten IDs. Only `all_implemented=true` proves all scripts implemented; only `all_verified=true` proves the whole set formally passed. `testing_closed` requires all targets executed/fully judged and no active investigation/unknown writes. Blocked/deferred do not close testing; `complete` is a compatibility alias. Existing file count and `case_ids=[]` are not source totals.
- New user messages require reclassification first. Only same-task supplements/resume justify recovering and continuing. Hooks store continuation, detach on new messages, and prevent premature stopping only in the explicitly rebound test turn. Nexus does not launch/wake external agents.
- MCP tool names replace dots with underscores: `agent.guide` → `agent_guide`.
- Query projects/apps/devices/channels before formal dispatch. Repair parameter omissions using schema and returned mappings; ask only about real business ambiguity/authorization gaps.
- Edit the local authoring workspace. `debug_case` binds it without checkout/commit. Formal runs use fixed Git revisions in isolated task/attempt workspaces. MCP does not edit local files.
- In new authoring sessions, observe and verify locators before expanding cases; remote nodes are formal execution only. Report missing debug capabilities honestly.
- Before pushing scripts, run `mino-scout check --require-cases .`, fix actionable findings, and rerun.
- Never put credentials, OTPs, tokens, or one-time installation credentials in replies/logs/memory/commits.
