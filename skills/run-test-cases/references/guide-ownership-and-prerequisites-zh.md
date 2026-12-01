中文翻译；[英文主版本](guide-ownership-and-prerequisites.md)。按需阅读，保留原文/UI/API 字面量。

## 资源闭环

缺少测试资源、保存生成文件或恢复依赖用例时，必须遵循 [测试资产与主动准备](../../mino/references/test-assets-zh.md)。准备成功不替代正式验证；不要把“当前账号没有”直接收敛成任务结束。

### 准入结果必须结构化，禁止空转

派单前/派单被拒时，把服务端返回的准入字段原样拆开报告，不自行归因，也不反复重试期待状态自己变好：

- 冲突对象：`blocking_code`、`busy_task_id`、被隔离/被占用的 **具体资源键**（lane、`run_id`、sn），不要把它扩大成“整个节点不可用”；
- 容量：Web lane 的 `total`/`free` 与是否 `web_parallel_full`；设备用 `executable`；
- 是否可重试：`retryable` 及需要等待的条件（谁释放、哪条 lane 空闲、哪个 run 结束）；
- 拒绝 vs 排队：明确这次是**准入被拒**还是**已排队**，不要把拒绝写成“正在执行”。

同一 `blocking_code` + 同一资源键没有变化时，**禁止**重复 `case_run`/`admission`/`recheck`/`recovery`；读一次最新状态即可。资源确实不足或仍被隔离时立即以 `blocked` 结束本轮并给出上面的结构化字段与下一步条件，不空转。

**隔离/占用按资源粒度判断**：某个 lane、某个 run 或某台物理设备被隔离/占用，不代表同一 Scout 节点上的其他独立 lane、其他任务或其他设备不可执行。资源够用就必须允许并发执行多个任务；不得因为“一个节点只跑一个任务”而误挡。

run 结果未知（`execution_started=unknown`）时保持写停止，只读核验，不做无变化的循环恢复；恢复请求按稳定 `request_id` 幂等重试，有界退避，超过上限即报 blocked 并保留隔离与证据。
