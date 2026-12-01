中文翻译；[英文主版本](guide-dispatch-and-follow-up.md)。按需阅读，保留原文/UI/API 字面量。

## 1. 执行

0. **确认执行节点**：先区分当前机与所选设备所属 Scout。本机 Scout 用 `mino-scout status` / `probe` 核验；远端节点以 Nexus 返回的节点/设备事实为准，不用当前机 CLI 状态推断远端。新记录流程需要执行 Scout 支持 `record_api_version=1`，缺能力时按节点升级流程处理。
1. **应用清单（MCP）**：`repo_apps_get(project_id)`；应用不在清单或 `revision` 落后刚 push 的提交 → `repo-config` §3。无 `repo_url` → `onboarding` 门禁 5 绑仓（`project_script_repo_set`），不要新建无关远程仓。  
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
