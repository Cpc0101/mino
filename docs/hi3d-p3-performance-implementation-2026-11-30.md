# hi3d 三期长流程优化实现与验证

日期：2026-11-30（Asia/Shanghai）。范围：MinoNexus、MinoScout、MinoWorkbench 与 mino 仓库内的技能说明。没有运行 hi3d 业务任务、付款、修改商品素材或脚本仓；没有安装、发布、重启、提交或推送。

## 落地清单

| 复核问题 | 已落地改动 | 边界 |
|---|---|---|
| Scout 外部占用与 Nexus 预留用 max 合并，产生超额承诺 | 按 run 汇总 lane claim/reservation，集合并集去重，匿名占用保守相加；SQL 前缀正确转义；容量与并发上限共同准入 | 旧心跳缺精确 lane 身份时可能保守少分配，不虚报空闲 |
| 静态分桶尾部拖慢 | Web 共享队列，按预算长项优先；每 worker 完成后领取下一项；worker 异常不会静默变成任务完成 | 原生设备仍逐例顺序执行，账号租约与未知写闩不变；不自动重试业务写 |
| 全批预算串行求和 | 独立 run_wall_budget_sec / case_wall_budget_sec / phase_budgets / max_parallelism；初次准入事务按实际保留 lane 冻结自动总预算，长项优先模拟每 lane 完整预算与派发开销 | 后续 put/retry 不延长截止；显式 SLA 保持不变；23×150 秒的4路预算约1690秒，1路6450秒，预算不是实测耗时 |
| shell sleep、全量查询与上下文往返 | task_snapshot 有界分页、状态/阶段/阶段状态过滤；task_wait 和 debug_case_wait 等版本变化/终态 | 目前是服务端有界读取等待，不是完整推送事件总线；30秒超时不取消、不重提执行 |
| 各阶段结果混合、报告触发执行 | Scout flow/phase 事件、本轮 task/attempt/请求/观察/artifact 身份；Nexus 只投影阶段元数据；Workbench 区分阶段记录和正式判定 | completed/reconciled 不补整例 PASS；历史结果不冒充本轮终态 |
| 输入错误、共同支付阻塞重复试 | case.flow.validate_inputs 严格结构校验、禁止远程 schema 引用；case.flow.require 的只读探针与同任务/目标/账号/版本共同失败缓存；SQLite 互斥租约阻止并发重复探针 | 人像/双人/宠物等实际业务有效性仍须真实读取断言；正向成功不缓存；支付配置不会由平台擅改 |
| 失败整例重复执行与未知写 | 阶段逻辑键排除 attempt，包含矩阵行ID、应用、环境、目标、账号、输入、来源和版本；reconcile 只读探针与新鲜观察断言；父任务停止/释放与账号、设备、reservation 全部释放后才能明确 resume | 不自动跳阶段或回放 POST；隔离/未知阶段不可复用；检查点不是付款幂等服务 |
| 网络证据缺通用检索 | 复用 Scout 原 Web listener/API recorder，脱敏请求/响应/错误索引；record.network → 本人原执行节点代理 → session_network；Workbench 筛选/分页/复制 curl | 非结构化/上传/超大正文省略并标记；curl 不执行，脱敏凭据不可直接复用；API 429 Retry-After 保存为遥测，不宣称解决模型客户端限流 |
| 每调试片段重读/重哈希源码 | 有界内容/哈希 LRU，dev/ino/size/mtime_ns/ctime_ns 失效检测，读前后核验；排除 build/dist/output/outputs，保留 work | 不跳过源码一致性；依赖模块不无条件跨版本复用，稳定后仍走固定 commit 正式执行 |
| 使用体验缺预算与阶段状态 | Workbench 新建任务可设置预算/并发，保留原请求恢复参数；任务与执行详情显示阶段/网络证据 | 不新增轮询风暴；业务输入不持久化进浏览器；阶段展示不是正式通过 |
| 默认工作流持续 debug、压缩后丢续跑清单 | Agent guide 与仓库技能补齐输入前置→代表性 debug→停止/版本检查点→固定 commit 矩阵→只读报告/等待→显式缺失阶段恢复 | 已有全集 coverage 门禁、异步 durable admission 和原安全恢复均保留；未安装仓库技能到用户配置 |

## 验证

全部在临时数据库/临时工作区或回环 HTTP fixture 中进行，没有把工程检查当 hi3d 正式验收。

- Nexus `tools/check_batch_progress.py`：外部4+预留4占满8、同 run 去重、队列实例无丢失/重复、原生连续性、预算、只读快照、等待终态/超时、阶段协议往返、worker异常不计完成。
- Nexus `tools/check_execution_dispatch.py`：真实生产入口的冻结提交、矩阵/范围门禁、HTTP/持久派发合同；`check_execution_contracts.py`：账号租约、用途、混合目标与恢复合同。
- Nexus `tools/check_nexus_record_sync.py`：终态对账、重放/归属/冲突、摘要投影故障、隔离与分页修复；`check_debug_resource_recovery.py`：未知写仍隔离、停止/代际/资源释放证据、幂等恢复、原判定不变。
- Nexus `tools/check_agent_capabilities.py`、工具目录/agent_guide/FastAPI schema 装配检查、`tools/arch_report.py --check`。
- Scout `scripts/check_flow_progress.py`：阶段记录不是判定、阶段超时不覆盖未知写、输入/schema、历史与当前请求等待、只读恢复、隔离阶段拒绝、共同阻塞并发去重、网络脱敏/分页、缓存检测恢复 mtime 的内容更改。
- Scout `scripts/check_debug_lifecycle.py`：会话/片段时钟、历史请求与活动片段隔离、输出隔离、硬超时、取消、保留隔离。
- Scout `scripts/check_api_target.py`：真实独立进程、固定 Git、API 矩阵、回环 HTTP、未知写不重试。Scout 本地 .venv 缺 jsonschema，验证使用 Nexus 已有 site-packages 的 PYTHONPATH，没有安装依赖。
- Scout `scripts/check_web_network.py`：真实 Chromium/CDP 和回环 HTTP、请求/响应、网络故障、恢复与脱敏。原 .venv 所期望的浏览器1148不存在，检查通过 MINO_CHECK_CHROMIUM 使用本机已有 Chromium159.0.8154.6；不是声明原安装组合已可用。
- Workbench `npm run verify`、`npm run build` 通过；`npm run lint` 为0错误、5条既有 hook 警告。
- 两仓 protocol.py 与 Nexus `docs/接口/协议.md` / Scout `docs/PROTOCOL.md` 字节一致；git diff --check。

## 仍需真实业务前置的事项

人像素材与支付环境不是平台代码可以自动修复的缺陷：本次没有改 live/test 支付渠道，也没有替换 hi3d 的素材。生成、建单、支付、生产须分别取得本轮真实断言。生成服务/支付服务吞吐、模型客户端限额与生产流转等待仍由实际环境决定。

新的阶段 API 与前置探针需要业务公共流程采用，源码能力存在不等于旧 hi3d 脚本已经自动完成迁移。没有新增第二套 sweep 执行器；批量执行沿用已有矩阵、准入、账号与记录真源。所有代码仅在工作区落地，运行环境须同步部署后才生效。

## 速度估计

仍沿用复核中的条件估计：同口径取得22商品生成/建单结果与支付/生产阻塞报告，原285.5分钟，优化后首次约30–50分钟（约6–10倍，耗时减少82–89%）；固定脚本、有效素材和账号可复用时约20–35分钟。这里没有运行性能 benchmark，不是已测得的提升。只有后台确实支持2–4有效并发、公共流程已稳定并采用上述 API 时才成立。

完整支付/生产任务没有成功基线；实际付款可先按40–70分钟规划，生产等待另计，不能用更快返回 blocked 冒充完整业务提速。

## 续做：兼容性门禁与交付包

- 新增 `case.flow` v1 运行时声明：phase_budgets / readonly_reconcile / shared_require / debug.wait / record.wait / record.network。注册、心跳与能力指纹使用同一真源。
- 旧 Scout 即使 record_api_version=1，也不能静默忽略显式阶段预算：在业务派发前 blocked，execution_started=no。不带阶段预算仍保留旧合同。
- 旧节点 debug.wait 明确返回不支持，可使用只读 status；原节点网络证据读取不支持返回409，不回放执行。
- 补充工程 fixture：真实派发入口拒绝旧节点阶段预算，未发送业务请求；等待/网络门禁拒绝且不发送请求；Scout 实际声明核验。
- 交付目录 `/Users/changpengcheng/Documents/Codex/hi3d-performance-delivery-20261130`：各仓 HEAD 基线 patch、含新增文件的源码 zip、逐文件 SHA256 与排除清单。新增模块不会因未跟踪而漏包；排除 Scout 原有 `tests/test_web_shared_lane.py` 修改。
- 这是源码审阅包，不是已安装或正式发布的二进制。没有冒用当前版本号发布 dirty build。

### 上线顺序与回滚条件

1. 对照 manifest.base_commit 在独立发布 checkout 用 git apply --check 验证 patch，再应用 patch 并取 zip 中 untracked=true 的新增文件；其余 zip 文件仅作审阅快照，不覆盖未核验 checkout。
2. 分仓提交发布源码，分配正式版本/build_id。Nexus 用现有 prepare_build 与 wheel/container CI；Scout 用 pack_release.py --binary 原生 CI，不能用当前缺 jsonschema/浏览器1148的开发 venv 冒充发布 runtime。Workbench 独立 npm run check:release 和构建，不塞进 Nexus。
3. 先部署可兼容旧 Scout 的 Nexus，再部署 Workbench。新阶段预算仅路由到声明 case.flow 的 Scout；旧节点保持不带新预算的合同。
4. 当前 hi3d debug 正在占用节点：必须先完成或明确停止并确认释放，未知写隔离不能仅凭取消解除。之后才能按固定 build 更新 Scout、核对注册/心跳能力和安装 runtime/browser 指纹；不得直接覆盖运行中的源码或浏览器。
5. hi3d 脚本迁移需要在业务仓无并发写入后完成：使用真实素材/账号前置、公共只读 require、生成/订单/支付/生产分阶段、fresh reconcile 与固定 commit 矩阵。此项尚未实施，不能把平台 API 增加说成业务迁移完成。
6. 回滚分别使用前一 Nexus 发布、Workbench 静态版本与 Scout 固定旧 build。保留新字段、记录和资源隔离，不删除记录数据库，不重提未知写，不通过版本回滚自动恢复业务阶段。

### 当前未完成的外部动作

没有正式发布/安装/重启；没有迁移正在被另一会话修改的业务脚本；没有改支付或素材。发布目标与维护窗口尚未确定，业务素材/支付配置没有可核验输入。需要这些条件后才可完成上线和业务采用；源码交付不能替代它们。

## 正式发布与本机更新回执（2026-11-30）

本节替代上文源码交付阶段的“未正式发布/安装/重启”状态；业务脚本迁移、素材和支付配置仍未实施。

| 组件 | 已发布版本 | 生产源码提交 | 已核验结果 |
| --- | --- | --- | --- |
| Nexus | 0.1.160 | 6924db9f0c1c2225f4d6b6dadec8f1b9ef9209b7 | 发布与腾讯部署工作流46435018803成功；线上health返回ok=true、nexus_version=0.1.160，目录合同无缺口 |
| Workbench | 0.0.87 | dc900df37063487d85a7ff67e0b0ae7406ca5b3a | 独立发布与部署46435206757成功；线上BUILD.json版本和源码提交匹配 |
| Scout | 0.1.184 | d1f22422f4c992d2088e398fa32f279a1976af67 | 三平台原生构建46436853607成功，晋级46437806079与分发同步46437993310成功；固定build_id=0.1.184-d1f22422f4c9 |
| Mino技能 | 0.1.38 | 31fcf7e17675c8e56a784a26104c627713523932 | main与v0.1.38已推送；Codex、Cursor、Claude安装版本与发布源码核对一致 |

- 四仓生产改动已推送main。Nexus额外运维提交d09347e只增加无凭据的镜像拉取诊断，不改变本次生产镜像源码。部署完成前未将镜像构建成功冒充部署成功。
- 获授权向另一hi3d会话发送暂停配合消息；正常收尾后确认节点空闲、租约释放且无隔离，再执行本机Scout更新。业务测试未自动恢复。
- 本机节点e22615fbbb917111更新操作hi3d-performance-20261130-184成功；安装运行版本0.1.184、固定build匹配、dirty=false、source_unchanged=true、process_stale=false。Nexus部署后再核验connected=true、registered=true、plugins_ready=true。
- 更新前后本机config.json哈希一致；旧安装保留供回滚。安装后的冻结runtime执行worker-check通过，update-check确认无可用更新。未用开发虚拟环境替代正式运行包。
- Windows内容缓存改为每次新鲜读取，避免把创建时间当POSIX变更时钟；修复冻结运行检查的浮点截止时间断言，未放宽生产OTP截止时间。最终源码CI与三平台冻结构建通过。
- Scout既有tests/test_web_shared_lane.py修改按用户意愿保留，未提交、未运行，不属于生产代码遗漏。
- 技能更新需新会话加载；本次未运行hi3d业务E2E、实际付款或性能benchmark，30–50分钟/约6–10倍仍为附带业务采用与有效并发前提的估计。
