中文翻译；[英文主版本](guide-full-set-and-formal-gates.md)。按需阅读，保留原文/UI/API 字面量。

## 正式执行准入

正式运行冻结 `case_execution.v1`：原文 read/hash、固定提交、应用/平台/环境/渠道/构建、输入、已审核知识。每个 `S` 在字面量 `CASE_ACTIONS` 声明需要实际执行的 capability；只有原文步骤作用域内的成功动作回执才覆盖该项。每个关键业务规则/人工纠正修订通过 `CASE_KNOWLEDGE={"P1":["revision-id"], "E1":["revision-id"]}` 绑定实际核验，不把“检索到”当“应用了”。

复合 `E1` 按原文拆 `E1.1/E1.2`，分别 `check(..., source_ref="E1", obligation="E1.1")` 并执行真实断言；一个断言不能覆盖全部子条件。`assert_equal` 接受真实 `app.observe` 信号，或 `actual` 加 `observation=signal` 且两者一致；常量、自造变量、空 do/check、页面身份替代业务条件均不能正式通过。静态准入在执行 Scout 对本例及依赖快照必跑，命令自检成功不替代正式准入。共享读状态仅允许 `mino_scout.runtime.business_state` 的公开导入，不访问 Scout 私有运行时。

## 资源闭环

缺少测试资源、保存生成文件或恢复依赖用例时，必须遵循 [测试资产与主动准备](../../mino/references/test-assets-zh.md)。准备成功不替代正式验证；不要把“当前账号没有”直接收敛成任务结束。
