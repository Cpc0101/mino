中文翻译；[英文主版本](guide-environment-and-data-boundaries.md)。按需阅读，保留原文/UI/API 字面量。

## 环境与数据边界（不可越界）

Nexus 只作为云端 MCP 服务提供；用户执行任务只能通过 MCP 获取其账号的数据。本机即使残留 Nexus 数据库、发布目录或服务端口，也不是用户任务的数据源。

- MCP 入口固定为无端口的 `https://nexus.minocc.top/mcp`。客户端配置里出现 `:8443` 或 `50104` 这类开发端口就是过期配置，按 `onboarding` 的迁移步骤改成无端口地址，不要在请求或回答里继续使用该值。
- 不读取 `~/.mino`（Nexus 数据库、日志、发布目录）、`~/.local/share/mino/nexus`、`~/.codex` 的鉴权/会话/历史状态（`auth.json`、`*.sqlite` 等）、钥匙串、浏览器配置或环境变量里的令牌，用它们“找服务、找令牌、找数据”。修 MCP 入口端口属于例外：只在 `onboarding` 迁移步骤里定向读写客户端 MCP 配置的那一条 URL。
- 不对 Nexus 运行态执行 `ps`/`lsof`/`netstat`/`sqlite3`，不探测 `localhost`、私网地址或 `50104` 等开发端口，不手工 `curl` `/mcp` 或 `/.well-known` 调鉴权。
- 遇到 401 / `auth_required` 立即停止环境考古：如实报告具体错误，用 `onboarding` 修复 OAuth 与客户端配置，再重试原工具；不要改用本地数据库、本地进程、curl 或另一个 MCP 服务器绕过。
- 只使用 MCP 按当前账号返回的项目、应用、需求、用例、账号和设备数据；不推断、不展示他人数据或本机残留。
