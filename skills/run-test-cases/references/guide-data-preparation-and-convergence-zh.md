中文翻译；[英文主版本](guide-data-preparation-and-convergence.md)。按需阅读，保留原文/UI/API 字面量。

## 数据缺口与阶段收敛

多轮调试使用 [Agent 进度与预算](../../mino/references/workflow-ledger-zh.md) 的 Nexus MCP 记录：每轮先 agent_workflow_start、结束后 agent_workflow_finish，allowed=false 时按具体原因收敛；普通 task_get 轮询不算新调查。agent_workflow_get 分列分析、脚本、准备和验证，不能拿 Agent 阶段状态替代 Scout 的测试断言。

缺数据后由 Agent 使用账号数据记忆和当前 Scout 观察选择复用、构造或替代；缺标签/记忆不证明缺数据，不反复申请账号等待匹配。脚本只返回具体缺口并执行明确操作，不在 flows 内自动补数。未知创建结果先查询同一任务；没有新观察不重跑相同阻塞。继续推进独立用例，并分别报告分析、脚本、数据准备及正式验证的完成度。

正式统计只汇总 verification/regression；authoring 探针的执行失败和主动结束保留为诊断。引用明确 task_id/session_id/attempt_id/revision、原文预期结果及记录起止时间；重跑结果不覆盖历史 attempt，不按自由文本或“最新”称呼拼接不同任务。


数据准备闭环（只由 Agent 决策）：

1. 调用 `resource_account_select`，传 `project_id/env/app_id/data_requirements`；无记忆匹配仍返回候选。按登录身份与环境选账号，资产记录只作线索，不做库存盘点。
2. `case_run.case_inputs` 按用例 ID 或脚本路径传 `account_id`、模型等业务对象。脚本 `case.data.require` 缺输入返回 `data_missing`；从 `task_get.cases[].data_missing` 读取具体缺口。
3. 依据本次观察和授权选择明确准备脚本。通过 `case_run` 新建任务，`source_context={parent_task_id:原任务, purpose:"prepare", data_need:描述}`，`case_inputs` 固定相同账号。Nexus 不决定造数动作。
4. 读取准备任务 `cases[].data_outputs`，核对对象引用和账号、实际操作及断言。未通过也可能保留已产生对象，不能仅看输出就声称准备通过；写入结果未知先查同一 attempt。
5. 调用 `resource_account_data_save` 保存已确认对象，`source_task_id` 指向准备任务。使用新 `client_request_id` 再跑原用例，`purpose:"resume"` 指向原任务，传相同 `account_id` 和对象。续跑从脚本起点执行，不恢复旧 UI 句柄，也不覆盖原任务结论。
6. 每轮明确准备目标与预算；同一缺口且无新证据不重复申请或整例重跑。可据新证据调整明确操作，预算耗尽则交付具体缺口及下一步，推进独立用例。准备任务不进入正式通过/失败统计，原用例仍须真实断言和原文覆盖。
