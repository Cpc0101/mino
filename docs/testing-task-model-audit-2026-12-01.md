# 测试任务模型审查：现状、反例与落地门禁

2026-12-01。审查范围：任务模型方案、本地 Mino/Nexus/Scout/Workbench 源码与隔离集成、线上 Mino MCP 只读调用。未派发线上业务运行，未改业务库、产品代码或安装组件。

## 结论

「活动可以组合、资产按版本复用、执行结论不继承」的方向成立。当前实现能正常跑现有的源用例正式执行链；**不能把这条链正常等同于新模型已贯通**。提测前独立设计缺持久交付入口，资产与计划之间缺强绑定，历史重跑受当前目录约束，影响分析能在信息不全时返回完成。

## 发现

| 优先级 | 发现与证据 | 建议验收条件 |
| --- | --- | --- |
| P1 | **独立设计无法沿当前 workflow 正式收口。** `agent_workflow_init` 要 `source_read_id`，`case_design` 只是一种 Agent phase，不是 workflow stage；外部 Agent 链接该 workflow 后，完成状态又依赖最终测试报告和 `testing_closed`。隔离 HTTP 实测：现有基线发布去掉脚本 SHA、构建和环境返回 422。 | 无设备、脚本、构建时，分析/设计仍可发布、生成最终设计交付并完成任务；产品结论 `not_requested`。原正式执行的来源和证据门禁不放宽。 |
| P1 | **正式计划和质量基线不是同一条强绑定链。** `case_run` 可选 `quality_baseline_id`，而 `testing_plan.run_recipe` 只传 workflow/分项、目标、脚本 SHA、用例 ID 和矩阵；托管执行按配方派发。现有正式流程仍有来源与证据守门，但不会自动强制声明和校验新方案中的设计/自动化基线。 | 新计划冻结设计、实现和来源引用及用例对应关系，把引用纳入计划哈希；手动派发、托管派发、断点恢复、回执一致核对；旧计划不要被隐式标成已绑定。 |
| P1 | **历史可读不等于可重跑。** `validate_run_cases` 用当前 `ProjectCase` 内容核对历史快照，当前用例修改/删除就可能拒绝；已有隔离集成明确验证“旧快照仍能读，原绑定因当前用例修改被拒绝”。来源 resolver 同时要求当前 generation、content digest、用例集合。 | `current` 与 `historical` 分开：历史模式只消费有权限的封存用例/来源和固定脚本，核对可用构建和资源，产出新的 run；不能回退读取当前用例或标记为最新验收。最新模式仍严格核对当前来源。 |
| P1 | **仅正文发生行为变化时可能建议零回归并宣称分析完成。** `quality_impact` 需要前后两个已发布基线；受影响用例主要来自用例/规则 diff 和代码映射，而 `analysis_complete` 只要求无未映射代码。本轮实测：最大值 5→10，文档差异为 1，`analysis_complete=true`，`regression_cases=[]`。 | 先支持旧基线与新固定需求输入对比，再选修订范围；未审核的正文/规则/配置变化列为 unknown，不能作为缩小回归范围的依据；修订发布后再生成用例字段 diff。原有接口暂不能单独驱动自动跳过。 |
| P2 | **`parent_id` 不等于精确继承。** 当前发布按 case_id 从活跃目录捕获当前修订，只有部分路径读历史；未显式选择本次要采纳的 `case_revision_id`。锁和需求 `expected_revision` 防不住两个并行设计任务在同一需求版本上各自采用变化中的用例目录。 | 发布输入明确列出本次变更与继承的确切修订；主线的当前设计基线用 CAS，分支必须显式指定；在同一事务核对固定来源、评审结果、父基线及用例集合。 |

源码定位（Nexus）：`assistant/agent_workflow.py:46`、`contract/agent_workflow.py:11`、`contract/workflow_delivery.py:7`、`assistant/agent_tasks.py:182`、`api/rQuality.py:123`、`contract/testing_plan.py:222`、`loop/case_runner.py:317`、`casework/quality_baselines.py:64/94/302`、`casework/case_sources.py:171`、`casework/quality_context.py:190`。

## 方案本身需补的约束

1. **区分两个流程边界。** 资产交付流程负责分析、设计、评审、增量维护；正式执行复用现有执行 workflow。上层任务可以组合两者，不把四阶段执行账本改成全产品领域模型，也不新增第二套用例真源。
2. **版本新鲜度不是“所有内容的哈希相等”。** 冻结的输入包按适用端和发布线记录规范来源、参考资料、已批准决策及采集完整性。把机械差异与已核实行为影响分开。规划后出现变化时，显式决定保持历史计划、阻止后续派单，或生成新计划；绝不停机篡改进行中的清单。
3. **复用必须支持按项决策。** 复用记录写明消费者、范围、固定版本、依据和何时失效。覆盖不足只补缺口。回归建议和实际选集分开；只执行的任务缺资产时报告阻塞，而不是自行扩成全流程。
4. **澄清运行词义。** 查未知接单或重放同一幂等请求不是新运行；继续未完成计划保留计划和已有 run，但可按既有准入创建原来未派发的分项 run；修复后复测和再次执行必有独立运行身份。工作完成与产品通过永远分开。
5. **首期明确证据通道。** 现有绑定 workflow 拒绝非脚本执行（`loop/case_runner.py:348`）。人工执行、探索和无单一需求的产品级遍历可以纳入领域模型，但不是现有正式脚本链已经支持的交付路径；应在单独里程碑定义范围锁定、证据和结论准入。

## 本轮实际验证

| 层次 | 实际结果 |
| --- | --- |
| 线上控制面 | `agent_guide`、`project_list`、`requirement_list`、`quality_baseline_list`、`agent_workflow_list/get`、`scout_list` 成功返回。Hi3d 示例项目当前账号可读 8 项需求、23 条 workflow、0 条质量基线；因此并未在线上验证该项目的基线继承。 |
| 本机 Scout | `mino-scout status` 显示 0.1.185 正在运行，已连接、注册并发心跳，与 MCP 上报节点身份一致。不是实际业务执行证明。 |
| Nexus 隔离验证 | `check_versioned_quality.py` 241 项 HTTP 检查通过，`check_testing_plan.py` 53 项通过；managed、Agent 看板、需求看板、质量证据合同均通过，架构分层 0 违规。反例在临时数据库中执行；影响反例与原检查同次运行合计 249 项 HTTP 检查。 |
| Nexus → Scout → 回执 | `check_api_dispatch.py` 首次因 Nexus venv 缺 Scout 的 `psutil` 未进入执行；引用现有 Scout venv 依赖重跑通过。两个矩阵实例通过真实本地 HTTP；固定 Git、Scout worker、认证回执、结果投影和幂等均有断言。传输用隔离进程管道，不是线上 WebSocket/业务真机验收。 |
| Workbench / 协议 | `npm run verify` 通过；Nexus/Scout 协议实现和文档逐字一致。未做浏览器交互验收。 |

建议实施顺序：先防止未知影响被当作无影响，并把独立设计交付做实；再打通基线→计划→派发→回执与历史重跑；最后增加更多任务模板和执行策略。
