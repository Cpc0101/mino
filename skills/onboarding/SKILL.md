---
name: onboarding
description: Set up Mino registration/OAuth, consented persistent routing and Scout installation, then project, script-repository binding, and app synchronization. Use for first connection, missing MCP/Scout, or requested new nodes/projects; setup alone does not activate business testing.
---

# Onboarding gates

Goal: local Scout online, MCP available, project bound to script Git, apps synchronized. Report each gate's factual outcome/next step briefly. Local Scout uses CLI, cloud control plane MCP, repositories Git.

| Action | Actor |
|---|---|
| Registration/login/OAuth consent | User in browser |
| Installation request/project/repository/app/channel management | Agent through MCP |
| Consented persistent-routing/local installation, probe/check, file editing/push | Agent locally |
| One-time install credential | Installation only; never replies/logs/memory/commits |

Ask about actual screen/OTP problems rather than guessing/retrying. Workbench: https://workbench.minocc.top. Nexus: https://nexus.minocc.top, MCP: https://nexus.minocc.top/mcp.

## Gate 0: explain the path

Read-only preflight/consented persistent routing → registration/login → OAuth/MCP/agent_guide → consented Scout install/verification → project/repository/environment/apps/push/sync. Do not run installers before consent; no config.yaml/formal execution/new remote before prerequisites. Use mino preflight; unknown is not up-to-date. Skill/Scout updates require impact/approval and a new session where needed.

## Gate 1: persistent routing

```bash
python3 "${CODEX_HOME:-$HOME/.codex}/skills/mino/scripts/install_routing_policy.py" --check
```

If not current, explain soft skill/MCP guidance versus the persistent managed AGENTS.md block. Ask with preflight consent_actions question/impact, then run --apply yourself after approval. Do not silently edit home or require manual commands. Preserve conflicts/unrelated content. Default CODEX_HOME/AGENTS.md or ~/.codex/AGENTS.md; use --path for another client only if it actually reads AGENTS.md. Explain new-session loading; current behavioral routing still applies without UI fallback. Then registration/login.

## Gate 2: register/login

User opens https://workbench.minocc.top/register or /login. Password minimum eight characters; do not fill/store it. Confirm Workbench home before MCP setup.

## Gate 3: OAuth/MCP

```bash
claude mcp add --transport http mino 'https://nexus.minocc.top/mcp'
```

```json
{ "mcpServers": { "mino": { "type": "http", "url": "https://nexus.minocc.top/mcp" } } }
```

User logs in/grants browser consent. Refresh MCP/new session: confirm actual Mino tools → agent_guide first → project_list (empty is valid). OAuth records appear at https://workbench.minocc.top/assistant?tab=mcp. Ask the user to complete blocked consent.

### Migrate stale MCP URLs

Only the standard portless 443 endpoint is public. A configured :8443/development address is stale and can propagate wrong authorization resource URLs. Inspect only the current client's Mino URL (claude mcp list or config.toml mcp_servers.mino), change that entry to https://nexus.minocc.top/mcp preserving other fields, reload MCP, verify agent_guide, and reauthorize if needed. This narrowly scoped client-entry repair is the auth-state exception. Do not discover credentials/servers through ~/.mino databases, local Nexus processes, ps/lsof/ports, or manual /mcp/.well-known requests. Then install/verify Scout.

## Gate 4: Scout on the device host

### 4.1 Check existing installation

```bash
command -v mino-scout
mino-scout
mino-scout probe
```

Existing Scout with the target device visible completes this gate. Otherwise explain local installation/service registration/current-account connection and ask for consent BEFORE requesting an install token. Refusal stops installation; do not request credentials or ask for manually copied commands.

### 4.2 Agent-executed installation

1. Determine darwin/linux/win32.
2. After approval, MCP scout_install_token returns install_id/expires_at/OS commands. Never expose token/full installer text in chat.
3. Execute the matching local command under client permissions; any permission refusal stops, not a manual-paste workaround.
4. Query scout_install_status if available, otherwise scout_list/local CLI, until the node appears; use bounded status reads.
5. Verify mino-scout/probe locally and online node/device inventory via MCP.
6. Check plugin_status, then install only missing Scout channel programs through MCP:

| Target | Program/plugin |
|---|---|
| Web | node_channel_program(node_id,tool_id=chromium,action=install) |
| Android keyboard | tool_id=adb.keyboard |
| iOS | tool_id=appium |
| Lark/Meegle/Figma sources | Agent connects using the official native skill from integration_entries; no Scout plugin installation |

Reuse operation_id for retries. Missing OS permissions/dependencies (adb/WDA/screen recording/accessibility) need actual supported setup; do not edit Scout config. Device on another computer: that computer's agent follows the same installation flow; here query only authorized scout/device inventory. Never paste credentials for hand copying.

## Gate 5: project → script repository → apps

No skipped steps or unrequested remote creation. Announce actual work/needed facts.

### 5.1 Project

project_list selects matching project; if creation is requested and absent, establish name/description and call project_create after the user's confirmation, retaining project_id.

### 5.2 Repository

Resolve Git URL/branch once. “Create project/configure apps” does not authorize gh repo create. New remote requires an explicit request and established name/visibility. Private Git credentials belong on agent/Scout hosts, not Nexus.

```text
project_script_repo_set(project_id, url, branch)
```

Confirm repo_url/repo_branch via project_list. Prepare a managed local authoring workspace (base bare repo + isolated task git worktree under `~/.mino/authoring/`, separate from business repos and Scout execution workspaces) via `python3 "<installed-mino>/scripts/authoring_workspace.py" ensure --project-id <project_id> --repo-url <repo_url> --branch <repo_branch> --task <task_key>`; edit/commit/push only that workspace.

### 5.3 Environment/app identity

Establish existing environment names, one key/platform per app, Android package/iOS bundle_id/Web URL. Follow repo-config: config.yaml apps without Nexus IDs → pages/KEY → static checks → `publish_repo.py` commit/push (which automatically runs `mino-scout sync-repo-apps` when `config.yaml` is published; use MCP `repo_apps_sync` only as fallback) → verify returned `repo_apps_sync.synced=true` or `repo_apps_get`. app_create alone is not complete.

### 5.4 Requirements/cases

Requirement is a feature/document scope registered with requirement_save ID/title/source_url; a case is one executable check. tests/requirement_id/case_id.py contains CASE_SOURCE and implementation. New cases do NOT create same-name YAML; YAML is legacy compatibility only. Lists locate requirements/sources, not full case steps. Source is maintained externally and Scout freezes execution snapshots/full records; Nexus keeps task/status indexes.

Testing flow: brief-test → requirement_save → complete source reading/locking via analyze-test-case → reusable Python scripts. Setup itself does not imply permission to run business cases.

## Completed setup

- routing policy current;
- MCP agent_guide/project_list work;
- local Scout/probe and requested devices visible;
- project/repo_url/repo_branch configured;
- repo_apps_get returns actual identities;
- local git remote matches project binding.

For requested testing continue brief-test → analyze-test-case → write-test-cases → check-test-cases → run-test-cases. Updates use update-skills.
