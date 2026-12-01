中文翻译；[英文主版本](guide-test-board-startup-gate.md)。按需阅读，保留原文/UI/API 字面量。

## 任务看板启动门禁

测试多步任务先按用户意图声明真实 `activity_plan`：仅执行已有脚本是 `preparation → verification → report`，不能默认 analysis，并同时传 `intent="execute_only"`；然后 `agent_task_start(task_id,title,project_id,scope,environment,activity_plan,intent)`。**下一条可见对话**完整发送返回的 `startup_message`，其中的 `board_url` 用可点击链接呈现，不等到测试结束再发。随后 `agent_task_event(task_id,event_id,startup_delivered=true,summary="已发送原 board_url；当前业务动作",phase="<本次真实阶段>",next_action="下一项具体工作")` 声明已发送。该声明不证明用户已读。未声明、缺少业务 task_id、绑定独立调用或已结束任务，测试入口拒绝执行；不能反复重试或换工具绕过。

全程复用同一个 `agent_task_id`；压缩或续接先 `agent_task_get` 恢复阶段、问题、答案、范围及链接，不新建替代任务。每批本地分析/编写显式上报 `phase`、业务 `summary`、`next_action`；必要时补充 `scope` 与 `environment`。阶段为 analysis / case_design / authoring / preparation / verification / report。真实问题立即 question；读取用户答案后 acknowledge 并继续核验。

空用例来源先 bootstrap → draft → 补写发布人工用例 → 回读 → init 锁定；debug_execute 和正式执行必须关联已锁定工作流。只读独立调用归入技术诊断，不代表整项任务进度。

本技能只负责**选路和启动门禁**；具体编写、自检与执行分别转到对应技能。

继续调试、租号冲突、认证前置或 OTP 排障时，先读 [会话、认证与验证码闭环](../../write-test-cases/references/session-authentication-zh.md)。同一 chat 不等于同一执行 session；业务工作流续接不能替代旧 session 的显式停止/释放核验，也不能默认继承浏览器登录态。
