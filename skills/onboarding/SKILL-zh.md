---
name: onboarding
description: 第一次让 Mino 能跑：安装持久路由、注册登录、OAuth 接 MCP、用 MCP 申请安装命令并经确认后在本机安装 Scout、再按固定顺序建项目 / 绑脚本仓 / 配应用。用户首次使用、缺 MCP、本机无 mino-scout、或要新增节点 / 新项目时使用。
---

## 本轮任务边界（优先于旧任务续接）

每条用户消息先按当前目标重新分类。产品代码开发、审查、单元测试、构建部署、技能仓维护及普通咨询不启动 Mino 业务测试。混合任务只对明确测试活动施加测试门禁。旧 workflow 未完成不构成继续派单或查询的授权。

新消息解除上一轮工具保护与客户端自动续接，保留服务端任务、范围、回执、原绑定及 profile。同一测试任务明确续接才用真实 session_id 显式重新激活，恢复原 execute-only/顺序/输入/固定版本；新测试任务用 --workflow-id 与明确 --profile 绑定自身任务。非测试或歧义请求不自动恢复。切换/解除客户端绑定不等于取消服务端、停止设备或释放资源；明确暂停/取消按实际支持的操作处理并核验。只读 MCP 响应不能激活测试，已停用/过期标记或旧 required=true 不触发 Stop 拦截。


中文翻译；[英文主版本](SKILL.md) 是 Agent 默认入口。用户回复使用用户语言，原文/UI/标识/API 字面量保留。

# 上手（按门禁推进，不要跳步）

目标：本机 Scout 在线 + MCP 可用 + 项目已绑脚本仓 + 应用清单已同步。
**每完成一节，用一两句话告诉用户本节结果和下节要做什么，再进入下一节。**

工具分工见 `overview`：**本机用 `mino-scout` CLI；云端用 MCP；仓用 Git。**

## 谁操作什么

| 动作 | 谁 |
|---|---|
| 注册 / 登录 / OAuth 点允许 | **用户**（浏览器） |
| 申请 Scout 安装命令、建项目、绑仓、同步应用、装渠道程序 | **你**（MCP） |
| 检查并安装 `AGENTS.md` 路由托管块、执行本机安装（均须用户确认）、`probe` / `check`、写仓 push | **你**（本机） |
| 安装命令里的一次性凭证 | 只用于当次安装；**不要**写入回复正文、日志、记忆、提交 |

页面和说明对不上、要验证码：让用户描述当前画面，不要猜、不要狂重试。

## 线上地址

| 用途 | 地址 |
|---|---|
| Workbench | `https://workbench.minocc.top` |
| Nexus / MCP | `https://nexus.minocc.top` / `https://nexus.minocc.top/mcp` |

## 门禁 0：告诉用户整条路径

开场先说清将按下面顺序做，**用户未确认安装就不要执行安装命令**：

1. Mino 只读更新预检 + 经确认安装持久路由策略
2. 注册登录（若尚未）
3. Agent 接 MCP，再调用 `agent_guide`
4. MCP 申请安装命令 → 确认弹窗 → 本机安装并验收 Scout
5. 项目 → 脚本仓绑定 → 环境与应用 → push → 同步

未完成门禁 1–5，不要写 `config.yaml`、不要 `case_run`、不要自建 GitHub 仓。

进入 Mino 任务时先按 `mino` 技能运行更新预检；有 Skill 更新先更新并在需要时新开会话，有 Scout 更新先向用户说明影响并确认。预检失败只能报告 `unknown`，不能当成已是最新。持久路由不是 `current` 时按门禁 1 处理。

---

## 门禁 1：持久路由策略

1. 运行已安装 `mino` 技能的只读检查：

```bash
python3 "${CODEX_HOME:-$HOME/.codex}/skills/mino/scripts/install_routing_policy.py" --check
```

2. 状态不是 `current` 时，告诉用户：只有 Skill/MCP 时，平台仍可能优先用 Computer Use；写入 `$CODEX_HOME/AGENTS.md`（默认 `$HOME/.codex/AGENTS.md`）的托管块能让后续会话稳定选择 Mino MCP/Scout。
3. 用户确认后再运行 `--apply`。Agent 应主动使用预检 `consent_actions[].question` 提问，并说明安装影响；不得静默写入主目录，也不要把“需要确认”等同于让用户手动执行命令。遇到 `conflict` 停止并解释，不覆盖现有文件。默认路径优先使用 `$CODEX_HOME/AGENTS.md`；用户使用 Cursor 或其他客户端时，只在它确实读取 `AGENTS.md` 的情况下用 `--path` 指向对应文件。
4. 写入或更新后说明需要新开会话才加载；当前会话继续时仍按 `mino` 技能约束，不因为规则未热加载而改用其他 UI 工具。

通过后告诉用户：「持久路由已就绪，下一步注册 / 登录。」

---

## 门禁 2：注册并登录

1. 用户打开 `https://workbench.minocc.top/register`（已有账号则 `/login`）；
2. 密码 ≥8 位；你不代填、不保存密码。

确认：用户进入 Workbench 首页。通过后告诉用户：「账号就绪，下一步接 MCP。」

---

## 门禁 3：OAuth 接入 MCP

MCP：`https://nexus.minocc.top/mcp`。

Claude Code 示例：

```bash
claude mcp add --transport http mino 'https://nexus.minocc.top/mcp'
```

其他客户端：

```json
{ "mcpServers": { "mino": { "type": "http", "url": "https://nexus.minocc.top/mcp" } } }
```

用户在浏览器登录并点允许。重启会话或刷新 MCP 后：

1. 确认出现 Mino 工具；
2. **先调 `agent_guide`**；
3. 再调 `project_list`（空列表也算通）。

授权页卡住：让用户点允许；记录在 `https://workbench.minocc.top/assistant?tab=mcp`。

### 迁移过期入口（已有 MCP 配置时先查）

对外只发布标准 443 入口，地址里不带端口。客户端配置出现 `:8443` 或其他开发端口（例如 `127.0.0.1:50104`）就是过期配置：请求会打到迁移别名，鉴权文档和令牌 `resource` 也会跟着带端口。

1. 查看当前客户端的 MCP 配置（例如 `claude mcp list`，或 Codex 的 `~/.codex/config.toml` 中 `[mcp_servers.mino]`），只读定位 URL；
2. 把该条改成无端口 `https://nexus.minocc.top/mcp`，其他字段保持不变；
3. 改完重新加载 MCP，再调 `agent_guide` 验证；必要时在浏览器重新授权一次。

不要为了“排查为什么连不上”去读 `~/.mino` 数据库、起本地 Nexus、`ps`/`lsof` 查端口或手工 `curl` `/mcp`：用户机器上只有 Scout，这些路径要么不存在，要么是别人的测试环境。

通过后告诉用户：「MCP 已通，下一步装 / 验 Scout。」

---

## 门禁 4：安装并验收 Scout

Scout 装在**有被测设备的那台电脑**上。

### 4.1 先查本机是否已有

```bash
command -v mino-scout
mino-scout
mino-scout probe
```

已有且 `probe` 能看到目标平台设备 → 本节完成，跳到门禁 5。
否则进入 4.2。

缺少 `mino-scout` 时先把“将在本机安装 Scout、注册服务并连接当前账号”的影响告诉用户，并明确询问是否安装。用户拒绝就停止；不要自行申请安装 token，也不要改为让用户手工复制命令。

### 4.2 同机安装（MCP 申请命令 → 确认 → 执行）

不要让用户去 Workbench 抄命令，也不要让用户把命令贴回给你。

1. 识别本机 OS（`darwin` / `linux` / `win32`）。
2. 调 MCP **`scout_install_token`**（对应 `POST /runtime/nodes/install-token`）：拿到 `install_id`、`expires_at`、各系统 `commands`。
3. 向用户说明：将在本机安装 Scout 并注册系统服务、连到当前账号；**不要**在对话里复述 token 或完整命令原文。
4. 取出与本机 OS 匹配的那条命令，提交本机执行；由客户端**确认弹窗**让用户同意后再跑。用户拒绝则停止，不要改走「请粘贴命令」。
5. 用 `install_id` 查安装状态（若 MCP 提供查询；否则 `scout_list` + 本机 CLI）直到节点出现。
6. 本机验收：

```bash
mino-scout
mino-scout probe
```

7. MCP：`scout_list` 节点 `online`；`device_list` 对照设备。
8. 渠道程序（节点在线后，MCP）：

| 要测的 | 调用 |
|---|---|
| Web | `node_channel_program(node_id, tool_id=chromium, action=install)` |
| Android 键盘输入 | `node_channel_program(..., tool_id=adb.keyboard)` |
| iOS | `node_channel_program(..., tool_id=appium)` |
| 飞书 / Meego CLI | `plugin_install(node_id, plugin=cli.feishu 或 cli.meego)` |

先 `plugin_status(node_id)`；缺什么装什么。`operation_id` 重试沿用同一个。
其余本机依赖（`adb`、WDA、macOS 录屏 / 辅助功能）缺了告诉用户去系统设置授权，**不要改 Scout 配置文件**。

### 4.3 设备在另一台电脑

在**那台电脑**上由那边的 agent 走 4.2；你这边只确认 `scout_list` / `device_list`。不要把安装凭证贴进聊天让用户手抄。

通过后告诉用户：「Scout 已就绪，下一步配置项目与脚本仓。」

---

## 门禁 5：项目 → 脚本仓 → 应用（固定顺序）

**禁止跳步。禁止用户未要时新建远程 Git 仓。**
每一步开始前说清要做什么、需要用户确认什么。

### 5.1 项目

1. `project_list` 看是否已有目标项目。
2. 没有：复述名称（和可选说明）→ 用户确认后调 **`project_create(name, description?)`** → 记下 `project_id`。
3. 告诉用户项目已选定。

### 5.2 脚本仓绑定

一次问清：脚本仓 **Git URL**、分支名。
用户只说「建项目 / 配应用」→ 只问仓地址，不要 `gh repo create`。
仅当用户明确要求新建远程仓时，先复述名字与可见性，得同意后再建。
私有仓：本机与 Scout 所在机都要有 git 凭据；Nexus 不存令牌。

```text
project_script_repo_set(project_id, url, branch)
```

确认：`project_list` 出现 `repo_url` / `repo_branch`。
本地：`git clone`（或打开已有检出）**这个 URL**，后续只在该工作副本改文件、commit、push。

### 5.3 环境与应用身份

问清并复述确认：

| 项 | 说明 |
|---|---|
| 环境名 | 与项目一致，常见 `test` / `pre` / `prod` |
| 每个应用一条 | 一平台一 key（如 `baidu_android`、`baidu_web`） |
| 身份字段 | Android `package`；iOS `bundle_id`；Web `url` |

然后按 `repo-config`：

1. 在已绑定仓根写 / 改 `config.yaml`（不写 `app_id` / `project_id`）；
2. 建 `pages/<KEY>/`；
3. `mino-scout check .`；
4. commit + push；
5. `repo_apps_sync(...)`（不要传 `otp`）；
6. `repo_apps_get` 确认。

**不要**只调 `app_create` 就说完成。

### 5.4 需求与用例（写脚本前先弄清关系）

| | 需求 requirement | 用例 case |
|---|---|---|
| 是什么 | 一块要测的功能 / 文档范围 | 该范围内**一条**可执行检查 |
| Nexus | `requirement_save` 登记：`requirement_id`、标题、`source_url` | 一般不存步骤正文；靠脚本仓文件 |
| 磁盘 | 目录 `tests/<requirement_id>/` | `.py` 实现声明 `CASE_SOURCE`；执行 Scout 固定快照，YAML 仅旧仓兼容 |
| 列表工具 | `case_list` / `requirement_list` 返回已登记需求的 id、名称、链接 | 用来知道「测哪块、原文在哪」 |

流程：`brief-test` 锁定环境、测试端和本次范围 → `requirement_save` → `analyze-test-case` 读取完整原文并固定快照 → 编写可复用 Python 用例。
**列表接口不提供用例步骤正文**；原文在外部维护，Python CASE_SOURCE 指向实际来源，脚本用 source_ref 关联执行快照。执行 Scout 保存本次快照与完整记录，Nexus 保存任务和状态索引。

---

## 本节完成态

- [ ] `AGENTS.md`：Mino 路由策略为 `current`
- [ ] MCP：`agent_guide` / `project_list` 可用
- [ ] CLI：`mino-scout` / `probe` 正常，目标设备可见
- [ ] 项目存在且 `repo_url` / `repo_branch` 已设
- [ ] `repo_apps_get` 能看到应用身份字段
- [ ] 本地工作副本的 `git remote` 就是该项目绑定的脚本仓

之后：`brief-test` → `analyze-test-case` → `write-test-cases` → `check-test-cases` → `run-test-cases`。
技能更新见 `update-skills`。
