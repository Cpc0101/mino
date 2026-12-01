中文翻译；[英文主版本](guide-authoring-procedure.md)。按需阅读，保留原文/UI/API 字面量。

## 6. 编写流程

涉及业务数据与对象准备时，先读 [运行时数据与业务 flow](runtime-data-and-flows-zh.md)。涉及续接、租号、认证、登录或 OTP 时，先读 [会话、认证与验证码闭环](session-authentication-zh.md)，先核验当前 context 身份，再执行依赖认证的写动作。首次进入编写现场时，读 [本机调试会话与两套工作区](debug-workspaces-zh.md)。

1. **需求拆解**：按 `analyze-test-case` 固定原文与版本，明确每条前置、操作和业务预期。需求决定测什么，真实页面决定怎么操作。若本次只测新增、跳过未就绪项或先做运营配置，执行范围以 `brief-test` 的 `in_scope` 为准；原文全集仍按分析技能锁定。
2. **确认本机现场**：使用 `mino-scout status` 确认本机节点，以 MCP `device_list` 核验该节点设备可执行。没有本机设备时可以整理需求、记录缺口，不能编造定位或声称路径已验证。远端 Scout 只用于正式执行。
3. **启动调试会话**：在整个应用的编写工作区内维护 `config.yaml`、`tests/`、`pages/`、`flows/`。`debug_case` 显式传本机 `node_id`、`sn`、工作区绝对路径、应用 key、环境和请求 ID，不传 Git 地址或 commit。先确认当前 MCP 有这些工具；节点不支持时如实报告，不假设已经部署。
4. **先观察**：使用 `debug_case_execute` 的 `code` 或工作区内 `script_path`，调用 Scout 的 `app.hierarchy()` / `app.screenshot()`。`debug_case_status` 查询请求；`session_events` 按游标读完整证据，截图和大节点沿用原有 screenshot/artifact 接口。接单不是执行完成。
5. **验证定位**：从真实 nodes 或 hierarchy_text 写 pages，确认唯一性、可操作性，再执行动作并验证页面变化。记录会话、请求 ID、workspace_hash、code_hash 和事件引用。同一页面状态的证据可复用；状态或相关定位版本变化后重新核验。
6. **分段打通公共路径**：在同一会话刷新 pages、flows 并反复执行。登录、商详、模型选择、结算等当前需求需要的公共路径先实测，再扩展依赖它们的用例。普通错误只结束当前片段；`write_outcome_unknown` 后只核对证据，不重复写入、不通过 reset 绕过停止。
7. **扩展完整用例**：把已验证路径整理为 `tests/<需求ID>/<case_id>.py` 的 `run(case)`，保留本文件的前置、操作和完整业务断言。到达页面或找到文字不能替代金额、币种、对象关联等预期。缺数据先实际核实，并在已有授权范围内尝试明确准备路径；只有说明和直接 abort 的文件属于缺口记录，不计完整实现。
8. **结束调试并正式验证**：`debug_case_close` 请求结束，等待 Scout 确认停止与资源结算。静态检查通过后固定 Git commit，使用独立初始状态 `case_run`；本机或远端 Scout 都可正式执行。调试现场及片段通过不能拼成整例通过。
9. **修复与定向回归**：按本次失败证据修改，重新核验受影响的定位/路径，固定新版本并创建新的正式 attempt。

进度分别报告：`expected_total`、已声明、草稿、完整实现、路径验证、正式执行，以及正式通过／失败／阻塞／未执行。每项附版本与证据；文件数和 `completed` 不能替代完成用例数或通过数。每批结束都读取 `agent_workflow_get.coverage`，不能凭记忆判断是否还有用例。

正式提交前在编写工作区运行 `mino-scout check --require-cases .`。error 或 warning 必须处理后重新检查；`source_remote/info` 是检查边界，不要求消除。这个正式门禁不阻止向调试会话提交观察片段。调试片段仍遵守 Scout API、设备路由、错误停止及证据要求。
