中文翻译；[英文主版本](guide-execute-only-preparation-is-not-requirement-analysis.md)。按需阅读，保留原文/UI/API 字面量。

## 执行准备 ≠ 理解需求

仅确认同任务复用/续跑、脚本已实现且固定版本齐备时用 execute-only（不是仅人工用例完成），先读一份有界回执：`agent_workflow_get(workflow_id=<原 ID>, section="execution", environment=<已选环境>, app_id=<已选应用>, limit=5)`。用户要求从表尾逐条执行时加 `case_order="source_desc"`；从表头用 `source_asc`。用户指定飞书目标表时传 `expected_sheet_id`，知道 spreadsheet token 也一并传 `expected_spreadsheet_token`；源码只锁了 CSV 或其他表则报错，不能借用其行序/行号写回。保留同一查询，下次压缩或续接时直接复用，不重复跑预检、查 guide、扫仓库、读旧 CSV、重建行号映射。

- 以回执 `next_action` 为准：`run_formal` 用返回的单条 ID、目标和固定 revision；`run_full_manifest` 用原计划分项的完整配方。两者都传返回的 `client_request_id`；派发回执丢失时先查原工作流，有原正式 task ID 就等待它，否则只可用原 ID 和原参数进行有界幂等恢复。严格串行只派首条，不用普通 coverage 的头部待办替代。
- 需要首条的判定口径或项目事实时，用同一查询参数请求 `section="work_package"`。锁定原文、验证计划、已审核且适用的项目记忆、历史导航和当前账号库存的证明力度不同。账号库存不证明当前角色或登录，历史入口不证明当前环境可达；可复用数据或能力不等于完整脚本。缺上下文不重读全量需求，也不扩大 execute-only 范围。
- `blocked` 说明用例、原因码及需要补的绑定/前置，先有界恢复可补绑定，缺绑定不证明缺脚本；已授权补写按[同任务模式纠正](../../mino/references/guide-reuse-the-correct-task-phases-zh.md)转路，不直接退出整个任务；不能把人工用例当成自动化脚本，不能推断脚本 SHA、猜表行或改范围。目标/表位置无法核实时不要试跑；封存的多用例计划不能硬拆为逐条。独立调度也不能绕过用户明确的严格顺序。
- 只对 `writeback_candidates` 中已判定的用例调用 `case_sheet_writeback`（带原 `agent_task_id`、锁定 workflow/用例/目标及明确的结果列和表头；优先用候选里的锁定列绑定，缺失时不猜；失败备注描述正式发生的差异）。Nexus 核对当前编号、表头和结果格，持久登记后写入并回读值与颜色；只有 `confirmed` 才是交付成功。已确认则跳过。未知或超时用 `case_sheet_reconcile`；没有回写 ID 先按原 workflow/用例列出回执，再带原 ID 只读核对。严格逐条且要求回写时，先确认当前已判定条目的回写再派下一条；无法确认则带回执报告该条未回写。无候选、未判定、缺前置、技术失败都不着色；不要用 CLI 手工拼写入，也不要重放未知写。
- 探查必须有本条待证事实；初查加一次有新线索的复核仍无结果就记录已查路径、缺口和解除条件。不能换关键词/猜 URL 扫路由，或反复查 help。旧服务若不支持有界回执，应清楚报告；不能回退为无边界搜索。

准备阶段对外上报的 `phase` 必须在已声明的活动集合内（如 `preparation` / `verification`）。**禁止**在 execute-only 中创建或重开 workflow、执行 `agent_workflow_init`、产生 `analysis` / `case_design` / `authoring` 活动，或上报 `phase=analysis`/「理解需求」。缺原工作流、锁定来源或脚本版本绑定时，报告具体缺口（缺哪个 ID/字段），不要用“重新理解需求”兜底，也不要静默扩成分析或编写任务。

建单示例（顺序与依赖按本次实际范围）：

```text
agent_task_start(
  task_id="hi3d-cn-web-teamspace-regress-20261201",
  title="Hi3D 国内 Web 用例逐条执行",
  project_id="<project>", scope="按锁定用例逐条执行并回写",
  environment="test", intent="execute_only",
  activity_plan=["preparation", "verification", "report"])
```

`intent="execute_only"` 是服务端硬门禁：`activity_plan` 含 `analysis`/`case_design`/`authoring` 会被拒绝，后续 `agent_task_event` 也不能上报这些 phase。存量任务首次以该 intent 重登记时，看板会把旧计划里的设计阶段过滤掉，只展示真实执行组合。

需求确实变了（原文、用例或预期发生实际变化）才进入增量需求分析。人工明确纠正并授权补写/修复脚本不要求来源哈希或 expected_units 变化：原 task 用 agent_task_reconfigure(intent="full", activity_plan 含 authoring) 审计，成功响应后同步本地 profile，保留既有源/全集/在途版本，不重建。缺绑定本身不授权编写，也不证明脚本不存在。

API、数据矩阵、Agent 页面资产、Allure 与缺陷回写见[测试扩展接口](../../mino/references/testing-extensions-zh.md)，仅使用执行节点已具备的能力。

发现遗漏、共享阻塞、异步等待或人工纠正时读[人工纠正后的执行复核](../../mino/references/feedback-driven-review-zh.md)。

测试任务先读[测试质量、缺口求助与逐条回执](../../mino/references/execution-discipline-zh.md)：缺口立即查证或问人，不编账号、不改原文预期；正式终态逐条在可见对话回执，调试/准备不计正式通过。

**触发与读结果用 MCP；本机 Scout 运维用 CLI。** Nexus 管任务索引、设备/账号租约和状态投影；Scout 拉仓、独立执行并保存完整记录。Workbench 从 Nexus 取列表，经 Nexus 转发读取原执行 Scout 的详情。正式执行的 Git 副本、输出和证据保存在执行工作区的 task_id 目录下，不删除为临时副本；各 attempt 的 source/output 独立。旧记录继续可读。

认证、登录/OTP 排障、续接或租约冲突先读 [会话、认证与验证码闭环](../../write-test-cases/references/session-authentication-zh.md)。正式 run 不继承 debug context；显式 `account_id` 仅约束租号，不能替代本次认证。

本技能负责固定版本的正式执行。本机编写与保留现场的调试使用 write-test-cases 的 `debug_case` 流程。远端 Scout 只执行正式用例；执行输出目录以 `session_record` 返回的路径为准，不在编写工作区堆放运行数据。

执行 Mino 任务时，被测 UI 只经 MCP `case_run` → Scout 操作和取证。不得用 Computer Use、浏览器控制、Playwright、adb、Appium、WDA 或其他桌面自动化工具替代 Scout，也不得先手动点一遍再声称已由 Scout 验证。

开跑前用一两句话告诉用户：将跑哪些用例、哪台设备、哪个环境。
