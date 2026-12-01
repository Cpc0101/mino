## Test-board startup gate

[中文参考](guide-test-board-startup-gate-zh.md). English is the maintained agent reference.

For a multi-step testing task, declare the real `activity_plan`. Execute-only work normally uses `preparation → verification → report` and `intent="execute_only"`, not analysis. Call `agent_task_start(task_id,title,project_id,scope,environment,activity_plan,intent)`. In the **next visible message**, send the entire returned `startup_message` with a clickable `board_url`; do not defer it until completion. Then call `agent_task_event` with `startup_delivered=true`, a summary containing the original board URL and current action, the actual `phase`, and a concrete `next_action`. This proves sending, not user readership. Missing delivery, business task ID, invalid standalone binding, or an ended task prevents testing entry; do not repeatedly retry or switch tools to bypass it.

Reuse one `agent_task_id`. After compaction/resumption, `agent_task_get` recovers phases, questions/answers, scope, and URL; do not create a substitute task. Explicitly report each local analysis/authoring batch using `phase`, factual `summary`, and `next_action`, plus changed scope/environment. Phases are analysis / case_design / authoring / preparation / verification / report. Ask real questions immediately; read and acknowledge answers, then verify them.

For genuinely empty case sources: bootstrap → draft → write/publish manual cases → read back → init/lock. Debug execution and formal execution require a locked workflow. Independent read-only calls are diagnostics, not whole-task progress.

This skill selects routes and startup gates; the specialized skills handle authoring, checks, and execution. For continued debugging, account conflicts, authentication, or OTP, read [session/authentication](../../write-test-cases/references/session-authentication.md). A chat is not an execution session; workflow resumption does not prove old sessions stopped, resources were released, or browser authentication survived.
