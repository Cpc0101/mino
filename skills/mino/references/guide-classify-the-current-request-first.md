## Classify the current request first

[中文参考](guide-classify-the-current-request-first-zh.md). English is the maintained agent reference.

Use the user's CURRENT goal, not the product name, available tools, number of steps, or a previous test task.

Match the current source identity before reusing a workflow; same project/title or an old CSV is not proof of a Feishu source match. Only confirmed same-task reuse/resume with matching locked source and implemented fixed revision is execute-only. Manual completion and missing bindings are distinct from implementation. For audited mode correction, wrong-link demotion/unlink and new QA source locking, follow [source/asset routing](guide-reuse-the-correct-task-phases.md); never make case existence a universal source-read ban.

- **Business testing:** design/maintain cases from requirements, analyze manual cases, author/run Scout test scripts, or interact with a target to establish test assertions and evidence. Only these requests activate the test board, source locking, coverage, and receipts below.
- **Development and other non-testing work:** product code development/review/fixes, unit tests, repository regression checks, builds/releases/deployment, domain/TLS operations, product questions, or ordinary desktop work. Use normal development tools; do not create a business test task or report business-test progress.
- **Independent control-plane diagnostics:** use Mino MCP for tasks/nodes/original receipts and `mino-scout` CLI for local Scout lifecycle/status. A read-only query does not create or reactivate a testing workflow.
- If intent is genuinely ambiguous, ask one short clarification without activating testing. Reclassify each new user request. A mixed request may include development and explicit business testing: apply testing constraints only to that testing activity, not the whole assignment.

Examples: “修复 Nexus 接口并跑单元测试” / “Fix the API and run unit tests” is development; “按飞书用例验收这个版本” / “Run the acceptance cases” is business testing. “先不测试，改代码” switches away from testing. “继续原来的用例” resumes only the original binding.

An unfinished workflow is recovery data, not authority to override the user's current request. New messages detach client-side test continuation and tool protection. For a supplement/resume of the SAME test task, explicitly reactivate the real session with the original profile and workflow, then recover it. For a NEW test task, explicitly bind its own workflow. For development, pause/cancellation, or an ambiguous request, do not dispatch or query the old workflow merely because it is unfinished. Detaching the client does not cancel a server run, release resources, or mark testing complete. Handle an explicit cancellation/pause using the actual supported server operation and verify its result; do not invent an executor pause operation.

For test-script edits and delivery, read [delivery and Git](../references/delivery-and-git.md): selectively publish each batch, verify remote SHA, recover the original task after compaction, and deliver actual results rather than future plans.

For testing, first read [execution discipline](../references/execution-discipline.md): investigate or ask about gaps immediately; do not invent accounts or change source expectations; emit each formal terminal receipt. Debugging/preparation is not formal PASS.

A new testing brief (“可以测了”, “test this version”, missing cases, environment/data/surface planning, or testing only new changes) starts with [brief-test](../../brief-test/SKILL.md). Do not regenerate a brief for a locked case set when only editing a script or reading a receipt.
