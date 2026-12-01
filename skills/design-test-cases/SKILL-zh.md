---
name: design-test-cases
description: 根据多个需求、技术和引用文档，结合经审核的应用记忆设计或增量维护人工用例，保留版本、来源与覆盖关联。用户要从需求设计用例、维护二期用例或分析变更回归范围时使用；已有原文转脚本走 analyze-test-case，不替用户扩展已锁定的执行范围。
---

## 本轮任务边界（优先于旧任务续接）

每条用户消息先按当前目标重新分类。产品代码开发、审查、单元测试、构建部署、技能仓维护及普通咨询不启动 Mino 业务测试。混合任务只对明确测试活动施加测试门禁。旧 workflow 未完成不构成继续派单或查询的授权。

新消息解除上一轮工具保护与客户端自动续接，保留服务端任务、范围、回执、原绑定及 profile。同一测试任务明确续接才用真实 session_id 显式重新激活，恢复原 execute-only/顺序/输入/固定版本；新测试任务用 --workflow-id 与明确 --profile 绑定自身任务。非测试或歧义请求不自动恢复。切换/解除客户端绑定不等于取消服务端、停止设备或释放资源；明确暂停/取消按实际支持的操作处理并核验。只读 MCP 响应不能激活测试，已停用/过期标记或旧 required=true 不触发 Stop 拦截。


中文翻译；[英文主版本](SKILL.md) 是 Agent 默认入口。用户回复使用用户语言，原文/UI/标识/API 字面量保留。

# 多文档与历史驱动的用例设计

设计负向交互矩阵或复用人工纠正时读[人工纠正后的执行复核](../mino/references/feedback-driven-review-zh.md)。

先按 [mino](../mino/SKILL-zh.md) 启动明确的 QA 任务。产品代码开发、讨论架构或独立整理知识，不因此创建业务测试看板。本文使用 Nexus 的 `quality_*` MCP 能力，先检查真实工具 schema；旧部署没有能力时报告具体缺口，不假装已经存入记忆库。

## 对齐业务身份与来源

- 一个长期功能使用 `quality_feature_save` 的稳定 ID；每期需求使用 `requirement_save` 的需求 ID 与 `feature_id`。不同应用说明同一件事时绑定同一个需求，不按文档数量复制业务身份。
- `quality_requirement_documents` 取当前绑定。对每个应用登记需求、前后端技术设计、API、配置/模型数据表、明确决策与用例来源，记录 role、app_ids、relation。没有正文的旧链接仍是未读取来源，不是完整资料。
- 飞书需求正文经 Mino MCP `cli_query(plugin="feishu")` 的文档 CLI；数据/用例表经 `wiki +node-get` → `sheets +sheet-list` → `sheets +cells-get`。命令、分页和 range 以当前 help/schema 为准。其他来源同样使用已支持的机器读取工具。
- 用 `quality_document_save` 保存实际正文、二维 table、source_url 与 provenance（外部 revision、sheet_id/range、完整读取依据）。更新传 document_id 和 expected_revision；再用 `quality_requirement_document_bind` 指向具体 revision_id。一次写请求使用稳定 request_id，响应未知时查询/重发同一请求，不另造身份。
- 完整性按实际读取设置；failed、partial、unknown、not_read 不改成 complete。存在冲突时定位原句与适用端，等待明确业务决策；不得把“当前代码这样做”当作解决需求冲突的依据。

## 固定本次上下文

`quality_context_build(mode="design")` 指定需求、应用、平台、环境、渠道和构建；复现历史期次时传 baseline_id 和该基线的准确 target。返回 context_id/content_hash，之后只读取这个包，不混用生成期间变化的“最新版本”。

1. 用 `quality_context_get` 读取 rules、documents、cases、memories、issues，按 offset/limit 直到每个 section 的 total 全部读取。
2. 对 documents 中每个 revision_id，分别用 `quality_document_get(section="content")` 和 `section="table"` 分页到 complete。正文游标使用 next_offset，不能用客户端 UTF-16 字符长度推算服务端游标。
3. 业务规则是全部适用的已审核规则，不受语义 top-K 截断；策略/缺陷/数据准备等经验有 memory_selection_limit。检查 memory_total_applicable，按关注点必要时构建另一包，不把精选记忆说成全库。
4. ready_for_generation=false 时把具体资料缺口分离；不依赖缺口的用例可继续形成草稿，依赖未知预期的用例保持待明确，不能作为验收用例发布。

## 设计与增量维护

先拆状态、规则和跨端差异，再从表格中的真实轴值建立矩阵。每条用例保留稳定 case_id、前置/数据、操作、预期、原文 revision_id+段落/单元格锚点、business_rule_ids、适用端和证据通道。

- 业务规则决定预期；技术文档和固定 commit 的代码映射解释实现入口、接口、状态与风险；历史执行是观察，不能反向修改预期。
- 模型/配置列表作为版本化 dataset，覆盖用户真实可选项及明确禁用项。不要凭训练数据补模型 ID、尺寸、价格或生产规则。
- 有历史基线时先读 `quality_baseline_get`（用例分页读完）。部署支持 `after_context_id` 时，先用 `quality_impact` 对比旧基线与未发布的固定设计上下文，再决定修订范围；发布后可用 `after_id` 对比两个基线。代码变更传 repository、完整 base/head commit、paths。只要 analysis_complete=false（如正文影响未核实或代码未映射），建议集就不是可用于缩减执行范围的完整清单。
- 用例稳定 ID 不因改名称而改变。新增、修改、删除/停用分开列；删除不抹去旧基线。保留未改的核心回归，用版本说明解释为何变更；用户只要新增子集时仍与原文全集分开统计。
- 将已确认的代码入口与规则/用例关联为 implementation 候选，按 [retain-test-knowledge](../retain-test-knowledge/SKILL-zh.md) 留存。未经审核的映射不作为回归完备性证明。

## 发布与后续执行

用户要求写回时，用已支持的外部文档 CLI 写入人工用例并回读同一范围；回读得到的原文 ID 才能用 `agent_workflow_init.expected_units` 锁定。未提供写入目的地或写入能力不可用时交付可导入内容及具体缺口，不用浏览器代填，也不把草稿锁成已发布来源。

提测前设计独立交付：若当前工具 schema 支持 `kind=design`，用 `quality_baseline_publish` 固定分析结论（analysis_summary）、需求修订、适用应用/端/可选渠道、用例与规则关联，不传构建、环境、脚本 SHA。发布后用 `quality_baseline_get` 回读；这是设计交付，test_conclusion=not_requested，不启动正式执行。旧部署不支持时交付设计稿并明确未发布，不伪造执行参数。

脚本实现后，经本机静态检查并固定完整 Git SHA，可另行发布执行基线：expected_requirement_revision、parent_id、targets、script_commit、case_ids/退出清单及 case_rule_links。未解决的冲突、未知完整性和来源移除候选不能强行发布；关联数量不是验证覆盖率。

历史 Sheet 通过 Workbench 多版本 XLSX 导出，或 `quality_baseline_sheet_plan` 得到计划后使用实际可用的外部 Sheet CLI 写入新页并回读；计划返回 external_write_performed=false，不代表外部已经保存。历史页不覆盖。

已有原文转脚本走 [analyze-test-case](../analyze-test-case/SKILL-zh.md) → [write-test-cases](../write-test-cases/SKILL-zh.md)；正式执行走 [run-test-cases](../run-test-cases/SKILL-zh.md)。上下文就绪、基线发布、静态检查都不算测试通过。

独立设计任务发布 `kind=design` 基线后，用 `agent_task_link(kind="design_baseline", reference=基线ID)` 关联交付物，再报告任务完成。看板展示基线 ID，结论仍为 `not_requested`。使用 `case_revision_ids`（用例 ID 到修订 ID 的映射）明确锁定沿用与修订的用例；通过 `expected_design_baseline_id` 确认发布所依据的当前设计基线，首次发布传空字符串。遇到版本冲突应回读并审查差异，不自动改用最新修订。

已有设计基线时，先冻结本轮需求输入，再调用 `quality_design_route(before_id, after_context_id, task_id)`。相同需求修订且资料、规则与已知影响均无差异时返回 `reuse_design`，不要重做设计；否则返回 `revise_design` 并登记差异任务。同一输入重试用原 task_id。未知影响不能当成无需回归，修订后的具体用例变化仍通过发布前后基线对比确认。

## 来源理解与工具契约

新需求/变更或页面入口知识缺失时，先读[产品上下文](../product-context/SKILL-zh.md)，不靠重复点 UI 理解。飞书/Figma 的当前操作读[工具知识](../tool-knowledge/SKILL-zh.md)，以执行节点契约及固定来源版本为准；只执行原任务不重读来源。
