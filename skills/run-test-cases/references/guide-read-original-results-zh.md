中文翻译；[英文主版本](guide-read-original-results.md)。按需阅读，保留原文/UI/API 字面量。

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
