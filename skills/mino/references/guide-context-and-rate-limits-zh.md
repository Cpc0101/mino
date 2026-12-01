中文翻译；[英文主版本](guide-context-and-rate-limits.md)。按需阅读，保留原文/UI/API 字面量。

## 上下文与限流

同一会话只读一次默认 brief 的 `agent_guide`；仅需要对应规则时再取 full。续接只读取原 task/workflow 的摘要和游标增量，不重新扫描技能、来源或全量日志。`response_too_large` 按返回引用分页，不重放写操作。429 按服务端等待提示退避；连续限流时保留原任务并报告具体阻塞，不无限重试或换环境。不能把减少输出宣称为已解决客户端限流。
