---
name: write-test-cases
description: 将已确认人工业务用例实现或修复为可复用 Scout Python，关联原文、真实定位和有效断言。仅明确业务脚本编写使用，产品代码/普通单元测试不触发；原文分析走 analyze-test-case。
---

# 按需编写 Scout 用例

[英文主版本](SKILL.md) 是默认入口，本文件仅中文参考。保留原文/ID/UI 字面量并用用户语言回复。

## 范围优先

当前请求先分类；旧测试未完成不抢占开发。只执行已锁定脚本走 run-test-cases，不重做编写。未分析且未锁定的原文用 analyze-test-case，新需求设计 design-test-cases。沿用锁定 expected_units/快照/workflow，只有新全集编写先机器读取全部 ID。文件数/case_ids=[] 不是原文全集。按需读[来源/正式门禁](references/guide-full-set-and-formal-gates-zh.md)。

人工用例写完只是编写输入，不等于脚本实现。按明确人工用例完成测试已包含必要补写，除非明确禁止编写或仅跑指定固定脚本/版本，不再问编写授权。缺绑定先有界恢复原 work_package 与授权仓库/已发布映射，不直接断言脚本不存在。已授权编写则按 coverage.next_units 只补证实缺失单元，不重读/init 锁源、不新增需求分析。误判 execute-only 后按[同任务审计 agent_task_reconfigure](../mino/references/guide-reuse-the-correct-task-phases-zh.md)，仅成功同 task full+authoring 响应同步已绑定 task 的活跃本地 profile 为 testing；agent_task_unlink 仅移除证实的误关联。匹配当前源身份，不靠同项目/标题或旧 CSV；新 QA 无匹配源锁才读本次源锁全集。保留原 task/看板/workflow、源/范围/顺序/输入、在途固定版本、回执与全部未知写恢复 ID。本地 profile 切换或 agent_task_event 都不等于控制面模式纠正。

## 打通一条真实路径，再下一批

1. 读本次需要的[单文件结构](references/guide-objects-and-script-structure-zh.md)与[步骤/断言](references/guide-steps-and-verdicts-zh.md)。run(case) 直接拥有业务与原文引用，真实注册断言，不用共享 dispatcher/空 wrapper。
2. 只核验缺失签名；实际支持渐进 MCP 时索引 → 单工具 schema → tool_invoke，或当前 case_api 分类。缓存 schema，不枚举全部能力。
3. 本机工作区经 debug_case/execute，Scout 实测观察决定定位/断言，不先用其他 UI 工具探路，不编控件/坐标/账号/凭据/原文。[视觉/定位](references/guide-visual-evidence-and-locators-zh.md)仅相关需求时读。
4. 默认确定性 text/state/count/value。业务要求语义/视觉模型时声明源引用 MODEL_POLICY、调用/耗时预算并读取真实用量；按需读[能力](references/guide-app-capabilities-zh.md)与[模型例外](references/assertions-and-models-zh.md)。外部 Agent 上下文开销和 Scout 模型用量分开，未知不猜。
5. debug 证明路径，不是正式 PASS；只修实际证据的问题。结束调试并核验停止/资源后正式派单，按[编写步骤](references/guide-authoring-procedure-zh.md)与[发布](../mino/references/delivery-and-git-zh.md)做每批检查/选择性提交/push/远端 SHA。
6. mino-scout check --require-cases . 处理 error/warning 后重跑；info 是边界不要求消除。固定 revision 与原 workflow 走正式执行，只有原文/目标完整实际断言才证明通过。

仅按需读[工作区](references/debug-workspaces-zh.md)、[会话/认证](references/session-authentication-zh.md)、[对象/输入](references/runtime-data-and-flows-zh.md)、[长流程](references/guide-long-flows-zh.md)和对应 agent_guide extensions topic；先核实实际 schema。缺输入由 Agent 在授权内准备，脚本不内置自动补数/换号策略，未知写只核对不重放。

批次报告真实覆盖与缺口；看板保存证据，对话给重要变化和要求的即时逐条回执。all_implemented 仅证明脚本写齐，不是全集通过；未正式完整判定为非最终交付。调用/文本/耗时预算不取消服务器，也不证明完成。

## 来源理解与工具契约

新需求/变更或页面入口知识缺失时，先读[产品上下文](../product-context/SKILL-zh.md)，不靠重复点 UI 理解。飞书/Figma 的当前操作读[工具知识](../tool-knowledge/SKILL-zh.md)，以执行节点契约及固定来源版本为准；只执行原任务不重读来源。
