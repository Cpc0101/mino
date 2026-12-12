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

## 4. 2026-12-12 main 工作树：同账号多 Agent 的暂停、重连与更新交接

本记录针对 2026-12-12 本地 main 工作树。12 月 10 日的候选评审不是当前版本的故障清单。这里记录的是在已有的取消专池、心跳合并和固定版本更新机制上补齐的行为，不是生产发布记录。

| 用户操作 / 故障 | 保证 | 回归入口 |
| --- | --- | --- |
| 多个 Agent 共享账号，暂停其中一个看板 | 迟到的普通进度即使带当前 revision，也不能解除暂停。明确恢复原看板需提供原 task_id、事件 ID 和当前 revision，重复控制不新建执行。暂停不等于停止设备。 | MinoNexus/tools/check_agent_task_board.py |
| 任务暂停后请求停止 | 绑定该暂停看板的取消仅能命中已关联的原 run 或调试会话；同账号其他看板不能借此取消。即使普通 tracked call 已占满 64 席，也为原执行停止保留 2 席。 | MinoNexus/tools/check_wave2_mcp_mix.py |
| 通用线程池已满；Agent 需要签发或验证 session 后取消 | 签发和校验使用有截止时间的认证线程池，不再排在已阻塞的通用 worker 后面；不会跳过认证或把过载误记为已取消。 | MinoNexus/tools/check_mcp_worker_isolation.py |
| Hook 无法落盘派发意图 | 当前已绑定的 QA 会话不放行新的执行派发；只读查询不因这项错误被禁用。 | skills/mino/tests/test_p0_hook_fixes.py |
| 同一节点多拍心跳先于处理线程到达 | 逐帧校验后，按设备保留最新增量，包括拔出记录；旧代次不能刷新存活状态，旧能力不能补齐新快照。单连接待处理设备超过 4096 个或序列化增量超过 32 MiB 时，仅该连接重新注册，不静默淘汰设备。 | MinoNexus/tools/check_node_transport_boundaries.py |
| Nexus 已记录安装交接、尚未发送就退出 | 不自动补发。查询原操作；只在返回 can_reconcile_unstarted 时显式请求未开始核验。Scout 持久记录禁止原操作执行的凭据；当前认证连接确认后，Nexus 可解除占用，结果是「未执行」而非「升级成功」。不支持该能力的旧节点、进程已变或未开始证据不足时，不能靠这一操作解锁。所有更新回执在数据库提交时校验连接代次：旧连接的成功不能解锁，旧 busy 不能恢复派发。 | scripts/check_scout_update_handoff.py；MinoScout/scripts/check_rolling_service.py |
| 多节点等待更新，期间 Nexus 关停 | 更新调度按操作 ID 分页，每次最多 8 个在途任务；一个慢节点不会挡住其他节点的空闲位置。关停不再从积压请求启动新的安装；若数据库线程仍阻塞，Nexus 保留 SQLite 和进程锁直至进程退出，后继进程再接管。 | MinoNexus/tools/check_scout_update_worker.py |

本轮本地回归：290 项 Hook 单元测试通过；同账号 8、16、32 个真实 MCP 会话的进程内混合调用通过；40 个排队更新操作验证在途不超过 8 个；隔离子进程中永久阻塞更新 DB 线程，验证旧进程可以退出、后继可获得原锁。另一组检查在原进程刚提交交接记录、尚未发出安装时强制退出，由另一进程读取同一临时数据库：原占用保留，核验后释放，晚到提交被拒，安装器调用次数为 0。

跨仓交接检查需要同一 Python 3.12 环境具备 Nexus 和 Scout 两者的运行依赖，仓库按 mino、MinoNexus、MinoScout 相邻放置。在 mino 根目录执行 `python scripts/check_scout_update_handoff.py`。此检查也已接入四仓候选工作流，不连接真实节点、不下载或安装发布包。

**放行边界：** 本机的 8／16／32 是独立 MCP session，不是 32 台实机。临时 SQLite、模拟连接、实际处理函数和文件账本可以证明上述状态转移，不能替代真实部署脚本切换期间的端到端观测。正式放行仍需要隔离 Nexus、固定包的 macOS/Linux Scout，分别取得成功更新与故障回滚的原 operation 回执，核对运行 PID/build、设备清单、停止证据和占用释放。

## 5. 第二轮：可复现的改前现象与修复

| 场景 | 改前实际观察 | 修复后断言（隔离回归） |
| --- | --- | --- |
| Agent A 登记时盘点设备，Agent B 同时启动 | 人为停住 A 的可选 readiness 盘点，B 的独立登记在 1 秒内不能提交；盘点在 A 的 SQLite 写事务内。 | A 先提交再盘点。即使盘点未放行，B 也能提交，A 的盘点能看见已提交的任务。入口：`MinoNexus/tools/check_resume_discovery.py`。 |
| 同账号重复使用任务 ID | 标题相同但 scope 或环境不同，被当成同一个任务成功返回；已经取消的任务还可被重复 start 改写意图和版本号。 | 范围/环境不一致返回冲突；终态的原样登记可重读，不得改变意图、计划或版本。 |
| 同一 Agent 收到乱序/异常回包 | 已完成的 run 被迟到的 queued/wait 回包重新标为等待，或被另一个请求的回执串改。非布尔 pending 被当成停止等待；调试命令能退回 queued，或被整个任务的快照误标为结束。 | 原请求与首次确认的 run 绑定不变；终态不回退，格式有误不变更等待状态；调试命令按原 session/request 的命令回执更新，保留已确认阶段与游标。入口：`skills/mino/tests/test_agent_context.py`。 |
| Scout 尝试接管已占用的槽位；长请求超时/重复回包 | 新连接因未注册，原拒绝原因也发不出去；重复的准时回执进入迟到核对。模拟经过 1000 秒后才超时，真正的迟到结果反而无法核对。 | 负 ACK 发给申请连接，不碰当前节点；准时重复不做迟到核对。从等待结束起保留最多 900 秒、每连接最多 512 条身份用于原回执核对，不重发动作。入口：`MinoNexus/tools/check_node_transport_boundaries.py`。 |
| 固定更新确认恰逢超时，或回滚时 Nexus 暂时不可达 | 在 helper 最后观察和超时决定之间，子进程已确认新版本，helper 仍调用停服务；回滚成功后仍留下 awaiting_control_plane 阶段，包验收拒绝。 | 用同一安装锁裁决确认与停止，先确认不再停，先决定停则迟到状态不能认证正在停止的进程。重连恢复已记录的原阶段，不为旧数据猜测证据。入口：`MinoScout/scripts/check_rolling_service.py`。 |

以上为工程回归；服务管理器、时钟和网络时序可控，不是生产故障统计，也不取代隔离部署及真实系统服务升级验收。

本轮最终工作树的 Hook 单元回归通过 296 项；8/16/32 路 Hook 压力分别落盘 8/16/32 个不同派发意图，未丢失。另已通过同账号 8/16/32 个 MCP 会话混跑、Nexus 回调与重启恢复、Scout 更新回归和跨仓交接检查。
