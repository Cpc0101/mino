中文翻译；[英文主版本](guide-long-running-matrices.md)。按需阅读，保留原文/UI/API 字面量。

## 长耗时矩阵执行

- 输入素材类型、有效期和哈希在矩阵中固定，先 `case.flow.validate_inputs(schema)`；结构校验不证明素材确实满足业务要求，还须真实探针。
- 共同前置用 `case.flow.require(name, probe, shared=True)`；同任务/目标/账号/源码范围只缓存失败，成功仍回读。阻塞结果不贡献正式通过。
- 一个代表性调试路径稳定后，关闭debug并取得停止/版本检查点，固定完整commit，用现有case_matrix正式执行；Web先2–4路，不另造商品执行器。
- `run_wall_budget_sec` 是全任务SLA；`case_wall_budget_sec` 是单例上限；`phase_budgets` 在 `case.flow.phase` 内启用。0总预算按实际保留lane估算，未知时按1路，短预算导致blocked，不缩小覆盖。
- 阶段检查点绑定本轮task/attempt/输入/脚本/账号。完成必须传本次观察 `phase.complete(outputs={...}, evidence=signal)`，阶段完成不代替正式断言。续跑明确 `source_context={parent_task_id,purpose:"resume"}`；`phase.reconcile(probe,expected=...)` 先回读历史对象，仅核验后复用ID，绝不自动回放写。
- 写未知仍停止并保留隔离；只读对账、旧执行停止和资源释放是三个不同事实。不能换request或节点绕过。
- 报告只读 `task_snapshot(status=...,phase=...)`，分页用next_offset；执行等 task_wait；调试命令用 debug_case_wait(client_request_id=原请求, terminal_only=true)，超时沿用原请求及 next_version。旧 Scout 不支持时说明原因，仅在明确可用时低频查同一请求；不混用日志、临时文件与 shell sleep。查询不会启动或取消执行。
- `session_network` 按URL/method/status_code/phase分页读取原Scout证据，next_seq是更新游标，按request_id合并；curl仅复制导出，脱敏凭据需重新提供，body_omitted/capture_gap不代表完整采集。
