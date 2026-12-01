---
name: run-test-cases
description: 通过 Nexus 正式执行已实现的 Mino 业务用例，读取原 Scout 断言/证据并报告或回写。用于明确执行、授权任务跟进和失败分析；接单、动作和不可用证据不是 PASS，产品开发不触发。
---

# 有界上下文执行已有用例

[英文主版本](SKILL.md) 是默认入口；本文件仅中文参考，回复使用用户语言。

## 执行专用

先按本条请求分类；开发、暂停/取消或歧义不能续跑旧测试。明确续接才重新激活真实 session_id 的原 execute-only/workflow；新任务显式绑定自己。只读响应不激活保护，停用后旧 ledger 不拦截结束。

复用原 task/workflow、锁定来源、完整 ID、目标和固定脚本提交。不得重读/init/理解需求/编写/重复预检或全目录探查；缺绑定明确报哪个字段，不重建。

一次 agent_workflow_get(section="execution",limit=5) 带原环境/app/surface/order，表尾 source_desc 并保留锁定 sheet。按 next_action 精确派 run_formal 的固定 revision/client_request_id，wait_formal 等原任务；首条事实仅同参数 work_package。截断 manifest 不派单。

多步 QA 先真实看板及可见 startup_message/board_url，沿用 agent_task_id；intent=execute_only，实际 preparation/verification/report，不加 analysis。hooks 安装另需确认。

## 派单 → 摘要 → 变化 → 证据

1. 仅核验返回绑定中缺失/变化的前置。按需读[准入](references/guide-ownership-and-prerequisites-zh.md)与[派单](references/guide-dispatch-and-follow-up-zh.md)，不扫描无关仓库。
2. 固定 revision、原 workflow、明确输入/目标派一次 case_run，保存 task/session/attempt/request。受理/排队不是 PASS；未知 ACK 查原任务，不换请求重复写。
3. task_snapshot 读有界摘要，task_wait 按版本等变化；无变化不重读需求/目录/证据。
4. 实际进展/终态后读取需要的页，保持原任务归属；单节点不同 lane 可独立并行，不抢占其他资源。
5. 必要时读取 session_record/session_events 与断言/归因；图片/artifact 仅视觉要求或结构不足时读取。错误/取消/隔离/证据不可用按[原结果](references/guide-read-original-results-zh.md)处理。
6. 看板保存逐条证据；对话给重要变化/摘要/问题/入口，要求的完整正式回执仍按 receipt_id 立即去重发送。[报告](references/guide-visible-reporting-zh.md)不替代逐条送达。未完整范围/目标/未知写 final=false，testing_closed 才 final=true，all_verified 才全集正式 PASS。

按需引用：[完整范围](references/guide-full-original-scope-before-dispatch-zh.md)、[业务基线](references/guide-optional-quality-baseline-zh.md)、[数据准备](references/guide-data-preparation-and-convergence-zh.md)、[统计/冻结回执](references/guide-statistics-time-and-frozen-multi-target-receipts-zh.md)、[矩阵](references/guide-long-running-matrices-zh.md)、[正式飞书回写](references/guide-execute-only-preparation-is-not-requirement-analysis-zh.md)、[会话/认证](../write-test-cases/references/session-authentication-zh.md)。不预加载全部。

准备/debug 不计正式通过；暂停/切换不代表设备停止或资源释放。预算耗尽交付原进度与非最终检查点，不改预期/范围、不冒充完成。
