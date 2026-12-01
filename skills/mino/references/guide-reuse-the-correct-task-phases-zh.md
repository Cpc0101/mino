中文翻译；[英文主版本](guide-reuse-the-correct-task-phases.md)。按需阅读，保留原文/UI/API 字面量。

## 任务类型与阶段复用

先按用户处境选择路径，不按上一次工具或习惯：

| 处境 | 路径 | 禁止 |
|---|---|---|
| 用例已锁定且脚本已实现，用户要求执行/复用/不要重新理解需求 | 直接 `case_run`，复用原 `workflow_id` | `case_source_read`、bootstrap/draft/init、`phase=analysis\|case_design\|authoring` |
| 需求或验收标准发生变化 | `agent_workflow_execution(action=impact)` 登记 affected_units/unknown_units，只修订受影响用例并重跑 | 重建工作流、全量重新理解 |
| 真实回执显示脚本失败 | 按 `coverage.next_actions` 的 `authoring/repair_script` 修该脚本，再重跑该用例 | 重新设计需求或全量用例 |
| 需求在但还没有用例 | `analysis → case_design → authoring → verification` | 跳过设计直接跑 |
| 只有人工用例原文 | `case_source_read → agent_workflow_init → authoring → verification` | 未锁定原文就写脚本 |
| 无逐条用例，需要遍历/探索 | `exploration` | 把遍历结果冒充锁定用例的正式通过 |

阶段组合由实际执行决定，不是固定六步。直接复用已有脚本的执行任务只有 `preparation → verification → report`，并传 `intent="execute_only"`；用 `agent_task_start(activity_plan=[...])` 上报真实顺序，Nexus 会按依赖校验；未声明时看板从关联工作流的 `next_actions` 推导组合。服务端会拒绝在已锁定且脚本齐备的工作流上重新进入分析/编写阶段。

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
