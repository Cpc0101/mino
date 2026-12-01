# 批量遍历执行：从「两小时两个商品」到可并行扫全场

2026-11-30。本文件解释 hi3d 三期这类「23 个商品逐个遍历」任务为什么跑不动，
以及 Nexus / Scout 提供的通用能力与推荐用法。平台只提供能力，脚本内容由各脚本仓自行维护。

## 现象

一次任务要对 23 个商品各跑一遍商品生成与订单流转。两小时后只有 2 个商品完成。
这不是单条用例慢，而是**五处串行**叠加，任何一处都会把总时长钉在「串行 × 默认单例超时」上。

## 根因（五处串行，均已修复）

### 1. 同一 SN 的所有 Web 用例只进一个线程

Nexus 把同一台设备上的 Web 用例整批塞进一个 worker，23 个商品严格排队。
修复：`loop/case_exec._split_cases_for_workers` 轮转切分，worker 数由
`_web_workers_for` 决定 —— 取本次 run 真实预留的 lane 数，且不超过用例数；非 Web 平台恒为 1。
配套 `_split_cases_for_workers` 轮转切分保证每个 worker 分到稳定比例的变体，不会出现
「前 N 个商品全在一个 worker」。

### 2. 单例墙钟预算默认 1800 秒

`contract/step_pointer.compute_case_wall_budget_sec` 的默认下限是 1800 秒，
脚本目标派发另有固定 600 秒。一条卡住的用例就吃掉 30 分钟，串行时直接压垮整批。
修复：run 级 `case_wall_budget_sec` 上限（`RunRequest` 字段，0 = 保持默认，范围 0..86400）。
`loop/case_runner.apply_case_wall_budget` 在矩阵展开之后统一裁剪：用例自带的
`wall_budget_sec` 与上限取较小值，因此「单例更短」始终生效；结果写入
`execution_policy.case_wall_budget_sec`，任务文档可回读。

### 3. Web 资源账本按 run 记账

原先资源键是 `device:{sn}:{run_id}`，同一 run 的所有执行单元共用一个槽位，
即使开了多 worker 也互斥。
修复：改为按执行单元 `device:{sn}:{run_id}:{unit}`；Android 等仍是每设备稳定键。

### 4. 准入只给一个 run 预留一条 Web lane

多 worker 没有槽位可用，实际还是 1 路。
修复：`resources/device_admission` 按
`min(该 SN 上的用例数, MINO_WEB_RUN_MAX_LANES, 当前可用 lane)` 预留，
键为 `web:{sn}:lane:{i}`；`reserved_web_lanes_for_run` 让执行侧知道本次 run 拿到几条，
`_web_lane_demand` 按 run 实际占用的 lane 数计算占用，新建但尚未提交预留行的 run 至少计 1 条，防止超额准入。

### 5. Scout 抢 lane 失败立即 resource_busy

lane 已满时 Scout 立刻返回 `resource_busy`，且准入期间持锁、续租按首个 `case_id` 过滤，
导致排队中的执行单元全部判忙。
修复：`server_comm/script_records` 在锁外等待，最多 `MINO_WEB_LANE_WAIT_SEC`
（默认 30 秒，0..300，0 表示不等待）；`casework/execution_resources.renew_device_leases`
按 run + sn + package 续租该 run 的全部租约，不再只看第一条用例。

## 推荐的批量遍历用法

### 数据用 `case_matrix` 表达，不要复制脚本

```json
{
  "case_matrix": {
    "tests/HI3D-3/order_flow.py": [
      {"id": "sku-001", "inputs": {"product_id": "001"}},
      {"id": "sku-002", "inputs": {"product_id": "002"}}
    ]
  },
  "case_wall_budget_sec": 150
}
```

`casework/data_matrix.expand` 在 run 组装阶段把每行展开成独立 execution unit / session / attempt，
源 `case_id` 不变，行输入覆盖 `case_inputs` 同名字段；行数上限 10000。
展开发生在 `apply_case_wall_budget` 之前，因此**每一行都受同一个单例上限约束**。

### 给遍历类任务压一个单例上限

- 需求测试：保持默认（0），正确性优先；
- 全场遍历：建议 `case_wall_budget_sec` 设 90–180 秒。单个商品链路超过上限即收口为未完成，
  记 `blocked` / 超时，不会被误判通过，也不会拖住整批。

遍历任务吞掉的是「异常的单个商品」，不是静默放过；失败商品重复出现时按真实缺陷或脚本问题处理。

### 配置 Web 并行度

| 环境变量 | 位置 | 默认 | 范围 | 含义 |
|---|---|---:|---|---|
| `MINO_WEB_PLAYWRIGHT_LANES` | Scout 节点；Nexus 读同名值作为准入容量 | 8 | 1..64 | 该节点共享 Web lane 池容量 |
| `MINO_WEB_RUN_MAX_LANES` | Nexus | 8 | 1..64 | 单个 run 最多预留几条 lane |
| `MINO_WEB_LANE_WAIT_SEC` | Scout 节点 | 30 | 0..300 | 抢 lane 的最长排队秒数 |

有效并行 = min(该 SN 用例数, 本 run 上限, 当前空闲 lane)。两端读同一个 `MINO_WEB_PLAYWRIGHT_LANES`：Nexus 按它预留、Scout 按它开池，取值不一致时以实际空闲 lane 为准。lane 池是全节点共享的：
正式任务、调试会话、脚本、headed/headless 都在同一个池里记名，不会因执行形态分池。
23 个商品、节点容量 8 时，正常情况约 3 轮完成。

任务内完成顺序是轮转交错的：不要用「前几个商品」判断进度，按 `case_receipts` 与
`observability.active_cases` 看每个执行单元的真实状态。

## 两类测试任务要分开设计

平台的调度、预算与并行对两类任务的意义不同，脚本仓与派单方应按此分类：

1. **需求测试**：一个需求/一期功能 → 完整断言、原文逐条覆盖、默认预算。
   目标是「这条链路是否按需求成立」，正确性与证据优先，通常不需要矩阵展开。
2. **全场景/数据遍历测试**：把所有商品、数据行、输入组合都走一遍。
   目标是「有没有某个组合坏掉」。用 `case_matrix` 表达数据行，给单例压上限，
   让 lane 并行消化总量；结论按每个执行单元汇总，部分超时不算整批通过。

两者共用同一套脚本与执行单元协议，但派单参数（`case_matrix`、`case_wall_budget_sec`、
目标 lane 数）不同，不能把遍历任务套上需求测试的默认 1800 秒串行预算。

## 边界

- lane 并行只适用于 Web；移动端一台设备仍按顺序执行，横向扩展靠多设备。
- 单例上限设得过低会把慢链路判成未完成；先按真实链路耗时设定，再逐轮收紧。
- 超时、忙、等待都不等于失败，也不等于通过；结论以断言证据与 disposition 为准。
- 并行不改变隔离与写安全：每行独立 attempt，写结果未知仍走原隔离与恢复路径。

## 验证

- MinoNexus `tests/test_web_multi_lane.py`：轮转切分、worker 取 lane、单例上限（含更短值优先、0 为空操作）、
  按执行单元的资源键、准入预留多条 lane 与超额 busy、续租覆盖整 run、兄弟 lane 隔离与全设备守门。
- MinoScout `tests/test_web_shared_lane.py`：共享 lane 抢锁、排队等待、续租过滤。
- 本地运行：

```text
cd MinoNexus && python3 -m pytest -q tests/test_web_multi_lane.py tests/test_web_locator_frame.py tests/test_web_shared_lane.py
cd MinoScout && PYTHONPATH=. python3 -m pytest -q tests/test_web_shared_lane.py
```

上述是单元级验证，不是 hi3d 真实 23 商品端到端跑批验收。

## 分项计划接入（2026-12-01 源码）

新增testing_plan把遍历与用例正式执行放在同一任务计划下，逐组合冻结输入和目标，按分项最新完整run判定；多个局部run不能拼成单次全量。每目标最多100行、计划最多10000组，超限明确另行分批规划。本机CLI新增environment范围保留原文全集。使用与兼容边界见skills/mino/references/testing-plan.md及MinoNexus/docs/专题/分项测试计划开发交付.md；源码不等于线上已启用。
