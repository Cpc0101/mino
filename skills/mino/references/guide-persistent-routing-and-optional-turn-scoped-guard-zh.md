中文翻译；[英文主版本](guide-persistent-routing-and-optional-turn-scoped-guard.md)。按需阅读，保留原文/UI/API 字面量。

## 为什么还需要 AGENTS.md

技能触发和 MCP 返回的 instructions 都依赖客户端选择，不能保证压过平台内置的 Computer Use、Browser 或其他 MCP。`AGENTS.md` 是 Codex 的持久行为约束，适合写“测试任务必须经 Mino MCP/Scout”这类每次都要遵守的路由规则。要阻止已知本地 UI 工具调用，可安装本技能的 Codex `PreToolUse` guard；要真正撤销工具暴露并形成不可由用户绕过的边界，仍必须由客户端管理员策略（如 `requirements.toml`）关闭 Computer Use/Browser。不要把三者混为同一等级的强制力。

## 可选会话级 UI guard

PreToolUse guard 在显式测试会话中额外拒绝本地 Nexus 数据库/发布目录、客户端鉴权或会话文件、开发端口探测与手工 MCP 请求；普通开发和正常 MCP 不受影响。这是 hook 路径的拦截，不是管理级 sandbox，也不证明所有客户端工具已被禁用。

安装 guard 不等于开启测试模式。托管 hook 覆盖七个客户端事件：PreToolUse/PostToolUse 负责路由、预算与恢复，UserPromptSubmit 负责轮次身份和解除旧轮，Stop 负责未完成工作续接，PreCompact/PostCompact 保存恢复快照，SessionStart(source=compact) 注入有界重装提示；文件安装成功不代表 hook 已信任或正在运行。仅当已判断为测试任务、客户端提供真实 session_id 时，Agent 使用 `install_codex_guard.py --activate-session <session_id>` 开启该会话保护；用户明确“用例已写完、只执行/续接”且原工作流与脚本已锁定时改用 `--activate-session <session_id> --profile execute-only`：该会话拒绝 `case_source_read`/`case_source_save`/`agent_workflow_init`/`bootstrap`/`draft`/`plan` 以及 `agent_workflow_start(stage=analysis|authoring|case_design)`，只从 `agent_workflow_get` 恢复原绑定后进入准备、执行、报告；缺绑定就报告具体缺口，不重建来源或范围。普通分析/编写及无匹配源锁的新 QA 不加该 profile。人工纠正按[原 task reconfigure](guide-reuse-the-correct-task-phases-zh.md)，显式绑定 --task-id，成功同 task full+authoring 响应才同步 profile；失败/只读不放开 execute-only、不激活 session。用户切换到非测试工作或测试结束时 `--deactivate-session <session_id>`。不要编造 session_id。无 session_id 时依赖上面的行为路由，不声称工具已阻断。会话标记最长有效 24 小时；新会话默认未启用。

登记 Agent 任务时，在 `agent_task_start.activity_plan` 按实际顺序只列本次要做的活动。例如只设计用例传 `["analysis","case_design"]`；复用已有资产直接运行传 `activity_plan=["preparation","verification","report"], intent="execute_only"`（按实际范围取舍）。`execute_only` 任务若声明 analysis/case_design/authoring，服务端直接拒绝建单，避免看板再次出现理解需求步骤。不要为了填满看板加入不执行的步骤。未登记计划的存量任务可在 `agent_task_event` 首次补登；计划顺序不是完成或测试通过的证据。

任务含可并行活动时，建单另传 `activity_dependencies`。例如 `{"verification":["authoring","preparation"]}` 表示编写脚本与环境准备可并行，正式验证等待两者完成。用 `agent_task_event` 同传 `phase` 和 `activity_status` 上报活动状态；活动完成声明不替代 Scout 回执或正式结论。


每条新消息先解除旧轮保护，保留服务器状态与恢复信息。同任务明确续接时 `--activate-session <session_id>` 恢复原 profile/workflow；新任务必须显式传自身 `--workflow-id` 与 `--profile testing|execute-only`。只读响应不能激活测试或覆盖另一 workflow 绑定。停用、过期或待分类会话不因旧 required=true 阻断 Stop。切换不代表取消服务器执行或释放资源。

PreToolUse/PostToolUse 会解包渐进 tool_invoke，沿用原门禁。每个明确激活测试轮次独立限制 200 次 Mino MCP 调用、250,000 个 Mino MCP 输入/输出文本字符、1,800 秒自动工作时间，以及续接次数/停滞预算；它们不是付费 token 估算。耗尽保存原工作流并交付非最终检查点。显式续接、过期后恢复或明确绑定新任务才重置预算与发现计数，正常进度和重复激活活跃会话不重置。

Prompt hook 为启动提供真实客户端会话 ID，不创建 marker/workflow 账本、不自动判断测试意图；它只记录匿名轮次回执耗时（开始、首个工具、首个非准备动作及有界计数），不保存 prompt 正文。明确激活核验绑定后，必须读取原工作流的新鲜有界检查点，不能把旧终态/旧阻塞当作本轮状态；其他 workflow 的回执不能满足检查点。testing 与 execute-only 都记录真实 execution/work_package 检查点；记录检查点不禁止已授权的脚本编写。`report`/`rerun_completed` 仅表示所选查询结束、报告待交付，不是任务完成。只收口授权范围的报告并保留配对复测 ID；成功封存的子集阶段报告须有可见非最终交接才能收口该查询，不关闭整个工作流，失败或其他任务报告不能充当确认。

预算/停滞退出和真实阻塞都要求身份/事实绑定的可见检查点回执。遵循 Stop 响应的 `mino_checkpoint` JSON 结构，精确保留 `checkpoint_id`、`workflow_id`、`state_token`、`facts`、`final=false`；填写实际执行、确认回写、剩余范围、解阻条件四个事实摘要字段，在最终回复中附上 JSON。未知执行/回写必须明确写未验证/未确认。该回执只确认事实交接，不是业务 PASS 证据。封存的 `agent_workflow_report(final=false)` 保留为报告证据，不能替代可见交接。两次纠正仍不确认则保留 `stop_checkpoint.status=unconfirmed`，明确展示 guard 交接失败，不伪装交付成功；显式人工续跑前阻止继续业务动作。任务切换/停用/过期优先，不重置预算、不取消执行器、不重放写操作。

部分 execution_state 投影保留全部原未知写/活动 attempt 身份；只有完整权威投影才能清除未出现的身份。所有 hook 事件与显式激活/停用使用同一 session 的跨进程/线程事务锁，覆盖标记、预算、等待、续接、恢复状态的完整读改写；仅原子替换文件不是事务。全新激活拒绝空 workflow 或缺少显式 profile；只读查询不能种下或激活工作流绑定。安装检查只能验证文件，不能证明 hooks 已信任且正在运行。

上下文压缩前，PreCompact 保存当前 workflow、有界检查点、缓存引用、预算计数、原派单回执和未知写 ID；PostCompact 只标记快照完成，不改业务状态。下一次模型请求由 SessionStart(source=compact) 注入有界恢复提示，要求读取 agent_context.py get 并复用缓存，不重复发现。压缩沿用同一 workflow，不是新任务或预算重置。该快照是本地 Agent 报告型恢复辅助，不是正式执行回执或业务 PASS。


新明确 QA 且 hooks 当前/已信任时，预检前显式 `install_codex_guard.py --activate-startup-session <真实session-id> --profile testing|execute-only`；仅保护启动空窗，不声明工作流、派单或恢复旧任务。真实预检阻塞用 `--checkpoint-startup-session` 带 reason/next-action/evidence 记录精确非最终检查点；可选更新和无关旧候选 not_found 不是阻塞。核验当前工作流后再 --activate-session 显式提升；阶段、绑定、实际接受的推进均到位后移交原长任务续接保护。

## 启动保护与显式提升

启动不能靠只读响应激活。阶段、归属明确的绑定、实际接受的推进到位才移交工作流续接；get/list/link、心跳与 execution(action=query) 不解除 Stop。显式提升保留启动账本。新启动先归档旧工作流恢复信息，不自动沿用；重复启用活动启动不重置预算。

尚无 workflow ID 时也保留上下文/时间/停滞上限与精确非最终检查点，用空 ID，不编造。--checkpoint-startup-session 记录真实预检阻塞，不改云端/业务状态。任务切换、失活和过期解除拦截。文件检查不证明 hooks 信任/运行；本次源码修改未安装它们。
