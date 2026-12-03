中文翻译；[英文主版本](guide-test-board-startup-gate.md)。按需阅读，保留原文/UI/API 字面量。

## 任务看板启动门禁

测试多步任务先按用户意图声明真实 `activity_plan`：仅执行已有脚本是 `preparation → verification → report`，不能默认 analysis，并同时传 `intent="execute_only"`；然后 `agent_task_start(task_id,title,project_id,scope,environment,activity_plan,intent)`。**下一条可见过程消息（commentary，绝非 final_answer）**完整发送返回的 `startup_message`，其中的 `board_url` 用可点击链接呈现，不等到测试结束再发。**同一轮立即继续工具调用**：`agent_task_event(task_id,event_id,startup_delivered=true,summary="已发送原 board_url；当前业务动作",phase="<本次真实阶段>",next_action="下一项具体工作")` 声明已发送，然后核验/恢复当前任务的工作流绑定并执行下一项已授权准备或执行动作。登记/启动说明绝不代表用户任务已完成。该声明不证明用户已读。未声明、缺少业务 task_id、绑定独立调用或已结束任务，测试入口拒绝执行；不能反复重试或换工具绕过。

### 非交互 exec 与兼容模型传输

`codex exec` 不能用只有启动说明的终结回复结束；发看板后不要等待用户再说“继续”。传输层无法可靠保留 commentary 时，让启动文字**与下一次工具调用出现在同一个模型响应里**，不要单独输出没有 tool call 的纯文字终结响应。推理声称“commentary”不证明实际输出通道。Desktop 保留合理的中途进度说明，不禁止过程消息，也不把所有回执拖到 final。

只推进已授权工作。真实缺凭证/决策、依赖不可用、未知写或恢复预算耗尽仍需带原身份的有事实非最终阻塞/检查点；不能强制派单、编造绑定或自动重启退出的 exec。hooks 安装但未信任/激活不是保证，工作流绑定前的启动区间没有已核验的 workflow Stop 保护。

可选 CLI 保护见[exec 启动协议](exec-startup-protocol-zh.md)：随技能提供的 runner 注入规则并核对 exec 结构化事件。只有启动说明的提前退出返回非零检查点，不假称成功；不会自动恢复/重放，也不裁决业务 PASS。它补充而不替代工作流/Scout 执行与最终报告门禁。

全程复用同一个 `agent_task_id`；压缩或续接先 `agent_task_get` 恢复阶段、问题、答案、范围及链接，不新建替代任务。每批本地分析/编写显式上报 `phase`、业务 `summary`、`next_action`；必要时补充 `scope` 与 `environment`。阶段为 analysis / case_design / authoring / preparation / verification / report。真实问题立即 question；读取用户答案后 acknowledge 并继续核验。

空用例来源先 bootstrap → draft → 补写发布人工用例 → 回读 → init 锁定；debug_execute 和正式执行必须关联已锁定工作流。只读独立调用归入技术诊断，不代表整项任务进度。

本技能只负责**选路和启动门禁**；具体编写、自检与执行分别转到对应技能。

继续调试、租号冲突、认证前置或 OTP 排障时，先读 [会话、认证与验证码闭环](../../write-test-cases/references/session-authentication-zh.md)。同一 chat 不等于同一执行 session；业务工作流续接不能替代旧 session 的显式停止/释放核验，也不能默认继承浏览器登录态。


新明确 QA 且 hooks 当前/已信任时，预检前显式 `install_codex_guard.py --activate-startup-session <真实session-id> --profile testing|execute-only`；仅保护启动空窗，不声明工作流、派单或恢复旧任务。真实预检阻塞用 `--checkpoint-startup-session` 带 reason/next-action/evidence 记录精确非最终检查点；可选更新和无关旧候选 not_found 不是阻塞。核验当前工作流后再 --activate-session 显式提升；阶段、绑定、实际接受的推进均到位后移交原长任务续接保护。

### 完整启动与长任务收尾

送达后必须上报真实 phase/next_action、绑定归属明确的当前工作流，并完成一次已接受的准备/编写/调试/正式推进。get/list/link/心跳不是实际推进。hooks 可用时显式启动保护与核验后显式提升填补绑定前 Stop 空窗。首个动作仍不完成长任务：持续跟随当前授权范围的权威 next_action、等待/审阅原执行回执并交付对应报告。只有权威收尾或事实非最终阻塞/预算检查点才允许 final_answer/task_complete；不强迫 authoring-only 范围之外的执行。
