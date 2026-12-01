中文翻译；[英文主版本](guide-long-flows.md)。按需阅读，保留原文/UI/API 字面量。

## 长流程边界

共同流程稳定后转固定commit矩阵正式执行，不对全部商品持续逐条debug。阶段使用 `case.flow.phase(name, timeout_sec=...)`；输入结构用 `case.flow.validate_inputs(schema)`，业务有效性用真实观察。`phase.complete(outputs={"order_id":...}, evidence=signal)`只保存阶段证据，不给整例补PASS。`phase.reconcile(probe, expected=...)`只在新鲜回读断言后复用历史对象，不自动跳过或重发未知写。共同环境失败用 `case.flow.require(...,shared=True)`。等待固定调试命令用 debug_case_wait(client_request_id=原请求, terminal_only=true)，超时续用 next_version 和原请求，不混查事件或重复提交；源码改动会改变恢复键，不拼接不同版本结果。
