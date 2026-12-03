## Test-board startup gate

[中文参考](guide-test-board-startup-gate-zh.md). English is the maintained agent reference.

For a multi-step testing task, declare the real `activity_plan`. Execute-only work normally uses `preparation → verification → report` and `intent="execute_only"`, not analysis. Call `agent_task_start(task_id,title,project_id,scope,environment,activity_plan,intent)`. In the **next visible progress message (commentary, not final_answer)**, send the entire returned `startup_message` with a clickable `board_url`; do not defer it until completion. **Continue in the same turn:** immediately call `agent_task_event` with `startup_delivered=true`, a summary containing the original board URL and current action, the actual `phase`, and a concrete `next_action`; then establish/recover the current task's verified workflow binding and perform the next authorized preparation/execution action. Registration or announcement alone never completes the user's task. This proves sending, not user readership. Missing delivery, business task ID, invalid standalone binding, or an ended task prevents testing entry; do not repeatedly retry or switch tools to bypass it.

### Non-interactive exec and compatible model transports

`codex exec` must not receive a terminal startup-only response. Do not wait for another user turn after announcing the board. If the transport does not reliably preserve commentary, keep the startup text **alongside the following tool call in the same model response**, rather than sending content-only text with no tool call. A reasoning sentence saying “commentary” is not evidence of the emitted message channel. Desktop retains its ordinary intermediate progress messages; do not suppress them or move every receipt to the final answer.

Continue only authorized work. A real missing credential/decision, unavailable dependency, unknown write, or exhausted recovery budget still requires a factual non-final blocker/checkpoint with the original identities; do not force dispatch, invent bindings, or automatically restart an exited exec. Hooks installed but not trusted/active are not a guarantee, and the pre-workflow startup interval has no verified workflow Stop guard.

For opt-in CLI protection, use [exec startup protocol](exec-startup-protocol.md): the bundled runner injects this rule and audits structured exec events. Startup-only completion returns a nonzero checkpoint instead of apparent success; it does not resume/replay or decide business PASS. This supplements, not replaces, the workflow/Scout execution and final-report gates.

Reuse one `agent_task_id`. After compaction/resumption, `agent_task_get` recovers phases, questions/answers, scope, and URL; do not create a substitute task. Explicitly report each local analysis/authoring batch using `phase`, factual `summary`, and `next_action`, plus changed scope/environment. Phases are analysis / case_design / authoring / preparation / verification / report. Ask real questions immediately; read and acknowledge answers, then verify them.

For genuinely empty case sources: bootstrap → draft → write/publish manual cases → read back → init/lock. Debug execution and formal execution require a locked workflow. Independent read-only calls are diagnostics, not whole-task progress.

This skill selects routes and startup gates; the specialized skills handle authoring, checks, and execution. For continued debugging, account conflicts, authentication, or OTP, read [session/authentication](../../write-test-cases/references/session-authentication.md). A chat is not an execution session; workflow resumption does not prove old sessions stopped, resources were released, or browser authentication survived.


For NEW explicit QA with current trusted hooks, explicitly arm `install_codex_guard.py --activate-startup-session <real-session-id> --profile testing|execute-only` before preflight/registration. Startup-only activation does not claim a workflow, dispatch or resume old tasks. Genuine preflight blockers use `--checkpoint-startup-session` with reason/next-action/evidence and the exact non-final receipt; optional maintenance or unrelated missing history are not blockers. After verifying the current owned workflow, explicitly promote through --activate-session. Startup protection remains until phase, binding and actual accepted progression exist, then hands over to the unfinished-workflow guard.

### Full startup and long-task closeout

Declaration must be followed by actual phase/next_action, an owned CURRENT workflow binding, then accepted preparation/authoring/debug/formal progression. A get/list/link/heartbeat is not actual progression. Explicit startup activation and verified workflow promotion close the pre-binding Stop gap when hooks are available. A first action still does not complete the long task: follow authoritative current-scope next_action, wait/review original execution receipts and finish the appropriate report. Only authoritative closeout or an evidenced non-final blocker/budget checkpoint permits final_answer/task_complete. Do not force execution outside authoring-only scope.
