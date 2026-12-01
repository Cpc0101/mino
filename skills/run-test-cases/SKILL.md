---
name: run-test-cases
description: 通过 Nexus 运行已写好的用例，读取执行 Scout 的记录和证据并汇报。用于跑用例、跟进任务或分析失败，区分接单、执行、断言和证据暂不可用。
---

任务包含遍历、环境差异或全量验收时，先读[分项计划与单次全量交付](../mino/references/testing-plan.md)。新计划模式的范围、续接和回执展示按该契约；旧服务不冒充已支持。

必须遵守[交付和脚本发布闭环](../mino/references/delivery-and-git.md)。每批编辑后检查、选择性 commit、push 并核对远端完整 SHA；没有正式断言只交付阶段结果，不用未来计划结束。

# 执行用例并汇报

用户明确“用例已经写完、只执行并回写”时，复用原任务/工作流的锁定来源、用例全集及脚本版本，先核对应用、端、环境，直接准备 → 正式执行 → 回写。不要重读需求、重新 init 或进入需求分析；缺少原工作流/版本绑定时说明具体缺口，不擅自扩展为分析或编写任务。 客户端提供 session_id 时，用 `install_codex_guard.py --activate-session <session_id> --profile execute-only` 把该会话的 PreToolUse guard 切到执行模式，从机制上拒绝重读来源、重新 init 和重进分析/编写；缺 session_id 时只靠行为路由，并如实说明未启用硬拦截。

## 执行准备 ≠ 理解需求

execute-only（用例已锁定、只需执行并回写）先读一份有界回执：`agent_workflow_get(workflow_id=<原 ID>, section="execution", environment=<已选环境>, app_id=<已选应用>, limit=5)`。用户要求从表尾逐条执行时加 `case_order="source_desc"`；从表头用 `source_asc`。用户指定飞书目标表时传 `expected_sheet_id`，知道 spreadsheet token 也一并传 `expected_spreadsheet_token`；源码只锁了 CSV 或其他表则报错，不能借用其行序/行号写回。保留同一查询，下次压缩或续接时直接复用，不重复跑预检、查 guide、扫仓库、读旧 CSV、重建行号映射。

- 以回执 `next_action` 为准：`run_formal` 用返回的单条 ID、目标和固定 revision；`run_full_manifest` 用原计划分项的完整配方。两者都传返回的 `client_request_id`；派发回执丢失时先查原工作流，有原正式 task ID 就等待它，否则只可用原 ID 和原参数进行有界幂等恢复。严格串行只派首条，不用普通 coverage 的头部待办替代。
- 需要首条的判定口径或项目事实时，用同一查询参数请求 `section="work_package"`。锁定原文、验证计划、已审核且适用的项目记忆、历史导航和当前账号库存的证明力度不同。账号库存不证明当前角色或登录，历史入口不证明当前环境可达；可复用数据或能力不等于完整脚本。缺上下文不重读全量需求，也不扩大 execute-only 范围。
- `blocked` 原样说明用例、原因码和需要补的绑定或前置，不能把人工用例当成自动化脚本，不能推断脚本 SHA、猜表行或改范围。目标/表位置无法核实时不要试跑；封存的多用例计划不能硬拆为逐条。独立调度也不能绕过用户明确的严格顺序。
- 只对 `writeback_candidates` 中已判定的用例调用 `case_sheet_writeback`（带原 `agent_task_id`、锁定 workflow/用例/目标及明确的结果列和表头；优先用候选里的锁定列绑定，缺失时不猜；失败备注描述正式发生的差异）。Nexus 核对当前编号、表头和结果格，持久登记后写入并回读值与颜色；只有 `confirmed` 才是交付成功。已确认则跳过。未知或超时用 `case_sheet_reconcile`；没有回写 ID 先按原 workflow/用例列出回执，再带原 ID 只读核对。严格逐条且要求回写时，先确认当前已判定条目的回写再派下一条；无法确认则带回执报告该条未回写。无候选、未判定、缺前置、技术失败都不着色；不要用 CLI 手工拼写入，也不要重放未知写。
- 探查必须有本条待证事实；初查加一次有新线索的复核仍无结果就记录已查路径、缺口和解除条件。不能换关键词/猜 URL 扫路由，或反复查 help。旧服务若不支持有界回执，应清楚报告；不能回退为无边界搜索。

准备阶段对外上报的 `phase` 必须在已声明的活动集合内（如 `preparation` / `verification`）。**禁止**在 execute-only 中创建或重开 workflow、执行 `agent_workflow_init`、产生 `analysis` / `case_design` / `authoring` 活动，或上报 `phase=analysis`/「理解需求」。缺原工作流、锁定来源或脚本版本绑定时，报告具体缺口（缺哪个 ID/字段），不要用“重新理解需求”兜底，也不要静默扩成分析或编写任务。

建单示例（顺序与依赖按本次实际范围）：

```text
agent_task_start(
  task_id="hi3d-cn-web-teamspace-regress-20261201",
  title="Hi3D 国内 Web 用例逐条执行",
  project_id="<project>", scope="按锁定用例逐条执行并回写",
  environment="test", intent="execute_only",
  activity_plan=["preparation", "verification", "report"])
```

`intent="execute_only"` 是服务端硬门禁：`activity_plan` 含 `analysis`/`case_design`/`authoring` 会被拒绝，后续 `agent_task_event` 也不能上报这些 phase。存量任务首次以该 intent 重登记时，看板会把旧计划里的设计阶段过滤掉，只展示真实执行组合。

需求确实变了（原文、用例或预期发生实际变化）才允许进入分析/增量编写；判据是来源快照哈希或 `expected_units` 变化，不是用户的措辞。需求未变时必须复用既有来源、用例全集和脚本版本直接执行。

API、数据矩阵、Agent 页面资产、Allure 与缺陷回写见[测试扩展接口](../mino/references/testing-extensions.md)，仅使用执行节点已具备的能力。

发现遗漏、共享阻塞、异步等待或人工纠正时读[人工纠正后的执行复核](../mino/references/feedback-driven-review.md)。

测试任务先读[测试质量、缺口求助与逐条回执](../mino/references/execution-discipline.md)：缺口立即查证或问人，不编账号、不改原文预期；正式终态逐条在可见对话回执，调试/准备不计正式通过。

**触发与读结果用 MCP；本机 Scout 运维用 CLI。** Nexus 管任务索引、设备/账号租约和状态投影；Scout 拉仓、独立执行并保存完整记录。Workbench 从 Nexus 取列表，经 Nexus 转发读取原执行 Scout 的详情。正式执行的 Git 副本、输出和证据保存在执行工作区的 task_id 目录下，不删除为临时副本；各 attempt 的 source/output 独立。旧记录继续可读。

认证、登录/OTP 排障、续接或租约冲突先读 [会话、认证与验证码闭环](../write-test-cases/references/session-authentication.md)。正式 run 不继承 debug context；显式 `account_id` 仅约束租号，不能替代本次认证。

本技能负责固定版本的正式执行。本机编写与保留现场的调试使用 write-test-cases 的 `debug_case` 流程。远端 Scout 只执行正式用例；执行输出目录以 `session_record` 返回的路径为准，不在编写工作区堆放运行数据。

执行 Mino 任务时，被测 UI 只经 MCP `case_run` → Scout 操作和取证。不得用 Computer Use、浏览器控制、Playwright、adb、Appium、WDA 或其他桌面自动化工具替代 Scout，也不得先手动点一遍再声称已由 Scout 验证。

开跑前用一两句话告诉用户：将跑哪些用例、哪台设备、哪个环境。

## 资源闭环

缺少测试资源、保存生成文件或恢复依赖用例时，必须遵循 [测试资产与主动准备](../mino/references/test-assets.md)。准备成功不替代正式验证；不要把“当前账号没有”直接收敛成任务结束。

### 准入结果必须结构化，禁止空转

派单前/派单被拒时，把服务端返回的准入字段原样拆开报告，不自行归因，也不反复重试期待状态自己变好：

- 冲突对象：`blocking_code`、`busy_task_id`、被隔离/被占用的 **具体资源键**（lane、`run_id`、sn），不要把它扩大成“整个节点不可用”；
- 容量：Web lane 的 `total`/`free` 与是否 `web_parallel_full`；设备用 `executable`；
- 是否可重试：`retryable` 及需要等待的条件（谁释放、哪条 lane 空闲、哪个 run 结束）；
- 拒绝 vs 排队：明确这次是**准入被拒**还是**已排队**，不要把拒绝写成“正在执行”。

同一 `blocking_code` + 同一资源键没有变化时，**禁止**重复 `case_run`/`admission`/`recheck`/`recovery`；读一次最新状态即可。资源确实不足或仍被隔离时立即以 `blocked` 结束本轮并给出上面的结构化字段与下一步条件，不空转。

**隔离/占用按资源粒度判断**：某个 lane、某个 run 或某台物理设备被隔离/占用，不代表同一 Scout 节点上的其他独立 lane、其他任务或其他设备不可执行。资源够用就必须允许并发执行多个任务；不得因为“一个节点只跑一个任务”而误挡。

run 结果未知（`execution_started=unknown`）时保持写停止，只读核验，不做无变化的循环恢复；恢复请求按稳定 `request_id` 幂等重试，有界退避，超过上限即报 blocked 并保留隔离与证据。

## 全集范围门禁（开跑前）

用户说“继续测试”“跑所有用例”或“验收这个需求”时，执行范围仍是需求原文的全部用例，不是当前 `tests/` 目录里已经有的脚本。已有锁定工作流时，开跑前读取原 workflow 的 `expected_units` 与 `coverage` 并复用原文快照，不重读需求或重新初始化；仅新建工作流时从飞书 CLI 或其他原文来源机器读取完整用例 ID 后初始化；不得用 `case_list`、当前目录文件数或设备能跑通的子集反推需求全集。

`case_run` 的 `script_targets[].case_ids=[]` 只表示执行 `tests/<需求ID>/` 下当前已有的全部脚本，不表示原文 `expected_units` 已全部实现。执行前要把这批脚本的 ID 与 `coverage.missing` / `coverage.verification_missing` 对账：

- `missing` 非空时，不能把“现有脚本全部通过”写成“需求全部通过”或“需求现有用例全部通过”；必须写成“当前已实现 X/Y，剩余 ID ...”。
- 用户要求全集但脚本不齐时，报告缺失 ID 和覆盖缺口；仅用户要求补齐脚本时转 write-test-cases 补齐后执行。只执行已有脚本时不得擅自扩展为编写任务，也不得报告全集通过。
- 如果用户明确只要求回归当前已有脚本，应在开跑前说明这是当前脚本子集，不能暗示原文全集已完成。
- 每条用例执行后读取真实 Scout 结果；只有有 `task_id` 和断言证据的 verification 才能计为 `formal_verified`，接单、动作完成或静态检查通过都不算。

正式 `case_run` 带 `script_targets` 时必须传 `workflow_id`，并保证 `project_id` 与本工作流一致；Nexus 会拒绝没有绑定成功 `case_source_read` 收据、范围未锁定、来源未验证或用例不在 `expected_units` 内的请求。401/400 `formal_run_requires_workflow_binding` 一类错误不是环境问题，先补 `agent_workflow_init` 再跑，不绕过门禁。

原文锁定时同时声明完整 target_matrix；每批完成 5–10 条后重新读取 `agent_workflow_get.coverage`，按 `next_actions` 的 stage/action 继续；`next_units` 只是前十项 ID，不能把修复/准备项当正式派单清单。blocked/failed/deferred 不能关闭任务。真实外部依赖用 agent_workflow_dependency 保存，可交付 final=false 阶段缺口，但不能宣称全集执行完成；继续独立条目。只有 `testing_closed=true` 才能声明全部目标完整判定，`all_verified=true` 才能声明全部正式通过。`coverage.complete` 只是脚本实现阶段的兼容别名，不能证明正式测试已完成。

## 可选业务基线绑定

已发布业务基线时先 `quality_baseline_get`，分页核对 case revision、target 和 script_commit。`case_run` 额外传 quality_baseline_id，可传同一基线的 quality_context_id；它们不替代 workflow_id、原文全集锁定或真实断言。服务端核对应用/平台/环境/渠道、完整脚本 SHA 和当前用例内容；变更后须发布新基线，不能沿用旧 ID 伪造一致性。

build_verification=not_verified 表示被测构建只记录了预期值，尚未核验实际安装版本；基线哈希、文档完整和规则关联均不证明实际业务通过。旧项目不传这两个字段继续走现有执行路径。

## 1. 执行

0. **确认执行节点**：先区分当前机与所选设备所属 Scout。本机 Scout 用 `mino-scout status` / `probe` 核验；远端节点以 Nexus 返回的节点/设备事实为准，不用当前机 CLI 状态推断远端。新记录流程需要执行 Scout 支持 `record_api_version=1`，缺能力时按节点升级流程处理。
1. **应用清单（MCP）**：`repo_apps_get(project_id)`；应用不在清单或 `revision` 落后刚 push 的提交 → `repo-config` §3。无 `repo_url` → `onboarding` 门禁 4 绑仓（`project_script_repo_set`），不要新建无关远程仓。  
2. 选设备：调 `device_list`（带 `app_id`、`env_profile`，用例指定了渠道就带 `env_surface`），拿到**当前账号名下**的设备实时列表，不要复用旧结果。看这几个字段：

   | 字段 | 含义 |
   |---|---|
   | `status` | `online` / `offline` |
   | `executable` | `true` 才是现在能立即用；以它为准 |
   | `busy_task_id` | 非空表示被这个任务占用，空串表示空闲 |
   | `blocking_code` / `blocked_reason` | 不能用的原因，如 `busy`、`node_offline`、`channel_offline`、`app_incompatible`、`capability_missing`、`not_owned`、`unclaimed` |
   | `platform` / `model` / `node_name` | 用来和用例要求的平台匹配、向用户说明 |

   规则：只选 `executable=true` 且平台和用例一致的设备；有多台就列给用户或按用户指定的选；web 设备不会被独占：Web 容量以当前服务返回的 lane 总数/空闲数和 executable/blocking_code 为准，不硬编码 4 个槽位，也不把 busy_task_id 为空当作一定可派；`web_parallel_full` 表示当前容量已满；全部 `busy` 就告诉用户谁占着（`busy_task_id`），**不要抢占、不要硬跑**；设备被隔离（`isolation`）时先按 §2 的隔离流程处理。设备是否空闲只由 Nexus 给出，Scout 不会替你判断。
3. **先装齐这次要用的渠道程序，再开跑（MCP）。** `scout_list` 找 `node_id`，`plugin_status(node_id)`。只补本次平台缺的：

   | 这次要跑 | 缺了才装 | 调用 |
   |---|---|---|
   | Web | Chromium | `node_channel_program(node_id, tool_id=chromium, action=install)` |
   | iOS | Appium | `node_channel_program(node_id, tool_id=appium, action=install)` |
   | Android 需要键盘输入 | ADB Keyboard | `node_channel_program(node_id, tool_id=adb.keyboard, action=install)` |

   `operation_id` 自定并记住；装完再用 `plugin_status` 确认。没装完不要 `case_run`。不要安装未列出的插件。
4. `case_run` 传 `script_targets`。`case_list` / `requirement_list` 只返回需求元数据与链接；脚本在 `tests/<需求ID>/<用例ID>.py`。`case_ids=[]` 只代表该目录下现有脚本全集，执行“所有用例”前必须先按上面的 coverage 门禁确认没有原文缺项。

   ```text
   case_run(
     app_id, sn, revision=<已 push 的 sha>,
     script_targets=[{requirement_id, case_ids}]
   )
   ```

   `case_ids` 为空表示该需求目录下全部脚本。未登记需求先 `requirement_save`。Nexus 不拉仓；Scout 用本机 git 凭据拉。
5. 记录返回的 task_id、case/session/attempt 与原执行 node_id，优先 `task_snapshot` 读取有界快照，再用 `task_wait(after_version=version, timeout_sec=20)` 等待进度变化。工具尚不可用时才退回只读 `task_get`（间隔 ≥5s），不以 shell sleep 替代。Scout 接单 `accepted`、Nexus queued/running 都不是测试通过。同一 attempt 重复投递不执行第二次；修改脚本后的受控重跑是新 attempt，不能覆盖前次证据。
6. 证据用 `session_events`，按返回的 `next_seq` 继续读取，不能只看第一页。截图用 `session_screenshot`；大节点树/原文快照可能在 JSON artifact 中，使用 `session_artifact` 按 offset/length 分段读取并核对 MIME、长度、哈希。RPC `record.*` 是 Nexus 与 Scout 之间的内部契约，不假设它们是已安装的 MCP 工具。

| `task_get.status` | 动作 |
|---|---|
| `queued` | 用原 version 等待变化；不重复 `case_run` |
| `running` | 可读事件；不打断、不改脚本 |
| `pass` | 汇报通过 |
| `fail` | 先看回执 `disposition`，再按归属处理；不要把所有失败都重跑 |
| `blocked` | 区分缺信息、无有效断言、节点断线或资源隔离；依据 reason_code 处理 |
| `cancelled` | 报告取消；不擅自重跑 |

任务级只有这几种状态。Scout 的 `declined` / `skipped` 在任务级聚合为 `fail`，区分在 `cases[].status`：

| `cases[].status` | 怎么说 |
|---|---|
| `declined` | “Scout 拒绝执行”，附 `reason_code`；不说环境故障 |
| `skipped` | “未执行”，说明前置条件 |
| `fail` | 失败，给失败的 do/check 标题 |
| `blocked` | 阻塞，说明等人还是等资源 |

禁止并发对同一 `case_id + sn` 重复运行、因 ACK 丢失创建新任务、或看到 fail 就盲目重跑。先读证据；脚本修复后在已授权范围内创建新 attempt，并说明改动及恢复到的前置。

取消请求只是 `cancel_requested`；等执行进程确实停止才报告 cancelled。即使 cancelled，`resource_isolated=true` / `execution_started=unknown` 仍表示最后写入结果需要核验。

## 2. 读结果

- `task_get`：`status`、`cases[]`、`pass_rate`、`resource_isolated`；
- `session_record`：实时摘要及封存的 `test_report`。内容分析直接读摘要与事件，不要求打开 Workbench 或截图报告页面；页面截图只用于排版验收。截图证据仅在原文需要视觉验证或现有结构化证据不足时按需读取。
- `session_events`：新记录返回 items（seq/ts/type/payload）、next_seq、high_watermark、has_more、sealed。`node/enter` / `node/leave` 对应作用域；动作有 `tool/call` / `tool/result`；有效断言是 `assertion/result`。按 source_ref/source_hash/step_id/observation_id 关联原文和证据，截图用 artifact_id。字段以实际返回为准，保留旧会话兼容。
- `run/snapshot` 保存本次从 `CASE_SOURCE` 指定位置读取的原文快照（兼容旧 YAML）、配置的脱敏快照与文件哈希。归因使用本次 snapshot，不拿后来修改的仓库内容替代历史原文。
- 执行 Scout 离线时，Nexus 可能仍显示最后同步结论；详情返回暂不可用。明确说明原节点和最后同步时间，不把空响应当作“没有错误”，不把离线当作测试失败，也不改用另一节点的记录。

需要特别处理的 `reason_code`：

| `reason_code` | 怎么办 |
|---|---|
| `locator_missing` / `control_unknown` | 改 `pages/<APP_KEY>/*.yaml`；脚本问题，不是产品缺陷 |
| `method_unknown` | 方法名写错，报错里有最相近的名字；改脚本 |
| `config_missing` | 脚本仓库的 `config.yaml` 缺这个应用或这个环境，见 `repo-config` |
| `app_not_in_repo_config` | Nexus 里没有同步这个应用，见 `repo-config` §3 |
| `otp_requires_human` | 账号无自带码，且 Nexus 项目环境配置没有可用的 fixed/Gmail 策略；先检查 `resource_env_get`，由 `resource_env_set` 修正策略后重跑，不要把验证码策略写进脚本仓 |
| `vlm_failed` | 视觉判定未通过，看 `script/note` 和截图，再判断是产品问题还是判定词问题 |
| `revision_missing` | Scout 在仓库里取不到这个提交：确认已 push；不要回退到分支最新 |
| `repo_unavailable` | 设备所在电脑拉不到仓库：本机没有 git，或没有该仓库的 git 凭据；让用户处理那台电脑 |
| `script_missing` / `script_ambiguous` | 仓库里找不到或有多份 `tests/**/<case_id>.py` |
| `assertion_missing` / `check_empty` | 记录存在，但没有完成有效预期验证；补注册断言，探路采集不得计入通过 |
| `source_read_failed` | 核对 CASE_SOURCE 的飞书链接、工作表、范围、稳定用例 ID、列位置及原执行 Scout 的飞书授权；不得退回历史原文冒充本次读取成功 |
| `source_coverage_missing` | 对照 snapshot.source_ref 补缺失实现；不删除原文预期消除错误 |
| `node_disconnected` / `scout_restarted` / `worker_interrupted` | 读取最后持久记录，确认执行边界；不自动重放 |
| `record_not_found` / `evidence_temporarily_unavailable` | 区分记录不存在与原 Scout 离线；不输出通过结论 |
| `write_outcome_unknown` | 保持隔离，先获取可确认的停止与设备状态证据 |

回执里的 `disposition` 决定下一步，不再把根因一律留成未确认：

| `disposition` | Agent 怎么做 |
|---|---|
| `script_repair` | 只改定位或脚本，静态检查后 push，用新的正式 `case_run` 只跑这些 `case_id`。不改原文预期，也不把它写成产品缺陷 |
| `bug` | 需求或设计稿要求的文案、要求的界面位置，或实际功能错误。保持失败，不改用例来掩盖。用 `agent_workflow_finding` 保存编辑中的草稿，外部自动回写由 Scout 按本账号已启用的 Jira/Meego 配置和封存失败证据处理，Agent 不另行重复建单 |
| `accepted_difference` | Agent 编写的用例和实际界面有小差异，且不是被要求的文案或位置。告诉用户差异，改用例和脚本，完成 authoring 后再正式跑这几条 |
| `product_mismatch` | 尚未分成 bug 或可接受差异。先看原文和设计稿是否要求了文案或位置，再改记为上面两类，不要直接停成产品缺陷 |
| `source_repair` | 按 `source_ref` 把操作和预期对齐。页面打开、登录通过不能充当另一条业务预期 |
| `precondition` | 能在界面里建立的，`agent_workflow_finish` 传 `disposition=precondition_creatable`，走准备任务；准备完成后再正式跑这几条。原文要的是历史样本时传 `precondition_historical` 并向用户求助，不能现造 |
| `build_mismatch` | 本次 `tested_build` 与 `case_run.expected_build` 不一致，或还没读到版本。有本地安装包就 `app.install` 后再 `version()`；没有包路径就求助。不要写成产品失败 |
| `excluded` | 核对为什么没执行。缺前置不要记成跳过 |
| `unconfirmed` | 先读封存记录里的 `test_report.attribution` 和断言。没有新事实不重跑 |
| `verified` | 封存证据有效，继续下一条 |

需求指定了构建时，`case_run` 传 `expected_build`。正式脚本在业务断言前调用 `app.version()`。用例输入里有 `package_path` 或 https 的 `package_url` 且当前版本不符时，`version()` 会安装这个包再读一次版本。没有安装包时仍收成 `build_mismatch`。Scout 写入 `tested_build`，并在与 `expected_build` 不一致或未读取时把这次执行收成 `build_mismatch`，不保留原先的通过。渠道不支持读版本时不能补写版本号。

`app.expect_text(strict=True)` 精确匹配，不启用容错；严格逐字/格式要求不能记可接受差异。只有非 strict 的空白/大小写差异可记录待复核差异；价格、正负号、小数点、百分号和不同词不得折掉，也不用子串或同义词放宽。可接受差异仍不计完整正式通过。

界面外的预期在对应 `source_ref` 的 `check` 里调用 `case.nexus.fact(case.nexus.observed(result, path="..."), expected)`。真实字段缺失或 `None` 是历史或界面外事实不足（`precondition_historical`），不是产品失败，也不能现造。不要用 `on_page` 代替这条事实。

工作流读取时会按回执写入 `observed_dispositions`，并给构建不符、历史样本和可接受差异各放一条编辑中的草稿。`product_mismatch` 本身不是外部建单证据；Scout 仅对已封存、正式用途且有绑定观察的业务失败按启用配置自动回写。正式回执出来后仍用同一 `workflow_id` 对这条用例 `agent_workflow_finish`，`stage=verification`，带上 Scout 的 `task_id` 和回执里的 `disposition`。`precondition` 要分成 `precondition_creatable` 或 `precondition_historical`。之后按 `coverage.next_actions` 分阶段处理：repair_script/repair_source、prepare_data/prepare_build、request_historical_sample、review_difference、run_formal。`script_repair` 和 `accepted_difference` 先改脚本或用例并完成一轮 authoring，才会出现在 `script_rerun` 和 `next_units`。`bug`、`precondition_historical`、`build_mismatch` 不要再放进 `case_run`。缺陷草稿用 `agent_workflow_finding` 保持 editing，把步骤、对应用例、预期、实际和截图证据写全，并在对话里原样给用户看；外部回写读取 `task_defects_status` 的原节点回执；Agent 不另行重复建单，未知回执只能只读恢复。需求或设计稿要求的文案和界面位置记 `strict=true` 且 `kind=bug`。

需求可以结束的条件是 `coverage.testing_closed=true`。`all_verified=true` 仍表示全部正式通过。`testing_closed` 且未全部通过时逐项报告实际产品差异。待改脚本、可准备前置、历史样本、构建不符、未执行或断言未完成都会保持任务未完成；失败后未执行的其余预期先复核，不盲目整例重跑。未完成只能阶段报告 final=false；testing_closed=true 才允许 final=true。服务端自动生成「通过」「可接受差异」「缺陷草稿」「仍未测」四段，closeout 仅是可选审核附注，不能写 PASS/FAIL 数量，也不能问用户接着做哪块。

其余按返回的 `summary` 原样转述。脚本问题改完要回到 `write-test-cases` 和 `check-test-cases`，重新 push 再跑。

### 隔离

`resource_isolated=true` 时保留隔离。取消受理、任务终态、节点重启、租约到期均不代表资源自动可用；后台恢复也必须取得原 Scout 的停止证据，不能建议等待 TTL 后硬跑或抢占。

- 先读取任务及 `task_write_safety`（以实际 MCP 工具名/返回为准）。只有用户要求恢复该任务资源时，才对本人已结束的 Web 任务调用 `task_resource_reconcile`；由原 Scout 核验执行停止与浏览器关闭，Nexus 按记录版本和租约代次原子释放资源及账号。
- `stop_evidence_required` 保留隔离并补停止证据；`evidence_temporarily_unavailable` 恢复原 Scout 连接后再核验；`resource_resolution_conflict` 重新读取当前版本；`resource_baseline_required` 走基线核验，不能把非 Web 任务送入 Web 释放接口。历史写结果未知时，仅在服务明确提供复核能力且用户明确要求恢复资源后调用 `task_write_safety_baseline`，不重放原写动作。
- 如实展示返回的 `reason_code`、`message`、`reason_detail` 和 HTTP 状态。请求成功、一次截图或 `resource_isolated=false` 不单独证明账号租约已经释放；应核对 `isolation_exit.committed=true` 及释放清单，再读取最新资源状态。响应缺少退出回执、请求失败或结果未知时，报告释放尚未确认，不自动重发或改请求 ID 绕过。

恢复动作不改变历史断言结论，也不证明业务复位或允许复跑；未确认释放时明确报告仍按隔离处理。

## 3. 在对话里怎么汇报

用例表的「预期结果」「状态」和证据备注都不是需求。备注写「需求为 Best Sellers」只说明用例格里有这几个词。先读需求或设计稿正文；正文没有逐字要求时，不能把这句备注当成需求。

未经原文强制的非 strict 空白/大小写差异不能直接记产品缺陷；strict 的逐字/格式要求必须按原文失败保留。界面是 Bestsellers、用例或表格写成 Best Sellers、表格状态是 FAIL，都改记可接受差异并改用例。不要写进 FAIL 清单，不要问用户要不要接着测。服务端会拒绝把这种差异存成 `bug`。

只有需求或设计稿正文里的词和界面不同、正文要求的位置不对，或功能本身错误，才记 `bug`。调用 `agent_workflow_finding` 写成编辑中的草稿，不向外部提交。

对话里的测试结论只使用这一段，不要先给 PASS/FAIL 数量，也不要让用户选「补未验证 / 配数据 / 封存」：

```text
通过：……
可接受差异：用例 ID · 用例写了什么 · 实际是什么 · 为何允许 · 已改用例
缺陷草稿（编辑中，未提交）：标题 · 用例 ID · 步骤 · 预期 · 实际 · 截图证据
仍未测：用例 ID · 原因
```

`task_get.statistics` 只作为上面四类的附注：执行次数、阻塞和未执行可以列在「仍未测」，不能另做一张通过/失败统计当结论。`test_report` 里的 suspected_product 只是待分类观察。断言总数不是通过用例数。

具体问题逐项写「原文引用与要求 → 实际执行的判定 → 实际观察 → 判定与归因依据 → 证据」。`source_ref` 相同但判定内容不符时标为映射问题，不能把登录通过算作模板等业务预期通过；不调用模型给错误映射补一个肯定结论。单列自动化问题、环境阻塞、原文差异、未验证项。定位、等待、模型请求和编写修复只放诊断，不混入业务问题。带上阶段、环境、原执行 Scout、revision 和 attempt；编写探路不计作正式回归。优先使用服务返回的 Workbench report_url，不猜链接。

模型消耗分别汇报 LLM/VLM 次数、模型耗时和服务返回的 token；缺用量标明未报告。只有完整记录或封存索引才能统计完整范围，读取一页事件只能说明当前已读取部分。

规则：

- 使用封存的 `test_report` 给本次摘要结论；证据离线时说明保留的是索引，不能宣称已重新读取完整证据；部分事件不代表完整范围；
- 不把 `blocked` 说成 `failed`，不把 `declined` 说成环境故障；
- 归因是你的判断，说明依据，不确定就说不确定。

## 数据缺口与阶段收敛

多轮调试使用 [Agent 进度与预算](../mino/references/workflow-ledger.md) 的 Nexus MCP 记录：每轮先 agent_workflow_start、结束后 agent_workflow_finish，allowed=false 时按具体原因收敛；普通 task_get 轮询不算新调查。agent_workflow_get 分列分析、脚本、准备和验证，不能拿 Agent 阶段状态替代 Scout 的测试断言。

缺数据后由 Agent 使用账号数据记忆和当前 Scout 观察选择复用、构造或替代；缺标签/记忆不证明缺数据，不反复申请账号等待匹配。脚本只返回具体缺口并执行明确操作，不在 flows 内自动补数。未知创建结果先查询同一任务；没有新观察不重跑相同阻塞。继续推进独立用例，并分别报告分析、脚本、数据准备及正式验证的完成度。

正式统计只汇总 verification/regression；authoring 探针的执行失败和主动结束保留为诊断。引用明确 task_id/session_id/attempt_id/revision、原文预期结果及记录起止时间；重跑结果不覆盖历史 attempt，不按自由文本或“最新”称呼拼接不同任务。


数据准备闭环（只由 Agent 决策）：

1. 调用 `resource_account_select`，传 `project_id/env/app_id/data_requirements`；无记忆匹配仍返回候选。按登录身份与环境选账号，资产记录只作线索，不做库存盘点。
2. `case_run.case_inputs` 按用例 ID 或脚本路径传 `account_id`、模型等业务对象。脚本 `case.data.require` 缺输入返回 `data_missing`；从 `task_get.cases[].data_missing` 读取具体缺口。
3. 依据本次观察和授权选择明确准备脚本。通过 `case_run` 新建任务，`source_context={parent_task_id:原任务, purpose:"prepare", data_need:描述}`，`case_inputs` 固定相同账号。Nexus 不决定造数动作。
4. 读取准备任务 `cases[].data_outputs`，核对对象引用和账号、实际操作及断言。未通过也可能保留已产生对象，不能仅看输出就声称准备通过；写入结果未知先查同一 attempt。
5. 调用 `resource_account_data_save` 保存已确认对象，`source_task_id` 指向准备任务。使用新 `client_request_id` 再跑原用例，`purpose:"resume"` 指向原任务，传相同 `account_id` 和对象。续跑从脚本起点执行，不恢复旧 UI 句柄，也不覆盖原任务结论。
6. 每轮明确准备目标与预算；同一缺口且无新证据不重复申请或整例重跑。可据新证据调整明确操作，预算耗尽则交付具体缺口及下一步，推进独立用例。准备任务不进入正式通过/失败统计，原用例仍须真实断言和原文覆盖。

## 统计与报告一致性

`statistics.formal/authoring/preparation/unclassified` 分列，正式通过率只取 formal.pass_rate；无有效判定为 null，不写 0% 或 100%。拒绝、阻塞、跳过、取消、未核验分别列出；completed 是已结束，executed 才是有事实证明的脚本执行。execution_started=no 只说明未确认设备写动作，不能因此称整条脚本未执行。

用例执行次数、statistics.expectations 原文预期数、statistics.assertions 全部断言数、auxiliary_assertions 辅助断言数不能互相替换。检查 cases_reported/cases_missing，摘要不完整时说明缺失范围。申请范围 requested_total、已选执行 total 和原文用例总数单独表述。

每个结论绑定同一 task/session/attempt、revision、source_hash 和记录时间。准备与续跑分别列任务，不合并成原任务通过；历史局部预期单列 task/账号/版本，不能写进“本次已通过”。为过程描述明确指定任务，禁止把较早生成过程称作最新探针过程。

时间使用 statistics.timing 中的带时区记录，缺失写未提供。submitted_at 是提交时间，执行时间来自实际记录，状态同步时间不能当开始/结束。报告生成时间与执行时间分列；“最新”依据实际记录时间和任务身份，不从任务 ID、文件更新时间或当前 HEAD 推测。使用 result_status 判断正式结果，纯准备或探针 done 只表示该任务结束。


## 可复用知识收尾

同一任务的具体失败原因、人工纠正、数据准备方法或确认决策值得复用时，按 [retain-test-knowledge](../retain-test-knowledge/SKILL.md) 提出带来源和适用范围的候选。索引引用不冒充完整证据；未经审核的候选不进权威规则。结果回写不改预期原文，重跑不覆盖旧 attempt，旧基线与历史 Sheet 不改写。

## 冻结回执与多目标核验

派单时冻结同一批完整 SHA，不逐例解析漂移分支。原文变动重新读取并创建对应新 workflow；输入/环境/目标变动需要新准入。首次派单可为整个全集确定默认目标；跨应用/多环境/多构建必须在初始化传完整 target_matrix。每例仅从同 owner/project/workflow/source_read/hash、登记 admission、目标、提交与输入的最新回执归约，不借历史其他任务的 PASS 补本次缺口。新准入立即重开旧通过；同例不同目标须全部有证据。

核对 `case_body_started`、`execution_evidence.admission`、原文 atom_counts、关键知识 required_refs/used_refs、contract_hash/source_text_hash 和实测构建。分别报告 implemented、executed、fully_judged、formal_verified；worker 启动、debug、准备、accepted 或截图出现都不证明正式用例已执行/通过。旧脚本报告缺新契约不升级为新门禁已验收。引用已使用的知识只证明结构化绑定，不证明自然语言语义已全部正确理解。


## 长耗时矩阵执行

- 输入素材类型、有效期和哈希在矩阵中固定，先 `case.flow.validate_inputs(schema)`；结构校验不证明素材确实满足业务要求，还须真实探针。
- 共同前置用 `case.flow.require(name, probe, shared=True)`；同任务/目标/账号/源码范围只缓存失败，成功仍回读。阻塞结果不贡献正式通过。
- 一个代表性调试路径稳定后，关闭debug并取得停止/版本检查点，固定完整commit，用现有case_matrix正式执行；Web先2–4路，不另造商品执行器。
- `run_wall_budget_sec` 是全任务SLA；`case_wall_budget_sec` 是单例上限；`phase_budgets` 在 `case.flow.phase` 内启用。0总预算按实际保留lane估算，未知时按1路，短预算导致blocked，不缩小覆盖。
- 阶段检查点绑定本轮task/attempt/输入/脚本/账号。完成必须传本次观察 `phase.complete(outputs={...}, evidence=signal)`，阶段完成不代替正式断言。续跑明确 `source_context={parent_task_id,purpose:"resume"}`；`phase.reconcile(probe,expected=...)` 先回读历史对象，仅核验后复用ID，绝不自动回放写。
- 写未知仍停止并保留隔离；只读对账、旧执行停止和资源释放是三个不同事实。不能换request或节点绕过。
- 报告只读 `task_snapshot(status=...,phase=...)`，分页用next_offset；执行等 task_wait；调试命令用 debug_case_wait(client_request_id=原请求, terminal_only=true)，超时沿用原请求及 next_version。旧 Scout 不支持时说明原因，仅在明确可用时低频查同一请求；不混用日志、临时文件与 shell sleep。查询不会启动或取消执行。
- `session_network` 按URL/method/status_code/phase分页读取原Scout证据，next_seq是更新游标，按request_id合并；curl仅复制导出，脱敏凭据需重新提供，body_omitted/capture_gap不代表完整采集。
