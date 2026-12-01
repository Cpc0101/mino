---
name: retain-test-knowledge
description: 将测试中的业务决策、人工纠正、缺陷模式、代码映射和数据准备方法沉淀为带来源、适用范围与审核历史的团队知识。用户要求总结复用经验或测试收尾发现可复用知识时使用；不把全量日志、猜测或一次通过自动变成业务规则。
---

## 本轮任务边界（优先于旧任务续接）

每条用户消息先按当前目标重新分类。产品代码开发、审查、单元测试、构建部署、技能仓维护及普通咨询不启动 Mino 业务测试。混合任务只对明确测试活动施加测试门禁。旧 workflow 未完成不构成继续派单或查询的授权。

新消息解除上一轮工具保护与客户端自动续接，保留服务端任务、范围、回执、原绑定及 profile。同一测试任务明确续接才用真实 session_id 显式重新激活，恢复原 execute-only/顺序/输入/固定版本；新测试任务用 --workflow-id 与明确 --profile 绑定自身任务。非测试或歧义请求不自动恢复。切换/解除客户端绑定不等于取消服务端、停止设备或释放资源；明确暂停/取消按实际支持的操作处理并核验。只读 MCP 响应不能激活测试，已停用/过期标记或旧 required=true 不触发 Stop 拦截。


中文翻译；[英文主版本](SKILL.md) 是 Agent 默认入口。用户回复使用用户语言，原文/UI/标识/API 字面量保留。

# 留存可复用测试知识

留存人工纠正及核对下一任务是否真正使用记忆时读[人工纠正后的执行复核](../mino/references/feedback-driven-review-zh.md)。

知识数据在 Nexus，技能只是如何获取、验证和使用这些数据的方法。不把整个团队知识复制进 SKILL.md，也不把聊天历史当成权威规则。独立整理记忆不创建业务测试任务；在正在进行的测试中沿用原 task/workflow。

## 选出值得留存的内容

优先留存能减少下次理解或返工的知识：

- business_rule：明确产品文档/决策确立的预期和边界。
- implementation：固定仓库 commit 的文件、symbol/API 与规则/用例对应关系。
- defect_pattern：有证据的历史故障、触发条件、检测方法与适用范围。
- strategy：经过评审的覆盖组合、跨端区别、风险优先级和取证方法。
- fixture：可复用数据准备方法、对象生命周期与核验方式；实际账号对象仍走账号数据记忆 API。
- correction：人工纠正过的假设、错误用例及依据，明确不应再套用的条件。
- observation：本次具体版本的执行事实，不把它升级为普遍预期。

重复内容修订原 knowledge_id，不建多个“最新版”。无新证据的重复失败、原始截图/日志、凭据/OTP/token、无用聊天和未经确认的泛化不入库。Nexus 只保存 Scout 的证据索引；完整截图、事件、断言仍在原执行 Scout。

## 来源、边界与候选

先读 `quality_memory_list` 查重，并用 `quality_memory_history` 对照历史。检查实际 `quality_memory_propose/revise/decide` schema 后提交，不猜参数。

每个候选包含 kind、title/content、理由、feature_id/requirement_id、app_ids、platforms、environments、builds、必要的 valid_from/valid_until 与 source_refs。未设置的范围表示通用，不要把一次单端经验误设为全项目规律。

支持来源：

- document：具体 revision_id、anchor 与可校验 quote；表格可用 cell:A2，正文可用 paragraph:2（按保存正文行），或外部准确锚点。先读取该修订再引用。
- decision：可追溯 reference、实际 author、带时区的 decided_at；不要把当前 Agent 推理伪造成人工决策。
- case：具体不可变用例 revision_id。
- code：repository、完整 40/64 位 commit、仓库内 path，可选 symbol。implementation 另在 binding 中给出 rule_ids/case_ids 与 API；映射是经审核的声明，不证明代码实际路径已执行。
- execution：同一 task/session/seq 的记录引用。服务端 verification=index_reference_only 只说明索引有效；节点离线或未读完整证据时如实记录，不声称重新核验通过。

一次提交保存稳定 request_id；响应未知先重发同一个 payload/request_id 或查历史。修订使用 expected_revision，冲突时回读比较，不覆盖其他人的修订。

## 审核与复用

`propose/revise` 只产生 pending。默认不替团队自动批准；在用户明确要求审核且证据足够时才 `quality_memory_decide`，记录决定理由。业务规则必须有完整文档或明确业务决策，不能只来自历史通过、当前代码或执行观察。

approve、reject、retire 都追加修订；原知识、旧决定与旧基线不改写。新修订 pending 或被拒绝时，上一 approved 版本仍生效；明确 retire 或批准替代才改变有效版本，列表的 effective_revision/effective_status 与候选状态分开看。规则变化用新修订并解释生效范围；无需再适用的用例/策略停用而非删除。批准候选后重新构建上下文，新包才引用新版本；旧包保持原哈希。

设计下一需求时以 `quality_context_build` 的适用范围和固定基线选择知识。若需要评估“记忆是否真的改善用例”，用 `quality_evaluation_save` 保存人工标注的有/无记忆对照，固定相同模型/配置和知识截止时间。它计算可直接使用率、关键规则覆盖、变更召回等评审指标，不运行模型，也不产生测试通过结论。

收尾交付候选 ID、类型、适用范围、来源及待审状态；只留存有用的新增/纠正，不为凑数量复制所有执行内容。

## 生效对账

提交后必须拿到 Nexus memory_id/revision，审批后确认 effective_status/effective_revision，再构建并分页读取 quality_context_build/get。记录实际选入的知识修订与 CASE_KNOWLEDGE 使用点。pending_submission、本地 Markdown、聊天摘要、未审候选或服务端升级都不是「记忆已生效」。当前工具缺入口时明确报 pending，不通过数据库或其他控制面绕过审核；修复入口后仍按原 request_id 提交和核对。
