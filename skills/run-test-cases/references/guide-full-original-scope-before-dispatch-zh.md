中文翻译；[英文主版本](guide-full-original-scope-before-dispatch.md)。按需阅读，保留原文/UI/API 字面量。

## 全集范围门禁（开跑前）

用户说“继续测试”“跑所有用例”或“验收这个需求”时，执行范围仍是需求原文的全部用例，不是当前 `tests/` 目录里已经有的脚本。已有锁定工作流时，开跑前读取原 workflow 的 `expected_units` 与 `coverage` 并复用原文快照，不重读需求或重新初始化；仅新建工作流时从飞书 CLI 或其他原文来源机器读取完整用例 ID 后初始化；不得用 `case_list`、当前目录文件数或设备能跑通的子集反推需求全集。

`case_run` 的 `script_targets[].case_ids=[]` 只表示执行 `tests/<需求ID>/` 下当前已有的全部脚本，不表示原文 `expected_units` 已全部实现。执行前要把这批脚本的 ID 与 `coverage.missing` / `coverage.verification_missing` 对账：

- `missing` 非空时，不能把“现有脚本全部通过”写成“需求全部通过”或“需求现有用例全部通过”；必须写成“当前已实现 X/Y，剩余 ID ...”。
- 用户要求全集但脚本不齐时，报告缺失 ID 和覆盖缺口；仅用户要求补齐脚本时转 write-test-cases 补齐后执行。只执行已有脚本时不得擅自扩展为编写任务，也不得报告全集通过。
- 如果用户明确只要求回归当前已有脚本，应在开跑前说明这是当前脚本子集，不能暗示原文全集已完成。
- 每条用例执行后读取真实 Scout 结果；只有有 `task_id` 和断言证据的 verification 才能计为 `formal_verified`，接单、动作完成或静态检查通过都不算。

正式 `case_run` 带 `script_targets` 时必须传 `workflow_id`，并保证 `project_id` 与本工作流一致；Nexus 会拒绝没有绑定成功 `case_source_read` 收据、范围未锁定、来源未验证或用例不在 `expected_units` 内的请求。401/400 `formal_run_requires_workflow_binding` 一类错误不是环境问题，执行专用任务报告缺少的原绑定，不重新 init 或扩大范围；新建任务按对应技能锁定来源，不绕过门禁。

原文锁定时同时声明完整 target_matrix；每批完成 5–10 条后重新读取 `agent_workflow_get.coverage`，按 `next_actions` 的 stage/action 继续；`next_units` 只是前十项 ID，不能把修复/准备项当正式派单清单。blocked/failed/deferred 不能关闭任务。真实外部依赖用 agent_workflow_dependency 保存，可交付 final=false 阶段缺口，但不能宣称全集执行完成；继续独立条目。只有 `testing_closed=true` 才能声明全部目标完整判定，`all_verified=true` 才能声明全部正式通过。`coverage.complete` 只是脚本实现阶段的兼容别名，不能证明正式测试已完成。
