---
name: run-test-cases
description: Formally run implemented Mino QA cases through CCG Fabric + mino-runner via Nexus MCP, inspect real expect(...) assertions and COS evidence, and report Workbench results. Use for explicit case execution or failure analysis; accepted tasks and unavailable evidence are never PASS.
---

# Formal execution via CCG Fabric + `mino-runner`

Reply in the user's language. Formal QA execution runs through Nexus Fabric MCP tools (`MINO_MCP_TOOL_MODE=golden`, default), never ad-hoc local scripts or silent Computer Use substitutes.

## 1. Golden Path execution loop

1. **Inspect online targets (`fabric_devices`)**:
   - Call `fabric_devices` to confirm the target node/device (`<node_id>:<udid>`, `local:desktop-1` for Desktop hosts, or a Web worker) and lease availability.
   - Desktop targets (`local:desktop-1`) hold an **exclusive GUI lease** with CCG **live screen-cast** (one desktop run per host at a time). Never guess device IDs.
2. **Recover before redispatch (`fabric_runs_list`)**:
   - When resuming, retrying after a timeout, or checking an in-flight execution, call `fabric_runs_list` read-only first. Never blindly duplicate an already-admitted run or replay unknown writes.
3. **Dispatch fixed revision (`fabric_run`)**:
   - Call `fabric_run` once with the frozen **40-char Git SHA**, explicit `cases`, `platform` (`web`/`ios`/`android`/`desktop`), `device_id`, `project_id` / `env_name`, and a stable `client_request_id`.
   - For Desktop runs, pass `--app-path` and `--desktop-driver` options (`electron` / `auto` for Playwright `_electron`, or `mac2` / `windows` for Appium native desktop apps).
   - Run acceptance or queuing is **never** PASS.
4. **Poll status & read centralized evidence (`fabric_run_status`)**:
   - Poll `fabric_run_status(run_id=...)` at bounded intervals until terminal.
   - Inspect per-case statuses, real `expect(...)` assertion records, error traces, centralized **COS** artifact URLs (screenshots, Playwright traces, `_runner_result.json`), and the **MinoWorkbench report URL**.
5. **Explicit cancellation (`fabric_run_cancel`)**:
   - Call `fabric_run_cancel(run_id=...)` only when the user explicitly requests cancellation. A cancellation ACK does not guarantee instant worker exit or clear unknown-write isolation.

## 2. Honest PASS & reporting rules

- **What proves PASS**: Only `framework_status == "completed"` with non-empty test execution, all required `expect(...)` assertions passing, and verified centralized COS evidence.
- **What is NEVER PASS**: Queued/accepted status, zero tests executed, skipped tests, missing or malformed receipts, upload/evidence gaps when visual proof is required, static checks, or local `mino-runner run` dry-runs.
- **Report cleanly**: Share a concise per-case summary (pass/fail/error, key assertions or failure details, COS artifact links) and the **Workbench** report URL in chat; keep bulky artifacts in COS/Workbench.
- **Distinguish failure causes**: Keep unexecuted, fixture/account-blocked, automation error, and product failure separate. Repair only evidenced script issues; preserve original expectations and never retry a failure without new evidence.

## 3. Optional enterprise workflow mode (`MINO_MCP_TOOL_MODE=progressive`)

When operating inside an existing locked multi-source workflow or `execute-only` sheet writeback task:
- Reuse the original `task_id`, `workflow_id`, locked source snapshot, full case manifest, and fixed script revision without re-running source analysis or authoring.
- Use `agent_workflow_get(section="execution", limit=5)` (with `case_order="source_desc"` for tail-first order, or paired `rerun_case_ids` + `rerun_request_id` for authorized retests) and follow the returned `next_action`.
- Use audited `agent_task_reconfigure` on the same task for explicit human mode corrections (see [task phase reuse](../mino/references/guide-reuse-the-correct-task-phases.md)).
- External Feishu/Meegle writeback uses the official native skill plus `source_write_receipt` with verified readback; never replay unknown writes.
- Load deep workflow references only when required: [write recovery](../mino/references/guide-agent-write-recovery.md), [execute-only details](references/guide-execute-only-preparation-is-not-requirement-analysis.md), [visible reporting](references/guide-visible-reporting.md), [ownership/prerequisites](references/guide-ownership-and-prerequisites.md), and [source calibration](references/source-runtime-calibration.md).
