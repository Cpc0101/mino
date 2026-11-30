# Agent / MCP / 任务生命周期代码审查（2026-11-30）

## 范围与结果

检查 Agent → MCP → Nexus → Scout 调用链、启动准入、Agent 暂停/恢复、取消、调试片段、正式任务与回执记录。按产品代码审查处理；未创建业务测试工作流、未访问真实业务库或目标 UI。

229 项定向/组件校验与 14 组工程回归通过；Nexus 分层检查、两仓 compileall、git diff --check 均通过。229 = 197 项原组件回归 + 24 项 Agent/MCP 定向校验 + 8 项 Scout 准入校验。缺陷反例不重复计入该总数。

## 修复与加固

| 链路 | 问题 | 处理 |
|---|---|---|
| Agent 暂停 | 在途工具回执覆盖暂停，最后一个回执自动恢复 running | 暂停/显式恢复同步到在途调用；回执遵守暂停状态 |
| Agent 写准入 | 暂停仍能写；暂停期间只读调用或问题回执可能打开写入口 | 事务内拒绝新增写调用；只读与收尾账本例外；读调用、问题和答案回执不自动解除暂停 |
| Agent 恢复 | 加固写门禁后，合法原请求续接可能被阻止 | Nexus 内部续接在原请求身份、版本、候选值和领取成功后显式恢复；过期回复不解除暂停 |
| 工具回执 | 未知/错身份/冲突回执能修改状态；重复回执重复更新 | 校验 call_id 和工具名；同内容重复回执幂等，冲突拒绝 |
| MCP 参数 | arguments 为数组、null、字符串仍分派；空批次处理不明确 | 分派前类型检查，非法参数 -32602；空批次 -32600 |
| MCP 大回执 | 写操作结果超限后丢失原任务引用并建议重试 | 保留有界原 task/run/session/attempt 等引用与 operation_ok；写操作禁止自动重试，查询原对象 |
| MCP 不确定结果 | result_uncertain 的重试标志与“勿重复写”提示冲突 | 写调用 retryable=false；只读保留可重试语义 |
| 回执日志/看板 | 工具成功后日志、工具账本或 Agent 收尾失败遮蔽原操作结果 | 返回原操作与原引用、记录日志；Agent 收尾失败带 agent_board_sync_failed，未对账账本保持未结束，不虚构完成 |
| Debug 停止闩 | 新组件嵌套 execution/execution_control 的未知写未跨片段保留 | 解析顶层与嵌套停止控制；持久保留写停止闩；普通写前错误仍可在下一片段修复 |
| Debug 关闭 | 停止闩存在时关闭会话可能将未知边界改成未执行 | 关闭仍保留 unknown 与隔离，不产生正式测试结论 |
| Native 写边界 | _device 未统一检查持久 debug 停止闩与连接门禁 | 实际写之前检查统一门禁；executor 的 write_stopped 包含 debug 持久闩 |
| Scout 并发启动 | 锁外等待后缺少再次检查，同设备两线程都能启动 | spawn 前再次检查设备占用、更新、关闭与取消意图 |
| Scout 标识隔离 | jobs/lane 以 attempt 为键，跨 task 冲突可能覆盖或误取消 | 活跃及准入期间预留 attempt 身份；冲突落盘 blocked；取消/调试准入/worker 状态核对 task+attempt |
| Scout 启动失败 | Event/Pipe/Process 准备失败留下 accepted 且没有 worker | 准备与启动统一异常处理，落盘 worker_start_failed/no，清理本次资源 |
| 后置诊断 | 诊断缓存缺 owner 等异常遮蔽已经封存的执行回执 | 后置诊断容错，不改变或隐藏已封存结果 |
| 工程校验 | 连接检查 fixture 缺新增运行时字段，目录隔离不完整 | 修复既有工程检查 fixture，在临时 Scout HOME 内运行并恢复环境 |

主要缺陷均先用隔离反例复现，再改源码并复跑。合法恢复与普通错误可修复性作为防回归项补充验证。

## 工程验证

Nexus：check_agent_task_board、check_execution_dispatch、check_execution_hardening、check_debug_resource_recovery、check_nexus_record_sync、check_nexus_callback_lifecycle、check_feedback_closeout、check_api_dispatch。

Scout：check_debug_lifecycle、check_worker_start、check_worker_stop、check_connection_contracts、check_case_lifecycle、check_api_target。

正式调度隔离验证实际经过 run_cases → 持久派单 → 私有管道 → Scout submit → spawn → 固定 Git 来源 → 本地 HTTP → record.sync，共两个矩阵实例；同 request 不重复执行。Debug 验证包含真实保留进程、多片段、历史/活跃请求、排队与执行中取消、硬超时、进程树停止与隔离。不把 accepted、手势返回、调试完成当作业务通过。

API 检查首次独立运行缺 psutil/jsonschema；最终通过 PYTHONPATH 复用两仓已有 Python 3.12 环境依赖后通过，未安装依赖、未变更依赖声明。

## 支持边界

- **Agent paused 只控制 Agent 新调用，不会暂停在途动作或已派发的正式 Scout worker。正式任务现有接口是取消，没有执行器级暂停/恢复接口。** 本轮未新增该功能。
- 没有真实业务页面/环境，不宣称业务、Canvas/PDF/编辑器或系统权限弹窗已验收；Windows 未做真机验收。
- 未修改 tests/test_*.py，未运行 pytest；保留原有未提交变更。
- 未发布、打包、安装、重启或提交。旧 wheel/freeze 产物不对应本轮源码。

## 可追溯产物

- 机器报告与九个本轮修改源码文件 SHA-256：`/Users/changpengcheng/code/mino/build/agent-mcp-lifecycle-audit/verification.json`
- 回归及反例日志：`/Users/changpengcheng/code/mino/build/agent-mcp-lifecycle-audit/logs/`
- 隔离定向脚本：`/Users/changpengcheng/code/mino/build/agent-mcp-lifecycle-audit/`

构建目录为本地产物，不入库。报告记录的是当前源码的隔离校验结果，不是旧发布产物或真实业务验收结果。
