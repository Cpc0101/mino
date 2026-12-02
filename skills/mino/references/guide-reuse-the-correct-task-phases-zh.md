中文翻译；[英文主版本](guide-reuse-the-correct-task-phases.md)。按需阅读，保留原文/UI/API 字面量。

## 任务类型与阶段复用

先按用户处境选择路径，不按上一次工具或习惯：

| 处境 | 路径 | 禁止 |
|---|---|---|
| 用例已锁定且脚本已实现，用户要求执行/复用/不要重新理解需求 | 直接 `case_run`，复用原 `workflow_id` | `case_source_read`、bootstrap/draft/init、`phase=analysis\|case_design\|authoring` |
| 人工用例已完成，脚本未实现且已授权编写 | 复用锁定来源/expected_units，write-test-cases → verification | 因“用例写完”判 execute-only，重读/init 已锁源 |
| 缺脚本/仓库/版本绑定，实现情况未知 | 有界恢复原 work_package 与授权仓库/已发布映射 | 把缺绑定当缺脚本证据，重建范围 |
| 需求或验收标准发生变化 | `agent_workflow_execution(action=impact)` 登记 affected_units/unknown_units，只修订受影响用例并重跑 | 重建工作流、全量重新理解 |
| 真实回执显示脚本失败 | 按 `coverage.next_actions` 的 `authoring/repair_script` 修该脚本，再重跑该用例 | 重新设计需求或全量用例 |
| 需求在但还没有用例 | `analysis → case_design → authoring → verification` | 跳过设计直接跑 |
| 只有人工用例原文，尚未锁定 | `case_source_read → agent_workflow_init → authoring → verification` | 未锁定原文就写脚本 |
| 无逐条用例，需要遍历/探索 | `exploration` | 把遍历结果冒充锁定用例的正式通过 |

阶段组合由实际执行决定，不是固定六步。直接复用已有脚本的执行任务只有 `preparation → verification → report`，并传 `intent="execute_only"`；用 `agent_task_start(activity_plan=[...])` 上报真实顺序，Nexus 会按依赖校验；未声明时看板从关联工作流的 `next_actions` 推导组合。服务端会拒绝在已锁定且脚本齐备的工作流上重新进入分析/编写阶段。

## 先区分资产，再选 execute-only

“用例已写完”可能仅指人工表格，不等于可执行 Scout 脚本。仅在用户要求执行/复用已实现脚本、来源已锁定且脚本绑定可恢复时选 execute-only；任务 intent、hook profile、人工完成标记和空 script_targets.case_ids 都不是实现证据。用户要求按明确给出的人工用例完成测试，已包含实现缺失脚本这一必要准备；除非明确禁止编写或只跑指定固定脚本/版本，不再要求用户说“脚本你写”，也不问是否继续。只有缺少会改变源、范围或预期结果的事实才短问；实现/绑定事实由有界查证解决，不把准备责任推回用户。

缺绑定时分开记录：实现未知、脚本已存在但未关联、明确尚未实现。仅有界检查原 task/workflow 摘要、work_package/coverage、授权仓库或已发布映射的已知版本及锁定用例 ID；有证据的关联用支持的绑定 API 恢复。缺 ID 或一个空 checkout 不能证明脚本不存在。保留来源快照、expected_units、顺序、目标和输入，记录已查证据、具体缺失字段/能力；依赖项非最终，独立且已授权工作继续。只有真实不可用前置才停止该路径。用户严格禁止编写且证实缺脚本时报告缺口，不静默扩意图；已经授权编写则转 write-test-cases，不再澄清或困在 execute-only 退出路径。

execution 标 blocked 但附 recovery.required_action=inspect_existing_repo/verify_source_identity/classify_source_mismatch，是可执行准备，不是外部实阻。本轮活跃且绑定同 workflow 时，首次 Stop 继续真实仓库检查/源身份比较，不立即退出，也不只重读同一预览。保留未知写 ID，写前先核对；不变预览不重置停滞计数。无进展/调用/文本/时间预算耗尽交付包含已查证据与解除条件的非最终检查点。真实 unresolved writes、账号决定、auth 依赖、暂停/终态、解除/过期标记或其他 workflow 仍可停止；只读响应不激活测试。

## 匹配当前来源，不按标题选锁

同项目/相似标题的旧 workflow 不是当前范围。核对用户当前源身份（适用的飞书 wiki/文档/spreadsheet token、sheet/range、所选用例集）与候选锁定来源/快照出处。旧 CSV 不因用例标题相同就等于当前 Feishu source，必须有已验证导入/出处映射；身份未知只核对该事实，不重标旧源、不猜行/ID。任何地方存在用例都不能普遍禁止读 source。

原 task 证实误关联时，按精确旧引用用 `agent_task_link(task_id,kind,reference,relation="reference")` 降为参考（确为依赖才 dependency），或用审计 agent_task_unlink 仅移关联。角色 scope/reference/dependency，只有 scope 计入本轮覆盖。核验角色/移除后显式把已验证匹配源的 workflow 关联为 scope。旧 workflow、锁源、回执、activecalls、未知写保留，降级/unlink 不取消/删除它们。reconfigure 通过 CAS + event_id 幂等改 intent/plan，不改 source/scope/links/activecalls；纠正关联是独立支持操作。link/unlink ACK 未知按原精确引用/事件核对，不盲重放。

只有确认 same-task 复用/续跑、来源锁匹配、脚本已实现且固定版本齐备才 execute-only。明确新 QA 且无匹配锁时用 testing/full，机器读取本请求真实源，完整原始 case-ID 集锁为 agent_workflow_init.expected_units，再做授权活动。飞书读取经 Mino MCP cli_query(plugin="feishu")：wiki +node-get → sheets +sheet-list → sheets +cells-get，不用旧 CSV 或可见行片段替代。这是新源绑定，不重写旧 workflow；本地显式绑定新/匹配 workflow 和 profile，切换归档旧恢复 ledger，仅显式匹配恢复才读回。不能沿用不相关来源的 execute-only 标记。

## 同任务模式纠正必须审计

用户纠正“人工用例完成，需要写脚本并执行”改变活动模式，不改变已锁源；无需来源哈希或 expected_units 变化。保留原业务 task、看板和正确 workflow，不用 agent_task_start、workflow init/bootstrap/draft、新任务或 agent_task_event 绕过旧模式门禁。

1. 经 Mino MCP 恢复原 task 当前 revision 与关联引用；查实际部署的 agent_task_reconfigure schema，仅明确误关联时查 agent_task_unlink。intent/kind 枚举和返回字段按真实 schema，不猜。
2. 调用 `agent_task_reconfigure(task_id,event_id,expected_revision,intent,activity_plan,summary)`：原 task_id、稳定纠正 event_id、当前 expected_revision、intent="full"（核对实际 schema）、真实活动（通常 authoring/preparation/verification/report，不补无用 analysis/case_design）。summary 记录人工纠正、区分人工用例与脚本的证据、源/范围不变及保留的在途/未知写。
3. 从响应或有界 agent_task_get 核验已提交审计事件、返回/当前 revision、intent 与 plan。版本冲突先读当前状态核对原纠正；ACK 丢失/超时先查原 event，再按实际幂等契约恢复，不换 event_id 重放未知写。接口缺失/拒绝则报告具体能力/冲突与非最终缺口，不冒称对话或本地 profile 已改服务器。
4. 仅明确误关联才 `agent_task_unlink(task_id,kind,reference,event_id)`，用精确引用与稳定审计 ID，核验移除并保留正确 source/workflow。unlink 不取消/删除任务、不停止 worker、不丢未知请求；缺脚本/绑定不能解绑正确 workflow。未知 unlink ACK 同样先按原事件恢复。
5. 纠正前用已安装 hooks 显式 `--activate-session <session_id> --task-id <原业务 task_id> --workflow-id <正确 workflow_id>` 绑定真实 session，保留原 profile。PostToolUse 仅成功的同 task reconfigure 响应确认 full + authoring 且 revision 高于 expected_revision 时，将活跃 execute-only 标记同步为 testing，清除陈旧执行专用检查点，不丢恢复数据、不重置预算。只读、失败/冲突/未知、其他 task、已解除或过期的响应不能转换或激活测试。无适用 hooks 时按行为路由；核验后的显式 --profile testing 仅改本地路由，不等于服务器 reconfigure。普通同模式续跑仍恢复原 profile。只刷新原 coverage/work_package 有界部分，按 coverage.next_units/next_actions 继续。保留锁源、完整 ID/顺序/输入、已发布版本、正式 task/session/attempt/client_request_id、回写 request ID、回执、隔离及恢复义务；新脚本版本仅用于授权新写/修复的单元，不改在途 attempt 固定版本，不重放未知派单/回写。

## 常用后续技能

需要多轮需求分析、脚本编写、数据准备或执行调试时，使用 [Agent 进度与预算](workflow-ledger-zh.md) 中的 Nexus MCP 记录。先记录本轮目标和预算，按返回的 allowed/next 收敛调查；相同缺口无新证据不重复申请或重跑。Agent 决定调查和补数方式，Nexus 只保存进度；进度不替代测试结论。

正式 `case_run` 带 `script_targets` 必须传当前 `workflow_id`；Nexus 会拒绝没有成功 `case_source_read` 收据、范围未锁定或项目不匹配的请求。执行中每 60 秒输出一条由 `task_get.observability.active_cases` 字段拼成的可见心跳，每个终态立即输出带 `receipt_id` 的逐条回执。账号只能用 `case.nexus.account()`，脚本里的邮箱/手机号/密码字面量会在 Nexus 静态检查和 Scout 运行时被拦截。

| 目标 | 技能 |
|---|---|
| 系统分工、工具边界 | `overview` |
| 首次接入、安装 Scout | `onboarding` |
| 配置脚本仓和应用 | `repo-config` |
| 把提示词收成环境、测试端和本次范围 | `brief-test` |
| 多文档设计用例、历史增量维护 | `design-test-cases` |
| 整理人工用例 | `analyze-test-case` |
| 写脚本 | `write-test-cases` |
| 静态自检 | `check-test-cases` |
| 执行与证据汇报 | `run-test-cases` |
| 复用经验、纠正与知识收尾 | `retain-test-knowledge` |
| 更新技能 | `update-skills` |
