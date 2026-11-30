# hi3d 三期「商品生成与订单流转」长跑事故复盘（2026-11-30）

对象会话：`rollout-2026-11-30T16-10-32-01a22b81-6ea8-7f82-8e94-4770ed422cbf`
（16:10:32 → 20:55:59，本地时间；下文全部为 Asia/Shanghai）
范围：只分析平台侧（mino / MinoWorkbench / MinoScout / MinoNexus）造成的时间损失，不涉及脚本仓改动。
跨源 iframe（Stripe 地址表单）问题不在本文件讨论范围内，见 `docs/web-cross-origin-frames.md`。

---

## 0. 结论

这不是"某个页面点不动"的单点问题。同一段 4.76 小时里，iframe 只影响"地址填写"这一步；
真正把 40 分钟的任务拉成 4.76 小时的是 **四层放大**：

| 层 | 机制 | 时间代价 |
|---|---|---|
| 执行模型 | debug 通道"入队即返回"，平台没有服务端等待原语，Agent 只能用 `sleep N` + 轮询补齐 | ≈2.9 h（61%） |
| 任务分解 | 全量遍历任务被放进"编写态 debug 会话"，边探边写边跑 | 首个批次前空转 107 min |
| 证据与报告 | 结果只落盘成 JSON/截图，报告靠 shell 二次加工 | 报告回合 55.3M input tokens、238 条 shell |
| 会话与交互 | `write_stopped` 会话级中毒、零进度播报、请求不冻结快照、429 丢回合 | 33 min 纯空转 + 2 次"静默 40 分钟" |

同样的 23 个商品，正常应在 25–45 分钟（单 lane）或 8–15 分钟（多 lane）出结果。

---

## 1. 时间账

| 回合 | 起止 | 时长 | 工具调用 | 产出 | 助手可见消息 |
|---|---|---|---|---|---|
| T1 | 16:10:32 → 16:33:27 | 22.9 min | 205 | 只拿到 2 个 product id | 有 |
| T2「继续吧…把所有入口点一遍」 | 16:34:10 → 17:15:20 | **41.2 min** | 195 | 完整走通 2 个商品 | **0 条** |
| T3 地址指令 | 17:18:10 → 17:32:53 | 14.7 min | 120 | 无（429 终止） | 有 |
| T4「卡住了」 | 17:46:37 → 18:05:03 | 18.4 min | 84 | 首次可见消息在 18:05 | 1 条（18.4 min 后） |
| T5（同一回合延续） | 18:05:00 → 20:19:22 | 134.4 min | 289 | b1–b10，22 个可生图商品 + 重试 | 12 条 |
| T6「22 个都跑完了吧，给我失败清单和 curl」 | 20:19:22 → 20:55:59 | **36.6 min** | 274 | 报告 | **0 条**（直到最终答案） |

合计：**1167 次工具调用**，工具占用 **3.07 h（65%）**，模型侧 1.69 h；**上下文压缩 30 次**（平均每 9.5 min 一次）。
整线程 input **99.5M tokens**，其中 T6 一个回合 **55.3M（56%）**。

工具耗时结构（决定性的一条）：

| 工具 | 次数 | 总耗时 | 平均 |
|---|---|---|---|
| `write_stdin`（轮询） | 92 | **130.8 min** | 85.3 s |
| `exec_command` | 807 | 46.5 min | 3.5 s |
| `debug_case_status` | 79 | 1.5 min | 1.2 s |
| `debug_case_execute` | 87 | 1.3 min | **0.9 s** |

`debug_case_execute` 平均 0.9 秒返回，但真实工作要跑几分钟到几十分钟 —— 差额全靠轮询补。
另有 **120 条命令带 `sleep`，请求睡眠合计 11,631 秒（3.2 h）**。

---

## 2. 根因

### R1 执行模型：debug 通道没有"等待完成"，只有"入队"

- `debug_case_execute` 只是把命令写进 Scout 侧队列（`mino_nexus/loop/*` 入队 → Scout `debug_commands.take/finish`），MCP 立即返回。
  同一批代码里，正式通道 `case_run` 走的是阻塞式 `node.send(EXECUTE, ..., timeout=budget)`（`mino_nexus/loop/script_dispatch.py:212-220`）——
  也就是说"能等"的能力已经存在，只是 debug 通道没接。
- 后果：Agent 自己实现了等待，形态是
  `sleep 180; cat $OUT/xxx.json` → `write_stdin(yield_time_ms=200000..300000)` → 再 `sleep`。
  最小的等待粒度是"一次完整模型回合"，每次约 80k input tokens。
- 证据：92 次 `write_stdin` 共 130.8 min；120 条 `sleep` 命令；最慢调用全部是 5 分钟级 `write_stdin`。
- 这一项单独解释约 **2.9 h / 4.76 h**。

### R2 任务类型错配：全量遍历被当成"编写态调试"跑

- 87 次 `debug_case_execute` 的构成：`probe/build` **59**、`batch` 9、报告取证 4、其它 15。
  即三分之二的设备调用不是在跑商品，而是在探接口、试定位、改驱动。
- 同期 **46 次 shell 写入**脚本仓/工作区（`scripts/pre_shop_walk.py`、`flows/p3_debug.py`、`flows/p3_pay.py`、`flows/p3_post.py` 等），
  `flows/custom_trade_shop.py` 被读取 **152 次**。
- 表现：常量、定位器、地址表单、订单接口全部是"跑的时候现场发现的"，每发现一个就回到编写态改一次，再重跑。
- 平台侧缺口：没有"批量 sweep"一等公民，Agent 只能退化成"单会话 + 手写 for 循环"。

### R3 商品目录靠点击枚举，没有目录读取

- 16:10 → 16:57 共 47 分钟、22 次 `debug_case_execute`（`hi3d-p3-pre-walk-e1..e8`、`ids-a..d`、`ids-all-1/2` 等）才拿到 23 个 product id：
  逐个卡片 `click()` 后拦截 `history.pushState` 才能读出 id。
- 这是"数据任务"的天然起点，却变成了最贵的一步。平台没有 `catalog`/`dataset` 概念，也没有"一次探针返回列表"的约定。

### R4 证据是文件，不是结构

- Scout 把每条记录写进 `output/work/*.json`，模型侧只能 `grep`/`cat`/`jq`/`find`。
- T6 报告回合：**238 条 `exec_command`**（python heredoc 52、ls/find 48、grep 36、curl 36、jq 16、tail 10），
  输出 >2k 字符的 81 条、合计 **501k 字符**，触发 7 次压缩。
- 平台缺口：无 `run summary`（每项 status/error_class/error_message/duration/artifact refs）、无网络请求查询接口（只能靠人手工 `curl` 复核）。

### R5 报告请求不冻结快照：提问被当成"再跑一轮"

- 20:19:22 用户问"22 个都跑完了吧，给我所有失败商品和 curl"。
  事实是 b10（13 个商品，`do_pay=True`）20:02:29 下发、约 20:16 完成 —— 答案当时已经可以给。
- 但 Agent 之后又下发 **9 次 `debug_case_execute`** 和 11 次 `write_stdin`：
  `pay-probe-002`(20:18)、`002b`(20:19)、`b11`(20:22)、`status-check-2`(20:25)、`sanity-016`(20:26)、`016-fix1`(20:27)、
  `b12`(20:28)、`final-orders-and-005-curl`(20:35)、`failed-curl-capture`(20:43)、`failed-result-final`(20:47)，20:49 才开始写报告。
- 即"状态查询"被实现成"先补跑再回答"，36.6 分钟里 20 分钟是新增执行。
- 平台缺口：`report_snapshot(run_id)` —— 立即返回已完成项 + `running` 标记，永不触发新执行。

### R6 `write_stopped` 会话级中毒

- Scout 把"写结果未知"错误**锁存**在 case 对象上（`mino_scout/runtime/debug_session.py:261`：
  `case._debug_write_error = case._debug_write_error or error`），之后每条指令在
  `mino_scout/runtime/script_exec.py:2289` 直接 `raise`，该 debug 会话永久不可写。
- 本次触发点：19:33:36 的 `post-5`（一个 `await` 异常）→ 19:29:44/19:35:10/19:35:34/19:36:13/19:36:41 连续 5 次 `write_stopped`；
  19:36:20 关闭旧会话，19:36:53 新开会话。
- 代价：19:06:32（b7 下发）→ 19:39:45（b8 下发）之间 **33 分钟零商品进展**；`post-1..post-6` 探针整套重做，b8 的 9 个商品重新派发。
- 正确做法：只封禁"触发未知写结果的那一条 request"，其余请求可继续；或在确认停止后提供 `resume`，而不是强制换会话。

### R7 零进度播报

- T2 41.2 分钟 0 条助手消息；T6 36.6 分钟 0 条；T4 静默 18.4 分钟。
- 用户只能靠"卡住了""跑完了吗"来探测状态，每次探测都开一个新回合，进一步放大 token 与耗时。
- 30 次压缩同时抹掉了计划与已完成清单，导致重复读取（152 次同一文件）和重复执行（b10 13 个、b12 全量 pay 重跑）。

### R8 单 lane 串行，且没有幂等/去重

- 23 个商品全部串行在一个 debug 会话、一台设备上。批次结构是"每个 `debug_case_execute` 里 `for pid in PIDS: run_one(...)`"，固定 4 个一批（后期 9/13 个一批）。
- 结果：17:57（b1）→ 20:16（b10 结束）= **139 min / 22 个商品 ≈ 6.3 min/个**，而生图本身约 1 min/个。
- 重复执行明显：b10 13 个、b12 是 `pay_items` 去掉 016 后的全量 pay 重跑；b4 还带了一个"control-002"。
  没有任何"这项已完成、跳过"的幂等键（pid + phase + attempt）。
- 平台已有的多 lane 能力（`case_matrix`、`case_wall_budget_sec`、Web 共享 lane）只挂在 `case_run` 上，本次全程走 `debug_case`，一处都没吃到。

### R9 超时与重试策略把随机失败放大

- `run_one(..., timeout_s=300)` → 后续批次改成 210 → 90 → 110 → 120，说明 Agent 自己在"凑时间"；
  失败商品的 `wait_generation` 是纯 UI 轮询超时，5 个失败商品各等满一轮。
- 生图失败是服务端随机失败（005：`Generation failed. Your credits have been refunded.`，连续 3 次仍失败；015 第二次重试成功），
  失败被"就地重试"插在串行流里，每次重试都独占整条 lane。
- 缺失败分类：业务失败（生图随机失败）与环境失败（Stripe live 拒卡）在结果里同形，无法只重试该重试的。

### R10 环境前置没有先确认

- pre 环境 Stripe 是 live 模式，测试卡全部被拒：22 个商品**支付成功 0**。
- 这是环境事实，一条探针 5 分钟内可以确认。实际却是在 20:17 之后花约 31 分钟现写 `flows/p3_pay.py`、试卡、抓 3DS，
  最后也只能得到"支付段不可用"。
- 平台缺口：没有 `env facts / precondition probe` 的标准产物（登录态、支付渠道、feature flag、账号池状态），
  也没有"前置不满足 → 立刻 blocked 并标注受影响用例"的强制路径。

### R11 429 是轮询风暴的次生灾害

- T3（17:18–17:32）14.7 分钟内 120 次调用，触发 `exceeded retry limit, last status: 429 Too Many Requests`，整个回合作废。
- 触发原因不是外部故障，而是 R1 的轮询节奏。平台侧既没有调用预算，也没有"超出预算时优雅停下并给出续跑游标"。

---

## 3. 两类测试任务需要不同的地基（用户提出的分类）

| | A. 需求测试 | B. 全场景遍历 / 数据任务 |
|---|---|---|
| 输入 | 锁定原文用例 `expected_units` | 目录（商品/品类/环境组合） |
| 判定 | 每例通过/失败 + 证据 | 每项结果行 + 失败分类 + 可重跑 |
| 执行 | `case_run`（已支持 lane、`case_matrix`、`case_wall_budget_sec`） | **无一等公民**，本次退化成 debug + 手写循环 |
| 报告 | 用例级报告 | 汇总表 + 失败清单 + 网络证据 + curl |

现状：只有 A 是"一等公民"。B 一旦发生，就必然出现 R2/R3/R4/R8 —— 因为 Agent 必须在编写态里自己造一套 sweep。

---

## 4. 平台侧修复清单（只落 mino / Workbench / Scout / Nexus）

### P0 — 直接消掉 2.9 h

1. **等待原语**：`debug_case_execute(wait=true, deadline_ms)` 或 `debug_case_wait(request_id, deadline_ms)`，
   服务端阻塞到终态再返回（复用 `case_run` 已有的阻塞 `node.send` 语义），返回值带尾部 stdout 与结果摘要。
   验收：本场景 0 次 `sleep`、0 次 `write_stdin`。
2. **结构化 run summary**：`debug_case_status` / `run_summary(run_id, status=failed)` 返回
   `case_id/row_id/status/error_class/error_message/started/finished/duration/retry_count/artifact_refs`，
   支持 `status=failed` 直接过滤。报告不再需要 grep 原始 JSON。
3. **报告快照**：`report_snapshot(run_id)` 立即返回已完成项 + `running` 项，绝不触发新执行。
   验收：T6 那种提问 ≤30 s 出结果。
4. **网络证据一等公民**：`net_requests(run_id, filters)` 按用例/URL/method/status 过滤，
   返回 request/response 片段与可直接复用的 `curl`，不再依赖人工 `curl` 复核。

### P1 — 消掉 33 min 空转与 30 次压缩

5. **`write_stopped` 范围化**：只封禁触发未知写结果的那条 request；其余命令继续。
   提供 `debug_case_resume`（在守卫确认"该 request 已终止"后解锁），保留资源隔离语义不变。
6. **里程碑进度事件**：`queued → started → item-done → item-failed → retry → done` 自动推送到 Workbench 时间线，
   与 Agent 是否发言解耦；长回合内注入"已运行 N 分钟、完成 x/y"的最小播报。
7. **工具输出预算**：Scout/Nexus 在工具边界对截图、事件页、原始 JSON 做摘要 + 指针（而不是让模型读 12KB 页面再压缩 30 次）。
8. **回合预算与可恢复**：连续 N 次轮询/超 M 分钟自动收敛为"检查点 + 续跑游标"，替代 429 直接丢回合。

### P2 — 让 B 类任务不再退化成造轮子

9. **sweep 原语**：`case_sweep(catalog_ref, shard, lanes, retry_policy, idempotency_key)`——
   目录读取、分片、多 lane、每项重试/退避、幂等跳过、结果行汇总，全部在平台侧实现。
10. **debug → formal 自动升级**：项数 ≥ N 时强制走 `case_run`（`debug_case_checkpoint` 已经存在，
    只差"默认路径"），避免把数据任务当编写态跑。

---

## 5. 验收口径（修好没有，看这几条）

对同一 23 商品 sweep：

| 指标 | 本次 | 目标 |
|---|---|---|
| `sleep` / `write_stdin` 次数 | 120 / 92 | 0 / 0 |
| 工具调用总数 | 1167 | < 60 |
| 首次结果可见时间 | 18:05（T2 起算 91 min） | ≤ 2 min |
| 全量完成 | 225 min（到 20:19） | ≤ 45 min（单 lane）/ ≤ 15 min（4 lane） |
| 失败清单+curl 报告 | 36.6 min / 55.3M tokens | ≤ 30 s / ≤ 2M |
| 会话级中毒后恢复成本 | 33 min + 9 商品重跑 | 单条 request 隔离，0 重跑 |
| 429 | 1 次整回合丢失 | 0（预算内优雅收敛） |

---

## 6. 说明

- 本文件只做复盘与能力清单，未改任何脚本仓（`zhw_qa_hi3d` 等保持只读）。
- 本次未新增平台代码；`docs/web-cross-origin-frames.md`、`docs/data-sweep-runs.md`
  里已落地的能力（跨源 frame、`case_matrix`、多 lane、`case_wall_budget_sec`）解决的是 `case_run` 路径，
  本次事故走的 `debug_case` 路径没有覆盖到 P0-1/2/3。
