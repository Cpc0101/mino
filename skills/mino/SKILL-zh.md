---
name: mino
description: 仅为明确 Mino 业务 QA 请求路由用例分析、脚本编写、执行与 Scout 证据。产品开发、代码审查、单元测试、部署运维和普通对话不启动业务测试；Mino 控制面走 MCP，本机 Scout 管理走 CLI。
---

# Mino：按需入口

[英文主版本](SKILL.md) 是 Agent 默认入口，本文件仅为中文参考。回复使用用户语言，原文/UI/标识/API 字面量保留。

## 只按当前请求分类

明确设计/分析用例、编写/执行 Scout 用例或为目标 UI 业务断言取证才启动测试。产品代码开发、单元测试、仓库检查、构建部署、运维和普通咨询不创建测试看板。只读控制面诊断走 MCP，但不启动工作流。

每条用户消息先解除上一轮测试工具保护及自动续接，保留服务器运行与恢复信息，再重新分类。旧任务未完成不能抢占当前开发任务。同一测试任务明确续接才用真实 session_id 显式激活原 profile/workflow；新测试任务用明确 --workflow-id/--profile 绑定自身任务。歧义先短问，不自动续跑。混合任务只对测试活动施加门禁，进入开发活动前显式停用测试保护。切换不是服务器取消、设备停止或资源释放；明确暂停/取消用实际支持的操作并核验。

人工用例完成不等于脚本实现；按明确人工用例完成测试已包含必要补写，除非明确禁止编写或仅跑指定固定脚本/版本，不再问编写授权。缺绑定不证明缺脚本，只恢复原有界 work_package 与授权脚本映射。明确要求复用/执行已实现脚本才用 execute-only；已授权补写则复用锁源/范围走 write-test-cases。人工明确纠正模式必须经审计 agent_task_reconfigure，不新建 task/workflow，也不只改本地 profile；agent_task_unlink 仅清理证实的误关联。按[资产分类与同任务纠正](references/guide-reuse-the-correct-task-phases-zh.md)核验控制面后激活纠正 profile；普通同模式续跑保留原 profile 与全部未知写恢复 ID。

## 执行前绑定当前轮次

新明确 QA 且 hooks 当前/已信任时，预检前显式 `install_codex_guard.py --activate-startup-session <真实session-id> --profile testing|execute-only`；仅保护启动空窗，不声明工作流、派单或恢复旧任务。真实预检阻塞用 `--checkpoint-startup-session` 带 reason/next-action/evidence 记录精确非最终检查点；可选更新和无关旧候选 not_found 不是阻塞。核验当前工作流后再 --activate-session 显式提升；阶段、绑定、实际接受的推进均到位后移交原长任务续接保护。

hooks 已安装不等于当前测试轮次已激活。UserPromptSubmit 为全新未激活轮次也提供真实客户端 session_id，但不启动 QA。明确当前请求为测试并核验 workflow 后，执行 `install_codex_guard.py --activate-session <真实session-id> --workflow-id <核验workflow-id> --profile testing|execute-only`，已知原业务 task 时同时传 --task-id；确认返回的会话与 profile，不编造 ID、不把只读 MCP 响应当作激活。同任务续跑恢复原绑定/profile 后取有界 execution/work_package 检查点，不重复预检或初始化。无法取得真实 ID 或核验 hooks 运行时，如实说明拦截未验证，仍遵守执行契约。

明确 QA 时采用激活返回的 `startup_policy`。如果没有活跃 guard，且启动器也未提供偏好，仅在 QA 入口调用一次 `python3 <mino-skill>/scripts/agent_preferences.py get`。默认 `startup_think=off`：完成必要检查后先做首个已授权动作，再根据证据分析；`on`：首个动作前简要规划第一条用例，随后同轮执行。压缩不改变本轮快照。该设置不改变模型推理参数、任务范围或门禁。

“我会继续/检查/执行”只能作为过程说明，不能作为未完成任务的最终回复。有可执行待办就执行下一步；真实阻塞或预算退出必须给有证据的**非最终检查点**：实际执行及回写结果、剩余工作、具体停止原因、原恢复 ID 与解阻条件。无证据就是未验证。Stop hook 要求身份/事实绑定的可见 `mino_checkpoint` 回执；发出提示不等于确认。按返回的精确回执结构填写事实摘要。两次纠正仍未确认则明确保留 `unconfirmed` 交接失败，不标交付/PASS、不继续业务动作，也不无限循环。

## 按需读取

1. 新会话首次明确 QA 读[启动预检](references/guide-first-mino-workflow-in-a-new-session-zh.md)，只读检查一次。安装/更新技能、Scout、路由及 hooks 先说明影响并获明确确认；unknown 不是最新。
2. agent_guide 默认 brief 每会话一次；仅需要时取对应 section，extensions 按 topic。先查实际 schema，旧服务不支持时如实报告，不加载全量技能/guide。
3. 支持渐进 MCP 时，tool_search(query/group,limit=5) 查索引，按选中 name 查一个 schema 并缓存 schema_hash，tool_invoke 调原工具；仍是 Mino MCP，原权限/绑定/幂等门禁不变。不扫描整个目录；旧直接暴露工具仍按实际可用性使用。
4. 多步 QA 读[看板门禁](references/guide-test-board-startup-gate-zh.md)，按实际活动 start，以 commentary 发送 startup_message/board_url（绝不作为只有启动说明的终结回复），同轮立即 event 声明发送并继续绑定/准备/执行，复用原业务 task_id。非交互 exec 的 commentary 不可靠时，让过程文字和下一 tool call 同响应发送，不等待下一用户轮次。可选结构化事件保护见[exec 启动协议](references/exec-startup-protocol-zh.md)。
5. 只加载对应技能：执行已有脚本 run-test-cases；编写/修复 write-test-cases；原文分析 analyze-test-case；新简报 brief-test；设计 design-test-cases；静态检查 check-test-cases。配置、安装、记忆与更新使用各自技能，不因此加载全部测试流程。

## 边界和结论

控制面事实来自当前账号 MCP，本机 Scout 状态/检查走 mino-scout CLI。目标 UI 用 debug_case/debug_case_execute 或 case_run → Scout，不静默改用 Computer Use/Playwright/adb 等。例外必须用户明确指定或核实不可用后先说明。

Nexus 为云端无端口 https://nexus.minocc.top/mcp；不从本地 Nexus、Codex 鉴权/历史、钥匙串、浏览器、环境凭据、私网/开发端口找数据。鉴权失败如实报告，用 onboarding 修 OAuth。飞书来源机器读取，不用可见片段。账号、OTP、原文全集和证据不得编造。

execute-only 复用锁定 workflow/来源/完整 ID/版本，不重读或 init/设计。新全集任务先机器锁定原文；文件数不是覆盖。只有原 Scout 封存的完整实际断言证明正式 PASS，接单、动作、静态检查、局部通过和心跳都不是。

## 上下文和续接

从摘要及返回版本等待，变化后只读取必要页及证据。无变化不重复读 workflow/source/guide。看板保存明细，对话报告重要变化/批次/问题/入口，要求的正式逐条回执仍立即按 receipt_id 去重发送。截断清单不能派单，未知写不能重放。

hooks 透传 tool_invoke 后应用原保护；续接有独立调用次数/文本量/耗时预算，文本字符不等于付费 token。耗尽保留进度并交付非最终检查点，不标通过/完成。显式人工恢复才重置预算。只读响应不能激活测试；已停用、过期、待分类的 session 或旧 required=true 不触发 Stop。外部 Agent 不会被服务自动唤醒。

Prompt hook 只透传真实 session_id 并记录匿名轮次耗时（mino-turn-timing，不含 prompt 正文），不创建 marker/workflow 账本。PreCompact 保存原 workflow、检查点、缓存引用、预算和未知写回执，PostCompact 标记快照完成，SessionStart(source=compact) 注入有界恢复提示；三者都不是新任务、UserPromptSubmit 或预算重置，也不能把本地检查点或终态变成业务 PASS。

仅按需读[会话 guard](references/guide-persistent-routing-and-optional-turn-scoped-guard-zh.md)、[发布](references/delivery-and-git-zh.md)、[资产](references/test-assets-zh.md)、[调查预算](references/workflow-ledger-zh.md)，不预加载全部引用。

同一会话预检使用 `check_updates.py --json --session-id <真实客户端session_id>`，成功结果独立于每轮激活和上下文压缩保留。无 session_id 是独立的不缓存诊断，不是 QA 启动。`--refresh` 仅用于明确维护；本地 skill 版本或 Scout 可执行文件变化会自动失效预检缓存。缓存 checked_at 保留原观察时间，不表示重新联网核验。两个 QA profile 都复用成功的 guide/schema 回执；失败和不完整检查允许重试。

## Agent 快速入口与恢复

先读激活返回的 agent_context，不扫描历史目录。压缩后调用 scripts/agent_context.py --session-id <真实ID> get，仅恢复明确活跃的本地绑定。已有 schema 用 cache --identity <精确identity> 获取，不重复 tool_search。压缩不是 UserPromptSubmit、新任务或预算重置，不能替换原执行请求。

关键动作后将有界 JSON 保存到工作区，再调用 scripts/agent_context.py --session-id <真实ID> checkpoint --file <文件>。字段：workflow_id、case_id、stage（authoring/debug/waiting/review/blocked）、next_action、evidence_refs、facts_hash（规范化语义事实摘要，不含时间/截图/请求ID），可选 counts、ui_path。本地记录是 Agent 报告，不是正式 PASS。相同事实连续两次不推进就停止该探针，明确缺口；仅在原顺序和依赖允许时继续独立工作。

两分钟未开始派发、五分钟无有效证据推进时给事实提示。hook 在下一工具边界提示，不是后台计时器。显示实际已写/已调试/已正式判定数量、原等待请求和具体阻塞；未知数量不能写成零，接单不是证据。等待沿用原请求，不能为达耗时目标取消/重复派发。

快启动仍保留必要检查和完整锁源，仅先处理首个待执行用例的前置条件，不先准备全部用例。同任务续跑不重复原文/Figma/预检/工具发现。可选版本维护不成为执行依赖；readiness-only 将维护和 MCP 标为未检查，不声称最新。路由要求的首次全量预检仍保留。

自动恢复在 agent_context.checkpoint.agent_dispatches 保留最多 32 条原始请求回执（请求 ID、代码/工作区哈希、已提供的固定版本）。传输结果不明仍记为 unknown，不得换请求 ID 重发；按真实工具 schema 读取原始回执恢复。只有匹配 task_id 且明确提供 execution_pending 的任务视图才能更新等待/终态。终态不等于证据或 PASS。正式 case_run 结果 unknown 且没有原 task_id 时暴露 original_task_receipt_missing；已核实的 MCP 表面没有仅按该 client_request_id 查询原准入的受支持接口，应报告缺口并取得原准入回执，不得手调 Nexus HTTP 或编造查询。agent_dispatch_capacity_exhausted 表示停止新写入、核对原请求；未解决请求不会被淘汰。

未确认写入的状态、限制范围和原请求恢复见[执行恢复](references/guide-agent-write-recovery-zh.md)。
