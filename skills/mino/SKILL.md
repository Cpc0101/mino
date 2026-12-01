---
name: mino
description: Mino 测试任务路由入口。按用户当前测试意图启用：分析用例、编写或执行测试、对被测设备/UI取证；普通对话、产品代码开发审查、构建发布部署、域名/TLS运维不启动测试工作流。Mino控制面操作仍用MCP，本机Scout管理仍用CLI。
---

# Mino 统一入口

## 先判断当前任务意图

Agent 根据用户当前目标判断，不因提到 Mino、调用一次 MCP、任务有多个步骤或上一轮在测试就自动开启测试流程。

- **测试任务**：根据需求设计/维护用例、分析人工用例、写/跑测试脚本，或为测试断言操作被测 UI 并取证。才启用下面的测试看板、来源锁定、覆盖率和回执门禁。
- **非测试任务**：普通对话、系统原理咨询、产品代码开发/审查/修复、构建发布部署、域名/TLS 运维。使用正常开发工具；不得创建测试看板或假装业务测试进度。
- **独立控制面诊断**：查询任务/节点/原始回执仍经 Mino MCP，本机 Scout 状态/生命周期仍经 CLI，但只读查询本身不需要新测试任务。
- 意图确实不明时简短确认；用户切换任务后重新判断。代码回归检查不是被测业务用例，不自动启用业务工作流。

脚本编辑与测试交付必须遵守[交付和脚本发布闭环](references/delivery-and-git.md)：每批选择性提交、推送并核验远端 SHA；压缩后恢复原任务，最终回复不得只有未来计划。

测试任务先读[测试质量、缺口求助与逐条回执](references/execution-discipline.md)：缺口立即查证或问人，不编账号、不改原文预期；正式终态逐条在可见对话回执，调试/准备不计正式通过。

用户用提示词开启一个需求（可以测了、测这个版本、梳理测试端和数据、用例还是空的、只测某个环境或新增）时，第一件业务事是 [brief-test](../brief-test/SKILL.md)。已有锁定用例且只要改脚本或看回执时，不重出简报。

## 任务看板启动门禁

测试多步任务先按用户意图声明真实 `activity_plan`：仅执行已有脚本是 `preparation → verification → report`，不能默认 analysis，并同时传 `intent="execute_only"`；然后 `agent_task_start(task_id,title,project_id,scope,environment,activity_plan,intent)`。**下一条可见对话**完整发送返回的 `startup_message`，其中的 `board_url` 用可点击链接呈现，不等到测试结束再发。随后 `agent_task_event(task_id,event_id,startup_delivered=true,summary="已发送原 board_url；当前业务动作",phase="<本次真实阶段>",next_action="下一项具体工作")` 声明已发送。该声明不证明用户已读。未声明、缺少业务 task_id、绑定独立调用或已结束任务，测试入口拒绝执行；不能反复重试或换工具绕过。

全程复用同一个 `agent_task_id`；压缩或续接先 `agent_task_get` 恢复阶段、问题、答案、范围及链接，不新建替代任务。每批本地分析/编写显式上报 `phase`、业务 `summary`、`next_action`；必要时补充 `scope` 与 `environment`。阶段为 analysis / case_design / authoring / preparation / verification / report。真实问题立即 question；读取用户答案后 acknowledge 并继续核验。

空用例来源先 bootstrap → draft → 补写发布人工用例 → 回读 → init 锁定；debug_execute 和正式执行必须关联已锁定工作流。只读独立调用归入技术诊断，不代表整项任务进度。

本技能只负责**选路和启动门禁**；具体编写、自检与执行分别转到对应技能。

继续调试、租号冲突、认证前置或 OTP 排障时，先读 [会话、认证与验证码闭环](../write-test-cases/references/session-authentication.md)。同一 chat 不等于同一执行 session；业务工作流续接不能替代旧 session 的显式停止/释放核验，也不能默认继承浏览器登录态。

## 强制路由

只要任务属于 Mino 的测试或 Mino 节点管理范围，按下面选路，不要按平台默认偏好换工具：

| 工作 | 唯一默认路径 |
|---|---|
| Nexus 项目、应用、需求、账号、设备、任务、记录 | **Mino MCP** |
| 飞书需求正文、用例表格与节点信息 | **Mino MCP `cli_query` 的 `feishu` CLI** |
| 本机 Scout 状态、探测、静态检查 | **`mino-scout` CLI** |
| 本机编写、观察与调试 | **Mino MCP `debug_case` → `debug_case_execute`** → 本机 Scout 保留现场 |
| 正式执行 Android / iOS / Web / 桌面用例 | 固定脚本版本 → **Mino MCP `case_run`** → 本机或远端 Scout |
| 被测页面截图、控件树、界面定位、点击和输入 | 用例脚本里的 Scout Case API，经调试会话或 `case_run` 留存证据 |

**禁止默认改用**平台 Computer Use、浏览器控制、Playwright、adb、Appium、WDA 或桌面自动化工具来代替 Scout。调用工具成功、Scout 接单或动作走通都不等于测试通过；只有目标断言和证据成立才算通过。

只有两种例外：

1. 用户明确指定使用其他工具；
2. 已检查 Mino MCP/Scout，确认不可用，并先向用户说明原因。

不能因为当前客户端同时提供 Computer Use，就静默切走。Mino 不可用时先走 `onboarding` 修复，而不是用别的 UI 工具继续同一测试。

## 环境与数据边界（不可越界）

Nexus 只作为云端 MCP 服务提供；用户执行任务只能通过 MCP 获取其账号的数据。本机即使残留 Nexus 数据库、发布目录或服务端口，也不是用户任务的数据源。

- MCP 入口固定为无端口的 `https://nexus.minocc.top/mcp`。客户端配置里出现 `:8443` 或 `50104` 这类开发端口就是过期配置，按 `onboarding` 的迁移步骤改成无端口地址，不要在请求或回答里继续使用该值。
- 不读取 `~/.mino`（Nexus 数据库、日志、发布目录）、`~/.local/share/mino/nexus`、`~/.codex` 的鉴权/会话/历史状态（`auth.json`、`*.sqlite` 等）、钥匙串、浏览器配置或环境变量里的令牌，用它们“找服务、找令牌、找数据”。修 MCP 入口端口属于例外：只在 `onboarding` 迁移步骤里定向读写客户端 MCP 配置的那一条 URL。
- 不对 Nexus 运行态执行 `ps`/`lsof`/`netstat`/`sqlite3`，不探测 `localhost`、私网地址或 `50104` 等开发端口，不手工 `curl` `/mcp` 或 `/.well-known` 调鉴权。
- 遇到 401 / `auth_required` 立即停止环境考古：如实报告具体错误，用 `onboarding` 修复 OAuth 与客户端配置，再重试原工具；不要改用本地数据库、本地进程、curl 或另一个 MCP 服务器绕过。
- 只使用 MCP 按当前账号返回的项目、应用、需求、用例、账号和设备数据；不推断、不展示他人数据或本机残留。

## 上下文与限流

同一会话只读一次默认 brief 的 `agent_guide`；仅需要对应规则时再取 full。续接只读取原 task/workflow 的摘要和游标增量，不重新扫描技能、来源或全量日志。`response_too_large` 按返回引用分页，不重放写操作。429 按服务端等待提示退避；连续限流时保留原任务并报告具体阻塞，不无限重试或换环境。不能把减少输出宣称为已解决客户端限流。

## 每个新会话首次开始 Mino 工作流

1. **先运行只读更新预检，再做业务操作**：

```bash
python3 "<mino-skill-dir>/scripts/check_updates.py" --json
```

`<mino-skill-dir>` 是已安装的 `mino` 技能目录。预检会比较本地 Skill 的 `VERSION` 与本机 `mino-scout update-check`，并报告 `routing_policy` 与 `codex_guard`。读取顶层 `overall_state`；网络不可用时它是 `unknown` 且 `check_complete=false`，不把它说成“已是最新”，也不要因此编造版本。同一会话只做一次，避免每个业务请求重复联网。

2. **需要安装或更新时，先询问，再由 Agent 执行**：
   - `consent_required=true` 时，逐项读取 `consent_actions`，使用其中的 `question` 询问用户并说明 `impact`。不要要求用户手工复制命令、运行脚本或编辑 `AGENTS.md`；这是本机持久状态变更，必须由 Agent 在用户明确同意后执行。
   - 用户可以一次同意全部动作，也可以逐项同意。未同意的动作保留现状，不得报告为已安装或已更新；客户端弹出的系统权限确认与这里的业务确认是两道独立门禁。
   - Skill 有更新：同意后执行该动作的 `command`，安装器会从 GitHub 复制真实目录，并校验目标版本与禁止软链。当前客户端通常不能热加载，更新完成后停止业务并请用户新开会话再继续。
   - Scout 有更新：同意后只使用预检返回的固定 `build_id` / `release_tag`，由 Agent 执行更新；先说明会停止或替换本机 Scout、可能中断执行。不要使用 `latest`，不要丢失运行中任务或重放结果未知的写操作。
   - Scout 未安装：使用 `kind=install_scout` 的动作先询问用户。同意后按 `onboarding` 调用 MCP `scout_install_token`，只在本机执行匹配系统的安装请求；一次性凭证不要写入对话、日志或提交。未同意时不得申请凭证或安装。
   - 旧版 `mino-scout` 不支持 `update-check` 或本地 manifest 不可用时，可在 MCP 可用后调用 `scout_release_meta` 获取最新版本信息，再用 `mino-scout status` 比较；仍无法确认就保持 `unknown`。

3. **检查持久路由策略**（预检输出中的 `routing_policy` 也可直接使用）：

```bash
python3 "<mino-skill-dir>/scripts/install_routing_policy.py" --check
```

`state` 不是 `current` 时，向用户说明：Skill 与 MCP `initialize.instructions` 是软引导，平台仍可能优先选择 Computer Use；写入 `$CODEX_HOME/AGENTS.md`（未设置时为 `~/.codex/AGENTS.md`）的托管块才会成为跨会话持久规则。**取得用户确认后**再执行 `--apply`，由 Agent 完成写入，不得静默修改用户主目录，也不要让用户自己复制路径或命令。目标客户端若使用其他 `AGENTS.md` 路径，显式传 `--path`；遇到 `conflict` 就停下，不覆盖原文件。规则变更后通常需要新开会话才生效。

4. **检查 Codex UI guard**（预检输出中的 `codex_guard`）：本机若仍暴露 `cua_repl`、屏幕捕获或可执行浏览器自动化的 `node_repl`，必须把“提示优先 Mino”与“工具已被阻断”分开陈述。`state` 不是 `current` 时，说明它仅在 Agent 显式启用的测试会话中阻断 Computer Use、屏幕捕获和 `node_repl` 中的 Playwright/Puppeteer 等浏览器自动化，普通任务默认不阻断；取得用户确认后执行 `install_codex_guard.py --apply`。它是可撤销的 `PreToolUse` guardrail，不是完整 sandbox，也不能替代管理员 `requirements.toml`；hook 失败或特殊/hosted tool 路径仍可能绕过。变更后需新开 Codex 会话，并在 `/hooks` 中审查、信任该用户级 hook；未信任时 Codex 会跳过。

5. **调用 MCP `agent_guide`**，读取当前路由契约和工具列表（默认 brief；需要完整规则、边界条目和测试扩展时传 `detail="full"`，不要每次都读全量）；不要凭记忆猜工具。若 MCP 尚未配置，先转 `onboarding` 门禁完成接入，接入后再调用；不要因此改用其他工具。
6. 预检结果为 `current`、`unknown` 或本机未安装时，按实际结果继续判断当前任务需要 MCP、CLI 还是首次安装；`unknown` 必须如实说明。

> `0.1.15` 及更早版本还没有这个统一入口，无法由本技能自动完成首次预检。先按 `update-skills` 引导安装一次 `0.1.16+`，安装同样由 Agent 在用户确认后执行，不要求用户复制命令；再新开会话，之后才由启动门禁自动检查。

## 资源准备与参数自修

缺资源或内部参数错误时先读 [测试资产与主动准备](references/test-assets.md)。当前电脑/账号没有素材不能作为停止理由；在现有授权和预算内查询、探索、准备、入库并恢复，独立用例继续。内部工具参数由 Agent 修正，不向用户索要 plugin、session 或重复已答的目标信息。

## 任务类型与阶段复用

先按用户处境选择路径，不按上一次工具或习惯：

| 处境 | 路径 | 禁止 |
|---|---|---|
| 用例已锁定且脚本已实现，用户要求执行/复用/不要重新理解需求 | 直接 `case_run`，复用原 `workflow_id` | `case_source_read`、bootstrap/draft/init、`phase=analysis\|case_design\|authoring` |
| 需求或验收标准发生变化 | `agent_workflow_execution(action=impact)` 登记 affected_units/unknown_units，只修订受影响用例并重跑 | 重建工作流、全量重新理解 |
| 真实回执显示脚本失败 | 按 `coverage.next_actions` 的 `authoring/repair_script` 修该脚本，再重跑该用例 | 重新设计需求或全量用例 |
| 需求在但还没有用例 | `analysis → case_design → authoring → verification` | 跳过设计直接跑 |
| 只有人工用例原文 | `case_source_read → agent_workflow_init → authoring → verification` | 未锁定原文就写脚本 |
| 无逐条用例，需要遍历/探索 | `exploration` | 把遍历结果冒充锁定用例的正式通过 |

阶段组合由实际执行决定，不是固定六步。直接复用已有脚本的执行任务只有 `preparation → verification → report`，并传 `intent="execute_only"`；用 `agent_task_start(activity_plan=[...])` 上报真实顺序，Nexus 会按依赖校验；未声明时看板从关联工作流的 `next_actions` 推导组合。服务端会拒绝在已锁定且脚本齐备的工作流上重新进入分析/编写阶段。

## 常用后续技能

需要多轮需求分析、脚本编写、数据准备或执行调试时，使用 [Agent 进度与预算](references/workflow-ledger.md) 中的 Nexus MCP 记录。先记录本轮目标和预算，按返回的 allowed/next 收敛调查；相同缺口无新证据不重复申请或重跑。Agent 决定调查和补数方式，Nexus 只保存进度；进度不替代测试结论。

正式 `case_run` 带 `script_targets` 必须传当前 `workflow_id`；Nexus 会拒绝没有成功 `case_source_read` 收据、范围未锁定或项目不匹配的请求。执行中每 60 秒输出一条由 `task_get.observability.active_cases` 字段拼成的可见心跳，每个终态立即输出带 `receipt_id` 的逐条回执。账号只能用 `case.nexus.account()`，脚本里的邮箱/手机号/密码字面量会在 Nexus 静态检查和 Scout 运行时被拦截。

| 目标 | 技能 |
|---|---|
| 系统分工、工具边界 | `overview` |
| 首次接入、安装 Scout | `onboarding` |
| 配置脚本仓和应用 | `repo-config` |
| 把提示词收成环境、测试端和本次范围 | `brief-test` |
| 多文档设计用例、历史增量维护 | `design-test-cases` |
| 整理人工用例 | `analyze-test-case` |
| 写脚本 | `write-test-cases` |
| 静态自检 | `check-test-cases` |
| 执行与证据汇报 | `run-test-cases` |
| 复用经验、纠正与知识收尾 | `retain-test-knowledge` |
| 更新技能 | `update-skills` |

## 执行纪律

- 已有锁定工作流的执行/续接先读取原 task/workflow 并复用来源快照和 expected_units，不重读或重新 init；只有新建工作流时，用户要求“写所有用例”或“跑全部用例”才先用 Mino MCP `cli_query` 的 `feishu` CLI（或其他原文来源 CLI）机器读取完整 ID 清单，再以 `expected_units` 初始化 Nexus workflow；禁止用 Computer Use、浏览器截图或手工抄页面代替正文读取。每批按 `coverage.next_actions` 的 stage/action 继续，`next_units` 只是前十项 ID；只有 `all_implemented=true` 才能说脚本全集写齐，只有 `all_verified=true` 才能说正式全集通过。`testing_closed` 需要全部目标真实执行与完整判定、无活跃调查和未知写；blocked/deferred 不关闭测试，`complete` 只是前者的兼容别名。当前文件数不是全集，`case_ids=[]` 也只代表当前目录脚本，不得只跑/写几条就报告全部完成。
- 长任务进行中用户插话（如“可以测试了”“继续”“顺便看下 X”）是补充和引导，不是取消。先回应用户，再读 `agent_workflow_get.summary.continuation`：required=true 就按 next_action 继续，不能只回答这句话结束本轮。`continuation` 由本机 Codex hook（PostToolUse 记录、UserPromptSubmit 注入、Stop 阻止提前收尾）软续接；新增或修改 hook 后必须新开 Codex 会话并在 `/hooks` 里信任，旧会话不会自动生效。Nexus 自身不启动 Agent，服务端不会替客户端续跑。
- MCP 工具名把点写成下划线，例如 `agent.guide` 是 `agent_guide`。
- 先查项目、应用、设备和渠道，再 `case_run`；内部参数缺失先查 schema 和已知映射自行修正，只对真正的业务歧义或授权缺口提问，不猜值。
- 编写工作区由本机 Agent 编辑；`debug_case` 直接绑定该目录，不拉仓、不要求 commit。正式 `case_run` 从固定 Git 版本进入独立执行工作区，按 task_id / attempt 保存源码与运行数据。Nexus MCP 不编辑工作区文件。
- 新会话先观察并验证定位，再扩展用例；远端节点不承担编写调试。调试工具未部署时如实说明，不能宣称具备保留现场能力。
- push 前运行 `mino-scout check --require-cases .`，有可操作问题就修复后重跑。
- 凭据、OTP、token 和安装命令一次性凭证不写入回复、日志、记忆或提交。

## 为什么还需要 AGENTS.md

技能触发和 MCP 返回的 instructions 都依赖客户端选择，不能保证压过平台内置的 Computer Use、Browser 或其他 MCP。`AGENTS.md` 是 Codex 的持久行为约束，适合写“测试任务必须经 Mino MCP/Scout”这类每次都要遵守的路由规则。要阻止已知本地 UI 工具调用，可安装本技能的 Codex `PreToolUse` guard；要真正撤销工具暴露并形成不可由用户绕过的边界，仍必须由客户端管理员策略（如 `requirements.toml`）关闭 Computer Use/Browser。不要把三者混为同一等级的强制力。

## 可选会话级 UI guard

PreToolUse guard 在显式测试会话中额外拒绝本地 Nexus 数据库/发布目录、客户端鉴权或会话文件、开发端口探测与手工 MCP 请求；普通开发和正常 MCP 不受影响。这是 hook 路径的拦截，不是管理级 sandbox，也不证明所有客户端工具已被禁用。

安装 guard 不等于开启测试模式。仅当已判断为测试任务、客户端提供真实 session_id 时，Agent 使用 `install_codex_guard.py --activate-session <session_id>` 开启该会话保护；用户明确“用例已写完、只执行/续接”且原工作流与脚本已锁定时改用 `--activate-session <session_id> --profile execute-only`：该会话拒绝 `case_source_read`/`case_source_save`/`agent_workflow_init`/`bootstrap`/`draft`/`plan` 以及 `agent_workflow_start(stage=analysis|authoring|case_design)`，只从 `agent_workflow_get` 恢复原绑定后进入准备、执行、报告；缺绑定就报告具体缺口，不重建来源或范围。普通分析/编写会话不要加该 profile。用户切换到非测试工作或测试结束时 `--deactivate-session <session_id>`。不要编造 session_id。无 session_id 时依赖上面的行为路由，不声称工具已阻断。会话标记最长有效 24 小时；新会话默认未启用。

登记 Agent 任务时，在 `agent_task_start.activity_plan` 按实际顺序只列本次要做的活动。例如只设计用例传 `["analysis","case_design"]`；复用已有资产直接运行传 `activity_plan=["preparation","verification","report"], intent="execute_only"`（按实际范围取舍）。`execute_only` 任务若声明 analysis/case_design/authoring，服务端直接拒绝建单，避免看板再次出现理解需求步骤。不要为了填满看板加入不执行的步骤。未登记计划的存量任务可在 `agent_task_event` 首次补登；计划顺序不是完成或测试通过的证据。

任务含可并行活动时，建单另传 `activity_dependencies`。例如 `{"verification":["authoring","preparation"]}` 表示编写脚本与环境准备可并行，正式验证等待两者完成。用 `agent_task_event` 同传 `phase` 和 `activity_status` 上报活动状态；活动完成声明不替代 Scout 回执或正式结论。
