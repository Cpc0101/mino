# mino

给 AI agent 用的 Mino 技能（Agent Skills：每个技能一个目录，入口 `SKILL.md`）。

产品能做什么、覆盖哪些场景、当前边界与覆盖率口径，见 [Mino 产品能力与场景覆盖矩阵](CAPABILITY_COVERAGE.md)。

当前目标：从多份需求、技术和引用资料设计或增量维护用例，再把已确认人工用例转换成可执行、可复用的 Python 自动化脚本。原文快照、真实定位和有效断言保持关联，静态校验、路径执行和业务预期验证分别说明。

| 技能 | 一句话 |
|---|---|
| `mino` | **测试意图入口**：仅明确业务 QA 启动工作流，开发/运维不抢占；路由与更新安装须确认 |
| `overview` | 分工、MCP vs mino-scout CLI、agent 硬约束 |
| `onboarding` | 注册、接 MCP、`scout_install_token` 确认后装 Scout、建项目绑仓 |
| `repo-config` | 已绑定仓写 `config.yaml` / pages；`check` + `repo_apps_sync` |
| `brief-test` | 把需求提示词收成开工简报：环境、测试端、本次范围、数据矩阵和运营前置 |
| `design-test-cases` | 多资料、审核记忆与历史基线驱动人工用例设计和增量维护 |
| `tool-knowledge` | 官方 Lark/Meegle/Figma 入口；Agent 原生调用，Mino 只接收来源与回执 |
| `quality-standards` | 用户可编辑的用例/缺陷规范、固定版本与生命周期 |
| `product-context` | 合并需求、设计/原型与审核知识，区分声明、实现和实测，再定向验证 |
| `retain-test-knowledge` | 将有效决策、纠正、实现映射与数据准备经验提为带来源的知识候选 |
| `analyze-test-case` | 固定人工用例原文，识别前置/操作/预期与缺口 |
| `write-test-cases` | 编写 Python、复用流程并关联 source_ref 和有效断言 |
| `check-test-cases` | 语法、导入、页面引用、原文映射与明显无效断言自检 |
| `run-test-cases` | MCP 触发 → Scout 留证 → 读取真实结果并汇报 |
| `update-skills` | 从 GitHub 安装/更新 Codex、Cursor 技能，并检查 Scout（**禁止软链**） |

先按当前用户意图判断：普通对话、产品代码开发、单元测试与发布部署不启用业务测试工作流；明确测试任务才读 `mino`。仅按实际阶段加载对应技能，不默认从安装到报告全走。已实现用例执行复用原绑定直接进入执行，不重做需求分析。

## 仅维护英文技能文档

- `skills/` 仅维护英文 `SKILL.md`、引用文档与路由模板，不再生成或维护中文副本。安装器保留对旧版双语安装包的兼容清理。
- 回复仍使用用户语言；原文用例、UI 文案、业务标识与 API 字面量不翻译。英文统一维护不等于已经证明模型识别率或准确率提高，效果需要独立评测。
- 主入口按需引用细节；渐进工具发现与版本等待仅在部署端 schema 支持时使用，旧接口沿实际可用契约执行。

## 当前任务优先与续接边界

已安装并信任的 hooks 在每条新消息到达时解除上一轮测试保护及自动续接，保留原 workflow、执行查询与 profile，先让 Agent 对当前请求重新分类。开发请求不被旧任务的 `required=true` 抢占，歧义不自动续跑。

明确续接同一测试任务时显式激活原会话；新测试任务必须绑定自身 workflow 与 profile。只读/迟到响应不能激活测试或替换另一任务绑定；过期与停用会话不阻断 Stop。切换任务不等于服务器取消、设备停止或租约释放，明确取消仍须核验实际回执。

自动续接受调用、文本字符和耗时预算限制；耗尽交付非最终检查点，不宣称通过或完成。显式恢复才重置预算，正常进度与重复激活活跃会话不重置。测试看板不替代要求的即时正式回执。

以上为技能源代码行为；本次修改不会自动安装技能、修改用户配置、部署 Nexus 或更新 Scout。

Nexus 保存任务索引和设备/账号租约，Scout 独立执行并按 task_id 保留完整本地记录，Workbench 经 Nexus 读取原执行 Scout 的详情。编写目录与执行目录分开；正式源码、输出和证据按 task/attempt 保留。本机调试持续保留现场，刷新代码后分段验证。节点离线时详情暂不可读，接单成功不等于测试通过。

## 安装给 Codex / Cursor

从 GitHub 的 `skills/` 安装为 `$CODEX_HOME/skills/`（默认 `~/.codex/skills/`）或 `~/.cursor/skills/` 下的真实目录，不要软链到本机开发仓。`install_skills.py` 会校验版本、只替换 Mino 技能、保留同目录第三方技能，并在失败时回滚。

### Agent 启动偏好

`startup_think` 默认关闭：完成必要的准入检查后，按原定顺序做首个已授权动作，再根据证据分析。开启后，先核对首条用例的目标、前置条件和证据要求，简要说明计划，然后在同一轮执行。两种模式都不跳过环境、权限、范围或未知写入核对，也不修改模型推理参数。

```bash
python3 skills/mino/scripts/agent_preferences.py get
python3 skills/mino/scripts/agent_preferences.py set startup_think on
python3 skills/mino/scripts/agent_preferences.py set startup_think off
```

偏好按本机 **OS 用户**保存于 `${XDG_CONFIG_HOME:-$HOME/.config}/mino/agent-preferences.json`（Windows 优先用 `APPDATA`）。已安装的客户端请使用其 Mino skill 目录里的相同脚本。QA 启动/续跑时读取偏好，同轮重复激活和启动提升沿用 guard 快照；下一轮 QA 才读取改动。缺少文件、内容无效或不可读时采用默认值，输出 `source` 区分原因。无运行中 guard 时，由启动器提供偏好，或者 Agent 在明确进入 QA 时读取一次。偏好不上传、不跨设备同步，不是 Nexus 账号设置。

Codex 首次配置还要检查 `$CODEX_HOME/AGENTS.md`（默认 `~/.codex/AGENTS.md`）是否含 Mino 托管路由块。安装器在用户确认后才写入，只替换自己的标记区间，不覆盖其他规则；写入后新开会话生效。没有这层持久规则时，Skill 和 MCP instructions 仍可能输给平台内置 Computer Use。

也可对 agent 说：

> 帮我从 https://github.com/Cpc0101/mino.git 安装 Mino Skill 到 Codex（复制，不要软链）。缺什么先问我一次，确认后你直接安装。装好后按 onboarding 带我上手。

装完后**新开一个会话**。版本见已装目录里的 `VERSION`、`CHANGELOG.md`。

从 `0.1.15` 或更早版本首次升级时，旧安装还没有统一入口，需要 Agent 完成一次引导安装；用户不需要自己复制命令。从 `0.1.16` 起，新会话可按 `mino` 技能的启动门禁检查 Skill、Scout 与持久路由。

## 更新

用户明确要求更新时，即已授权该范围，Agent 应说明影响后直接执行并核验，不重复询问。用户要求持续自更新时，执行 `skills/mino/scripts/self_update.py enable`，再执行 `run --refresh`；默认仅覆盖当时已安装的客户端目录、Scout 和已存在的托管路由/hooks。`disable` 撤销后续授权，不取消已派发的操作。

`check_updates.py` 仍只读，输出已授权的 `automatic_actions` 与待确认的 `consent_actions`；执行器共享一次官方源码检出，更新真实目录、刷新已有 hooks，再核验版本。运行中的 Scout 不强停，走 MCP 固定版本维护门禁，既有任务结束后才升级。测试启动遇到繁忙节点时延期可选维护，不为了更新先阻塞测试。未安装、新目录、冲突、未知、失败不自动放行；接单/排队不算更新完成。回执在 OS 用户配置目录下 `mino/last-self-update.json`，不读写客户端认证或业务任务真源。

开始 Mino 工作流时，`mino` 技能的 `scripts/check_updates.py` 会只读检查 Skill、本机 Scout 和持久路由状态；`overall_state=unknown` 表示检查未完成，不是已最新。尚未授权的变更输出 `consent_required=true` 和可执行的 `consent_actions`：Agent 说明版本与影响，仅询问未获授权的动作，获准后直接执行，不让用户手工复制命令或编辑文件。未安装 Scout 时会先询问；同意后再经 MCP `scout_install_token` 安装。

如果客户端总是抢用 Computer Use，可让 Agent 先执行 `skills/mino/scripts/install_routing_policy.py --check`，说明差异并征得同意后再 `--apply`。路由块只是行为约束；要阻断 `cua_repl`、屏幕捕获，以及 `node_repl` 中夹带的 Playwright/Puppeteer 等浏览器自动化，可再检查会话级 `skills/mino/scripts/install_codex_guard.py --check`，经确认后 `--apply`，安装可撤销的 Codex `PreToolUse` guard。默认不阻断普通任务；Agent 仅在明确测试会话中通过 `--activate-session <session_id>` 启用保护，结束或切换任务时 `--deactivate-session <session_id>`。普通 JS 计算和文件处理仍可使用。安装后必须新开会话，并在 `/hooks` 中审查并信任该用户级 hook；未信任时 Codex 会跳过。该 guard 仍不是完整 sandbox；需要不可绕过的强制边界时，必须由管理员在 `requirements.toml` 关闭 Computer Use/Browser。

## 前提

- Scout：按 `onboarding` 用 MCP 申请安装命令并确认后安装，CLI 验收；  
- MCP：`https://nexus.minocc.top/mcp`（启动预检与路由检查后，进入业务前先 `agent_guide`）；
- Workbench：`https://workbench.minocc.top`；  
- 写作用法以本机 `mino_scout/runtime/script_exec.py` 为准。

## 目录规范

- 目录名等于 `SKILL.md` 的 `name`；  
- `SKILL.md` 文件名全大写。


## 版本化测试资产

新能力需要包含 `/project/{project_id}/quality` 的 Nexus 与新版 Workbench：需求可绑定多份跨端资料；一期、二期基线固定文档、规则、用例与脚本 SHA；历史版本可导出到同一 XLSX 的独立 Sheet。团队知识先候选再审核，Agent 用固定上下文包读取全部适用业务规则及筛选经验。知识数据保存在 Nexus，不写进通用 Skill；完整执行证据仍在 Scout。

2026-11-29 的这组源码变更已做隔离 HTTP 和前端构建验证，尚不表示线上部署、真实设备业务验收或模型效果评测完成。技能源版本保持当前版本，不自动更新已安装技能或 AGENTS.md。

## 分项测试计划

新版 Nexus 可选择 testing_plan：统一用例验证/数据遍历、逐环境适用范围、优先级、持久续接点和每分项同一次正式全量执行。累计通过不替代本轮全量；新模板报告保留各分项run与缺口。使用流程见 `skills/mino/references/testing-plan.md`。外部聊天仍需客户端接续，不声明托管Agent自动唤醒；本仓修改不自动安装到用户技能目录。

## 外部入口、标准与逐例执行

Lark CLI、Meegle CLI、Figma MCP 由 Agent 通过官方 Skill 自行连接与调用；Mino 不再安装、认证或代理执行。`integration_entries` / `skills/tool-knowledge/references/entrypoints.json` 仅保留官方入口和文档。完整用例原文以 `source_deliver` 接收，来源修订、完整 ID 清单、顺序和哈希固定后才初始化工作流；外部写入通过 `source_write_receipt` 保留原请求与读回。旧代理接口明确返回退役错误；不迁移或删除已保存凭据。

新任务默认逐例执行：先锁全集、首例工作包只准备当前用例，后续五条仅作注意力索引。业务缺口按影响范围立即提问；答案收件箱、读取与核验分开，未核验信息阻止受影响用例正式准入，独立用例继续。看板直接显示有效判定、阻塞、当前用例和证据推进，不将心跳或 skip 计作验证。

Workbench 质量资产新增规范、缺陷和外部入口：预设为 IEEE/29119/ISTQB 的裁剪参考，不宣称符合性认证；用户可编辑字段、映射、质量与操作规则。任务与资产冻结规范修订；用例归档保留脚本和历史，缺陷支持版本化修改、关闭、重新打开与恢复。

以上是源码变更，不自动更新运行中的 Scout/Nexus/Workbench、安装 Skill 或修改用户 AGENTS.md。

### Agent P0 启动与恢复工具

- 本地就绪诊断：`python3 skills/mino/scripts/check_updates.py --json --readiness-only`。不查询发布服务器，维护/MCP 标为未检查；不替代路由要求的首次全量预检。
- 活跃绑定恢复：`python3 skills/mino/scripts/agent_context.py --session-id <真实ID> get`。按已验证绑定读本地检查点，不读取聊天历史、不恢复服务器任务。
- 精确工具缓存：`agent_context.py --session-id <真实ID> cache --identity <返回的完整identity>`。
- 动作检查点：`agent_context.py --session-id <真实ID> checkpoint --file <工作区JSON>`。8 KiB 上限、绑定校验、证据引用、语义事实去重；未知写保留且不建议重复探针。
- 深层 UI 路径：检查点可携 ui_path，有序记录页面/父容器/控件/状态转移；verified 必须有唯一控件、Scout 观察和转移证据引用。结构校验不验证引用真实性，不替代 Scout 封存断言。
- 两分钟启动延迟、五分钟无证据推进通过下一工具边界提示，每分钟最多一次；不取消原等待请求。全工具调用成本进入本地预算，文本字符不是 token。

本轮仅修改仓库代码和技能契约，没有安装或更新运行中客户端。陌生图标识别继续使用现有 Scout 原生/VLM/OCR 能力，本次新增的是证据化路径与恢复机制，不是新视觉识别模型。
