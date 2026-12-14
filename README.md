# Mino

**面向 AI Coding Agent 的跨端真机 / 桌面确定性验证底座（Web / iOS / Android / Desktop）。**

让 AI Agent 写完业务代码后，直接通过 **9 个 MCP 黄金原语**、**`@mino/test` 一行代码 SDK** 与 **CCG Fabric + 无状态 `mino-runner`**，在真实浏览器、iOS/Android 真机或 macOS/Windows 桌面上按固定 Git SHA 确定性执行标准 Playwright / Appium 用例，并将逐条 `expect(...)` 断言、失败截图与 Playwright Trace 集中存证到 COS 与 [MinoWorkbench](https://workbench.minocc.top)。

---

## 核心架构

| 组件 | 职责 |
|---|---|
| **MinoNexus** (`https://nexus.minocc.top/mcp`) | 云端控制与资产中枢：默认暴露 **9 个 MCP 黄金原语**（`MINO_MCP_TOOL_MODE=golden`），管理项目、环境、账号池租约、OTP、加密登录态快照与 COS 集中存证 |
| **CCG Fabric (`ccg`)** | 分布式设备与桌面执行面：跨节点托管 Web / iOS / Android / Desktop（`local:desktop-1` 独占 GUI 租约与实时投屏），通过 E2EE RPC 派发任务 |
| **`mino-runner`** | 无状态原生 Playwright / Appium 执行器：按固定 40 位 Git SHA 检出隔离工作树，缓存 `package-lock.json` 依赖，执行用例并直传/代理上传 COS 产物，退出即清理 |
| **`mino-radar`** | 本地零依赖飞书群监控与分诊守护进程（Python 3.11+ 标准库）：通过本机 `lark-cli` 消费群消息并落本地 SQLite 账本，本机过滤噪音并仅将提炼后的需求进度、缺陷或测试触发同步至 MinoNexus |
| **`@mino/test` SDK** | 面向 Playwright 的一行接入 SDK：自动完成账号租约、加密 Web 登录态复用、OTP 获取与污染账号隔离 |
| **MinoWorkbench** (`https://workbench.minocc.top`) | 轻量报告与资产工作台：实时展示执行进度、逐条 `expect(...)` 断言结果与 COS 截图 / Trace，不依赖执行节点持续在线 |

---

## 9 个 MCP 黄金原语

MinoNexus 默认运行在 **`MINO_MCP_TOOL_MODE=golden`** 模式，开箱直接提供 9 个高频原语，无需前置任务看板或工具发现仪式（多源需求锁定、飞书/Meegle 表格回写与质量基线等企业工作流按需通过 `MINO_MCP_TOOL_MODE=progressive` 或 `full` 启用）：

| 工具名 | 分类 | 用途 |
|---|---|---|
| `agent_guide` | 发现 | 按需读取服务端能力、边界规则与当前 MCP 模式 |
| `project_list` | 控制面 | 查看已绑定项目、脚本仓库 URL、分支与环境列表 |
| `fabric_devices` | 执行 | 查询在线的 CCG Fabric 目标（Web / iOS / Android / Desktop `local:desktop-1`）及租约状态 |
| `fabric_run` | 执行 | 按固定 40 位 Git SHA 派发正式 `mino-runner` 执行任务 |
| `fabric_run_status` | 存证 | 轮询任务状态，读取逐条 `expect(...)` 断言、错误堆栈、COS 产物与 Workbench 报告链接 |
| `fabric_runs_list` | 恢复 | 查询近期或在途执行记录，避免超时或续接时重复派单 |
| `fabric_run_cancel` | 控制 | 在用户明确要求取消时中止在途执行 |
| `resource_account_list` | 账号池 | 查看项目测试账号、角色与当前租约状态（严禁在 Git 硬编码密钥） |
| `resource_account_otp` | 账号池 | 获取已租用测试账号的实时 OTP / TOTP 验证码 |

---

## `@mino/test` 一行代码接入账号池 + OTP + 登录态缓存

在脚本仓库 `native/` 下直接从 `@mino/test` 导入 `test` 与 `expect`，无需手写密钥管理、邮箱解析或 Cookie 持久化：

```ts
import { test, expect } from '@mino/test';

test('LOGIN-01: 成员登录并进入控制台', async ({ page, mino }) => {
  // 一行复用加密登录态快照；若未缓存或已失效，自动租用角色账号并执行一次 login
  const { account } = await mino.auth(page, {
    role: 'member',
    login: async (acc) => {
      await page.goto(`${process.env.BASE_URL}/login`);
      await page.getByLabel('邮箱').fill(acc.email || acc.username);
      await page.getByLabel('密码').fill(acc.password);
      await page.getByRole('button', { name: '下一步' }).click();
      const { code } = await mino.otp({ accountId: acc.accountId });
      await page.getByLabel('验证码').fill(code);
      await page.getByRole('button', { name: '登录' }).click();
    },
  });

  await page.goto(`${process.env.BASE_URL}/dashboard`);
  if (await page.getByText('账号已冻结').isVisible()) {
    await mino.markTainted(account, 'staging 账号被冻结');
    throw new Error('Test account tainted');
  }
  await expect(page.getByRole('heading', { name: '控制台' })).toBeVisible();
});
```

核心 SDK 方法：
- `mino.auth(page, { role, login })`：按角色租用账号、优先恢复加密 Web 登录态快照，失效时执行一次 `login` 并刷新快照；
- `mino.account({ role })`：直接租用账号（适用于 API / 移动端 / 桌面端用例）；
- `mino.otp(account)`：通过 Nexus 实时获取该租用账号的 OTP / TOTP 验证码；
- `mino.markTainted(account, reason)`：标记异常/封禁账号进入隔离池，避免后续用例反复踩坑；
- `mino.release(account)`：提前释放账号租约（用例结束时也会自动释放）。

---

## 5 分钟快速开始

### 1. 接入 MCP（9 个黄金原语开箱即用）

1. 在 [MinoWorkbench](https://workbench.minocc.top/register) 注册或登录账号；
2. 将标准无端口 MCP 地址添加到你的 AI 客户端，并在浏览器完成 OAuth 授权：

```bash
claude mcp add --transport http mino 'https://nexus.minocc.top/mcp'
```

```json
{
  "mcpServers": {
    "mino": {
      "type": "http",
      "url": "https://nexus.minocc.top/mcp"
    }
  }
}
```

3. 刷新 MCP 后调用 `agent_guide` 和 `project_list` 确认连通。

### 2. 安装 `mino-runner` 并核对目标设备

在连接测试设备或运行桌面/浏览器测试的主机上安装 `mino-runner`（Python 3.11+，零第三方 Python 依赖）：

```bash
curl -fsSL https://raw.githubusercontent.com/Cpc0101/mino/main/runner/install.sh | bash
mino-runner check --json
```

确认执行机上的 CCG Fabric (`ccg`) 已配对在线，再通过 MCP 调用 `fabric_devices` 核对目标（Web、iOS、Android 或桌面 `local:desktop-1`）在线可用。

### 3. 编写第一条原生用例并执行 `fabric_run`

1. 在已绑定的脚本仓库中维护 `native/package.json`、`native/package-lock.json` 与 1:1 命名的 `native/tests/<CASE_ID>.spec.ts`（使用 `@playwright/test` + `@mino/test`）；
2. 本地可选预检（本地预检不计为正式 PASS）：
   ```bash
   mino-runner run --run-id local-check --repo "$PWD" --sha "$(git rev-parse HEAD)" \
     --platform web --cases LOGIN-01
   ```
3. 提交并推送获取固定 **40 位 Git SHA**，通过 MCP 调用 `fabric_run` 派发正式执行，再通过 `fabric_run_status` 查看逐条 `expect(...)` 断言、COS 截图/Trace 与 Workbench 报告链接。

> **诚实 PASS 原则**：仅当正式 `fabric_run` 终态 `framework_status == "completed"`、存在真实 `expect(...)` 断言通过且 COS 存证完整时才判定 PASS；接单成功、排队状态、跳过用例或本地 dry-run 均不算通过。

---

## 仓库目录结构

```text
mino/
├── radar/       # 本地零依赖 mino-radar 飞书群监控与分诊 CLI（Python 3.11+，本地 SQLite 账本 + Nexus 看板/执行同步）
├── runner/      # 无状态 mino-runner CLI（Python 3.11+，Web / iOS / Android / Desktop 执行与 COS 上传）
├── sdk/         # @mino/test TypeScript SDK（账号池租约、OTP、加密 Web 登录态快照、污染标记）
└── skills/      # 面向 AI Agent 的标准 Skill 集合（每个技能一个目录，入口 SKILL.md，仅维护英文版）
```

### `radar/` 本地飞书群监控与分诊 (`mino-radar`)

`mino-radar` 100% 运行在用户本机（仅依赖 Python 3.11+ 标准库），原始公司飞书消息留在本机 `~/.local/share/mino/radar.db`，不给云端 MinoNexus 增加噪音与负载：

```bash
curl -fsSL https://raw.githubusercontent.com/Cpc0101/mino/main/radar/install.sh | bash
mino-radar init --project-id proj_xxx --chat-id oc_xxx
mino-radar check --json
mino-radar watch
```

- 通过官方 `lark-cli event consume im.message.receive_v1`（或 `--source stdin`）消费群消息，自动重连；
- 本地三层漏斗过滤 `收到`/`OK`/`+1`/表情/机器人噪音（0 次 Nexus HTTP 调用），CN/EN 规则引擎覆盖 5 类意图与 10 个交付阶段，支持可选本地 OpenAI 兼容 LLM 并自动回退规则；
- 默认 `confirm` 模式下待确认的提测/复测请求保留在本地收件箱，通过 `mino-radar inbox`、`mino-radar approve <id> [--run]` 或 `mino-radar dismiss <id>` 处理。详见 [radar/README.md](radar/README.md)。

### 核心技能一览

| 技能 | 说明 |
|---|---|
| `mino` | **Golden Path 入口**：意图分流（开发/运维不触发 QA）、9 个黄金原语与 3 步闭环 |
| `onboarding` | 5 分钟快速接入：MCP OAuth、`mino-runner` + CCG Fabric、首条 `fabric_run` |
| `overview` | 整体架构与组件职责（MinoNexus、CCG Fabric、`mino-runner`、`@mino/test`、Workbench） |
| `repo-config` | 脚本仓库 `native/` 结构、`package-lock.json` 与应用/环境配置 |
| `write-test-cases` | 使用 Playwright / Appium + `@mino/test` 编写 1:1 确定性用例 |
| `check-test-cases` | 推送前静态检查、1:1 文件名/锁文件与本地 `mino-runner` 就绪校验 |
| `run-test-cases` | `fabric_devices` → `fabric_runs_list` → `fabric_run` → `fabric_run_status` 正式执行与实证报告 |
| `update-skills` | 安装或更新 Codex / Cursor / Claude 客户端的 Mino Skill（复制目录，不软链） |

> 另包含面向企业多源工作流模式（`MINO_MCP_TOOL_MODE=progressive`）的按需子技能：`brief-test`、`analyze-test-case`、`design-test-cases`、`product-context`、`tool-knowledge`、`quality-standards`、`retain-test-knowledge`。

### 安装 Skill 到本地 AI 客户端

可直接对 Agent 说：

> 帮我从 https://github.com/Cpc0101/mino.git 安装 Mino Skill（复制目录，不要软链），再按 `onboarding` 带我 5 分钟跑通第一条 `fabric_run`。

`skills/` 目录统一仅维护英文 `SKILL.md`（回复仍使用用户语言，业务标识与 API 字面量保持原文）。目录名与 `SKILL.md` 的 `name` 一一对应。详细能力矩阵见 [CAPABILITY_COVERAGE.md](CAPABILITY_COVERAGE.md)，变更记录见 [CHANGELOG.md](CHANGELOG.md)。
