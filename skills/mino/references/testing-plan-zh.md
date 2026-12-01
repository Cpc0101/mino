中文翻译；[英文主版本](testing-plan.md) 是 Agent 默认入口。用户回复使用用户语言，原文/UI/标识/API 字面量保留。

# 分项测试计划与单次全量交付

仅明确测试任务使用。新建全量、遍历或多环境测试默认采用本契约。先查询当前 MCP 工具是否有 `agent_workflow_execution` 和 init 的 `testing_plan`；没有则说明未部署此能力，不能声称具备单次全量门禁或自动续接。不安装技能、更新 Scout 或修改持久路由。

## 先判断任务类型

不是每个任务都从理解需求开始。用例已锁定且脚本已实现时直接复用原 `workflow_id` 执行，不再读来源、不再 init、不进入 analysis/case_design/authoring；脚本失败只按 `next_action` 修的 authoring 步骤修脚本再重跑；需求变化先 `action=impact` 登记 affected_units，再只改受影响用例。只有缺少用例或缺少脚本时才进入分析与编写。`activity_plan` 上报真实执行组合与依赖，例如直接复用是 `preparation → verification → report`；Nexus 按依赖拒绝跳步。

## 范围和版本

先机器读取成功来源回执，`expected_units` 始终保留原文全集。计划通过 `agent_workflow_init.testing_plan` 冻结，字段以 tools/list 为准。旧 workflow 已有正式准入时不能原地切新契约；保留历史，明确创建新工作流用于新一轮验收，不借此清零旧缺口。

计划含 `scopes`（每个 app/platform/environment/surface/build 对原文全集逐项判定）与 `parts`（case_suite / data_sweep）。scope 状态：applicable、blocked、not_applicable、excluded、unknown。范围外必须给 reason/reference；缺账号或样本是 blocked，不是 not_applicable；unknown 保留缺口。每个目标 target_matrix.case_ids 等于适用/阻塞清单与 selection 的交集，不能随意漏条。

每个目标最多一个case_suite，必须在同一正式run包含该环境完整适用原文ID；不能把套件分成多个part后拼接通过，遍历分项不填补套件缺条。仅遍历计划不声明需求全量通过。每个 part 冻结完整 script_commit、dataset_ref、rows 与输入；声明 priority、depends_on、case_wall_budget_sec、可选 max_full_runs 和 preparation_requirements。先满足依赖再按用户优先级，严格先后用 ordering=strict；priority 模式允许独立项继续。不改写原文预期。

商品遍历先冻结商品列表、筛选条件与时间，图片用内容哈希区别，不用文件名区别。rows 为商品×图片等组合，每组合独立 ID 和输入；不得用一个循环吞掉中途失败。矩阵每个用例最多100行，计划最多10000组；超限明确分批规划并披露总范围，不静默裁掉数据。新增商品进入新的增量计划。

## 复用与正式执行

新计划的每个可执行环境运行本机 CLI：

```text
mino-scout reuse-plan <workspace> --env <env> --requirement <REQ> --scope environment --select <本环境完整适用ID集合> --source-receipt <完整read回执.json> --json
```

source.expected_units 仍是全集，selected/cases 是该环境集合。工具不支持 environment 时报告具体兼容缺口；不要换成 smoke 冒充环境全量。没有可执行用例的目标仍保留 scope 判定，不派单。

读 `agent_workflow_get.recovery.next_actions` 的完整 run 配方。`response_complete=false` 时先分页读 recovery_actions，超大条目用 export；核对 plan_hash 后才能派单，不能执行首20行预览。选择真实设备，传 plan_part_id，保留完整 case_matrix、SHA、环境和构建。一次分项全量归属同一正式 run_id；多worker允许，多个run的局部通过不允许拼绿。跨环境分别正式执行，最终报告列出各环境分项run，不声称一个跨环境run。

分条调试/局部正式执行只用于准备和诊断。脚本修复后 `agent_workflow_execution` action=revise_script 固定新SHA和依据，生成新的计划代次，然后重新全量；修改验收标准、数据范围或环境策略需要新来源/新workflow，不能当定位修复。新代次不继承旧轮次的全量通过；旧回执和报告保留。重复执行受 max_full_runs 限制；未知写先核对原任务，不盲目重试。

## 用户消息和恢复

消息按 query、supplement、reprioritize、pause、resume、cancel 分类，用 request_id 和 get 返回的 control_revision 幂等登记。查询/补充后继续原工作流，不因回答了最后一句就结束。范围变更不能用 supplement 偷换范围。

每次 `agent_workflow_get` 的 summary 都有 `continuation`。required=true 仅是旧任务恢复状态；每条新请求先解除旧保护并重新分类，只有明确重新绑定同一测试任务才按 next_action 继续；非测试、暂停/取消和歧义请求不得自动续接；terminal/paused/blocked 或有未回答 help 才 required=false。state_token 变化代表真实推进；连续两次不变就是卡住，客户端会放行停止并保留状态待人工恢复。续接依赖本机 Codex hook，hook 变更需新会话 + `/hooks` 信任；Nexus 不自动启动 Agent。

pause/cancel 只停止新派单，不声称已运行Scout停止；运行任务仍用原task_id核对并按用户操作取消。恢复原 source_read_id、plan_hash、run和依赖。external_agent_checkpoint 的 automatic_agent_resume=false：外部聊天未继续时显示待恢复，不能伪称后台Agent仍在推理。

确认脚本已实现、固定版本与环境复用准入后，可用 action=managed、enabled=true、reference/note 启用服务端固定清单派单。它不依赖外部聊天持续在线；查询/补充不停止派单。服务端按完整run回执推进依赖并封存完整报告，不代替编写脚本或任意业务推理。修订后必须显式重新绑定新计划；未知ACK只核对同一准入，不能关闭状态或换request_id盲重试。后台派单状态与外部Agent心跳分别报告。

## 前置、诊断和变更

准备沿用Scout持久配方。part.preparation_requirements 声明recipe_id/recipe_revision；用 action=preparation 登记本人同项目真实Scout封存回执、资源引用与expires_at。状态ready必须符合对应配方身份/版本/目标，过期不能新派单；cleaned必须有清理证据。准备不产生产品通过，不能用无关recipe解除阻塞，也不能清理非任务拥有的数据。外部依赖继续用既有agent_workflow_dependency，等待期间推进独立分项。

诊断 action=diagnosis 分开 observation/hypothesis，绑定原失败证据与retest_run_id；category只是诊断分类，不是产品缺陷确认。changes_expectations=true 被拒绝，需新验收基线。产品修复作为独立开发任务，不由测试工具自动部署。先调用quality_impact对比固定基线及已审核代码映射，未映射变更保留未知；再用impact登记变更来源、affected_units和unknown_units；仅推荐回归，绝不缩小已冻结集合。需求/校验点/脚本/证据关系继续用现有verification_plan与质量基线，不用模型推测替代原文。

## 交付

新计划的逐条结果与问题在Workbench；对话输出重要变化、批次摘要、需处理问题和入口，同时立即发送要求的正式逐条回执，用户指定明细时完整提供。action=notify可用本人已绑定IM目的地订阅分项完成、计划完成和需处理事件，沿用账号校验、群披露、持久去重重试；已有IM订阅发送分项执行摘要，不把“消息发出”算测试完成。无配置不编造通知成功。

coverage.testing_closed 表示约定计划全部完整判定；all_verified 表示本计划全通过；requirement_all_verified 另要求原需求没有不适用/用户排除且非smoke。cumulative_all_verified只是历史累计，不能当本轮全量。报告单列每个分项应执行/已执行/完整判定/通过/失败/阻塞/剩余及run_id。只有testing_closed才封存final=true；缺口交付final=false并继续能推进的部分。
