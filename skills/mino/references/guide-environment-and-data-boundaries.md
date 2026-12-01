## Environment and data boundaries

[中文参考](guide-environment-and-data-boundaries-zh.md). English is the maintained agent reference.

Nexus is a cloud MCP service. The user's machine runs Scout; residual local Nexus databases, release directories, or ports are not task data sources.

- Use the portless endpoint `https://nexus.minocc.top/mcp`. A client URL with `:8443` or a development port is stale; migrate only that MCP URL using `onboarding`, and do not reuse it.
- Do not discover servers/tokens/data by reading `~/.mino`, `~/.local/share/mino/nexus`, `.codex` auth/session/history (`auth.json`, SQLite files), keychains, browser stores, or token environment dumps. The only exception is targeted editing of that stale MCP client URL in the onboarding migration.
- Do not inspect Nexus runtime with `ps`/`lsof`/`netstat`/`sqlite3`, probe localhost/private hosts/development ports such as `50104`, or manually call `/mcp` or `/.well-known` for authentication debugging.
- On 401/`auth_required`, report the actual error and repair OAuth/client configuration using `onboarding`; then retry the original tool. Do not substitute a local database/process, curl, or another server.
- Use only projects/apps/requirements/cases/accounts/devices returned for the current account by MCP; do not infer or expose other users' data or residual machine data.
