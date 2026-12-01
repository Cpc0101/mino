# mino

给 AI agent 用的 Mino 技能（Agent Skills：每个技能一个目录，入口 `SKILL.md`）。

产品能做什么、覆盖哪些场景、当前边界与覆盖率口径，见 [Mino 产品能力与场景覆盖矩阵](CAPABILITY_COVERAGE.md)。

当前目标：从多份需求、技术和引用资料设计或增量维护用例，再把已确认人工用例转换成可执行、可复用的 Python 自动化脚本。原文快照、真实定位和有效断言保持关联，静态校验、路径执行和业务预期验证分别说明。

| 技能 | 一句话 |
|---|---|
| `mino` | **统一入口**：安装 `AGENTS.md` 持久路由、禁止静默改用 Computer Use、启动更新预检 |
| `overview` | 分工、MCP vs mino-scout CLI、agent 硬约束 |
| `onboarding` | 注册、接 MCP、`scout_install_token` 确认后装 Scout、建项目绑仓 |
| `repo-config` | 已绑定仓写 `config.yaml` / pages；`check` + `repo_apps_sync` |
| `brief-test` | 把需求提示词收成开工简报：环境、测试端、本次范围、数据矩阵和运营前置 |
| `design-test-cases` | 多资料、审核记忆与历史基线驱动人工用例设计和增量维护 |
| `retain-test-knowledge` | 将有效决策、纠正、实现映射与数据准备经验提为带来源的知识候选 |
| `analyze-test-case` | 固定人工用例原文，识别前置/操作/预期与缺口 |
| `write-test-cases` | 编写 Python、复用流程并关联 source_ref 和有效断言 |
| `check-test-cases` | 语法、导入、页面引用、原文映射与明显无效断言自检 |
| `run-test-cases` | MCP 触发 → Scout 留证 → 读取真实结果并汇报 |
| `update-skills` | 从 GitHub 安装/更新 Codex、Cursor 技能，并检查 Scout（**禁止软链**） |

先按用户意图判断：普通对话、产品代码开发与发布部署不启用测试工作流；明确测试任务才读 `mino`。新需求从提示词开始时先 `brief-test`，之后按 `overview` → `onboarding` → `repo-config` → `analyze-test-case` → `write-test-cases` → `check-test-cases` → `run-test-cases`。

Nexus 保存任务索引和设备/账号租约，Scout 独立执行并按 task_id 保留完整本地记录，Workbench 经 Nexus 读取原执行 Scout 的详情。编写目录与执行目录分开；正式源码、输出和证据按 task/attempt 保留。本机调试持续保留现场，刷新代码后分段验证。节点离线时详情暂不可读，接单成功不等于测试通过。

## 安装给 Codex / Cursor

从 GitHub 的 `skills/` 安装为 `$CODEX_HOME/skills/`（默认 `~/.codex/skills/`）或 `~/.cursor/skills/` 下的真实目录，不要软链到本机开发仓。`install_skills.py` 会校验版本、只替换 Mino 技能、保留同目录第三方技能，并在失败时回滚。

Codex 首次配置还要检查 `$CODEX_HOME/AGENTS.md`（默认 `~/.codex/AGENTS.md`）是否含 Mino 托管路由块。安装器在用户确认后才写入，只替换自己的标记区间，不覆盖其他规则；写入后新开会话生效。没有这层持久规则时，Skill 和 MCP instructions 仍可能输给平台内置 Computer Use。

也可对 agent 说：

> 帮我从 https://github.com/Cpc0101/mino.git 安装 Mino Skill 到 Codex（复制，不要软链）。缺什么先问我一次，确认后你直接安装。装好后按 onboarding 带我上手。

装完后**新开一个会话**。版本见已装目录里的 `VERSION`、`CHANGELOG.md`。

从 `0.1.15` 或更早版本首次升级时，旧安装还没有统一入口，需要 Agent 完成一次引导安装；用户不需要自己复制命令。从 `0.1.16` 起，新会话可按 `mino` 技能的启动门禁检查 Skill、Scout 与持久路由。

## 更新

开始 Mino 工作流时，`mino` 技能的 `scripts/check_updates.py` 会只读检查 Skill、本机 Scout 和持久路由状态；`overall_state=unknown` 表示检查未完成，不是已最新。需要变更时输出 `consent_required=true` 和可执行的 `consent_actions`：Agent 先说明版本与影响并询问，用户明确同意后直接执行对应安装动作，不让用户手工复制命令或编辑文件。未安装 Scout 时会先询问；同意后再经 MCP `scout_install_token` 安装。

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
