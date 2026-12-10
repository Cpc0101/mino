# Wave 2 候选版验收记录 · 2026-12-10

**决策：暂不合并，不发布。** 四个仓库均在本地 `codex/wave2-reliability` 分支。下面区分可重跑的工程检查与尚未取得的预发布证据；局部测试绿灯不替代上线放行。

## 1. 止血和并发治理

| 对象 | 已验证的路径 | 验证边界 |
| --- | --- | --- |
| Nexus | 8/16/32 个并发写入者分别保留了全部设备与 Studio；占满 64 个常规连接仍可做认证 WAL 读；阻塞 worker 存在时进程可退出，后继实例可获原服务锁。覆盖 OAuth/runtime 线程切换、只读 revision、原更新操作的隔离与恢复。 | 70 条 CI Python 命令在本地通过，最终加严后重跑 11 项相关检查。使用临时 SQLite 和子进程，不是生产数据库。入口：`MinoNexus/tools/check_wave2_runtime.py`。 |
| MCP 控制面 | 同账号 32 个独立 MCP session；先真实受理一笔持久化 case_run，在 8/16/32 三档并发执行 snapshot / inbox / wait，并在最高档取消原任务。最终专项中非 wait 请求 P99 为 32.73 / 79.27 / 198.37 ms。 | 进程内 ASGI + SQLite，单轮样本，不是设备执行、负载 SLA 或跨重部署统计。入口：`MinoNexus/tools/check_wave2_mcp_mix.py`。 |
| mino Hooks | Nexus 实际响应中的 task_id 可恢复；Cursor 两类前置事件只生成一份派发意图；业务网络记录中的 429 不触发平台冷却。另测控制面豁免、并发写入、安装更新互斥。 | 288 项 unittest 通过；事件按宿主格式输入，不代表 Cursor 客户端端到端实测。 |
| Scout | 33 条 execution-contracts 工作流命令在隔离 HOME 执行通过。覆盖记录分片恢复、父进程准入、桌面跨进程协调、Web 内存、iOS/Android、邮件隔离、GC 和记录重送；另测长跑状态上界与去重。 | 不是同一账号下真实设备并发。旧本机忽略目录 `tests/run_all.py` 的 21 个失败在基线 `8fc0216` 和候选版逐文件相同，未算通过。这组测试不在版本库，也不是该 CI 工作流。 |
| Workbench | 生产构建；真实 Chromium 经 FastAPI + SQLite 连续写入 finding revision 2、3，远端 revision 4 时保留本地未保存输入。真实 Scout 封存分片跨 100 行翻页，滚动窗口淘汰旧事件后仍保留首个失败断言。 | 浏览器请求在本进程内接入后端；未借用用户账号或生产 Workbench。 |

## 2. 跨仓契约

`.github/workflows/wave2-contracts.yml` 将 mino 当前提交与其余三仓的完整 SHA 固定在同一份检查中；跨私仓 checkout 所需的是 CI 的只读授权。工作流不部署，且本轮未声称 GitHub 托管端已执行。

- `mino/scripts/check_case_run_contract.py` 调用相邻 Nexus 真实的生产者，对照真实 MCP 形状并经 Hook 消费；不构造产品没有返回的 `execution_pending`。
- `MinoWorkbench/scripts/check-recovery.mjs --cross-repo` 与 `scripts/check-finding-browser.py` 分别覆盖 Scout 分片消费和浏览器实际保存行为。
- `MinoNexus/tools/check_workbench_routing_container.sh` 在一次性 Nginx 容器内使用实际 TLS/H2、compat 文件内容和本次构建标记验收；故意让候选返回 503，校验配置与静态根目录回退。容器的 systemctl shim 调用真实 nginx reload，不是整台腾讯云机器重部署。旧 worker 可能延迟退出，探针不得用旧 worker 的成功响应认证新配置。

## 3. macOS / Linux 自更新及剩余门禁

已在本机独立 launchd label 和隔离 Debian systemd PID 1 容器中验证受管进程崩溃、helper 存活、旧目录恢复和新 PID。这用的是专门的故障可执行文件，**不是**正式发布包从 Nexus 接收 node.update 后重新 REGISTER 的回执。双端固定包验收步骤与证据校验器在 `MinoScout/docs/registered-update-acceptance.md`、`MinoScout/scripts/verify_registered_update.py`。

**放行前缺少的证据：**

1. 指定可重部署的隔离 Nexus 环境或既有 CI 作业，以及同账号下可更换固定发布包的 macOS、Linux 测试节点和设备。账号标识本身不能证明哪些设备可故意启动崩溃包；不在个人常用 Scout 或生产环境替代演练。
2. 按 8 → 16 → 32 Agent 的矩阵在真实设备上混跑 case_run、task_wait、agent_workflow、截图和取消；途中真实运行部署脚本。保留逐档样本及 P99、WebSocket 关闭码、连接池错误、设备清单前后差异、任务原始回执。
3. 两端使用精确 build/tag/source commit 跑成功升级和启动崩溃回滚，核对原 operation 的 MCP 回执、实际新 PID、配置字节、REGISTER 身份与维护锁释放。不能用手工清槽或手造回执代替。
4. 验证没有 PoolTimeout、全站 1013、设备丢失、Hook 锁死或 needs_operator 假终态。任何失败都保持候选版未合并；只有全部真实门禁通过，才进入合并发布。

### 已固化的跨仓输入

| 候选仓库 | 提交 |
| --- | --- |
| MinoNexus | `c59ce9bbb76d0d1a7aa861c7c482e667aa13ac5a` |
| MinoScout | `37c525a190db470be4f35aaf56e97482bfcecd30` |
| MinoWorkbench | `8a19aefbfb31ac1dfd45a6d69c4e51cea4435dca` |

mino 使用包含本记录和跨仓工作流的提交。生产未执行部署或发包。为运行隔离容器，本机已启动 Docker Desktop；检查结束时还有非测试容器在运行，未停止 Docker。
