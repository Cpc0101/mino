## First Mino workflow in a new session (non-blocking preflight)

Update/version maintenance must **not** slow down the first business action of a QA session.

1. **Cross-session local TTL cache (24h)**:
   - `check_updates.py` caches complete checks locally across sessions for 24 hours keyed by local installation fingerprint (`skills` + `mino-scout` + hooks + routing policy).
   - For fast QA startup, use the non-blocking cache check (or skip update checks altogether until explicit maintenance / compatibility error):
     ```bash
     python3 "<mino-skill-dir>/scripts/check_updates.py" --json --cached-only
     ```
   - If the cache is fresh, it returns immediately (`< 10ms`) with `cache_hit=true` and the original `checked_at`. If expired or missing, it returns immediately with `maintenance="deferred"` and `check_complete=false` — **do not block** on GitHub/release network requests before starting business work, and never misreport unchecked maintenance as up to date.
   - Run a live network check (`python3 "<mino-skill-dir>/scripts/check_updates.py" --json --refresh`) only when the user explicitly requests update/maintenance, during onboarding, or when a runtime/version incompatibility error occurs.

2. **Consent and authorized maintenance**:
   - Never install or update without authorization. An explicit update request approves its stated components; an explicitly enabled `self_update.py` policy covers only its recorded existing components/paths.
   - For `consent_required=true`, present `consent_actions[].question` and `impact`; execute approved actions directly rather than asking the user to copy commands or edit `AGENTS.md` manually.
   - Skill updates validate the target version and reject symlinks, then require a new session. Scout updates use fixed `build_id`/`release_tag` and MCP `scout_update`/`scout_update_status` (never CLI stop); defer busy-node maintenance during ordinary QA.
   - Missing Scout requires approval before requesting MCP `scout_install_token`; never expose or store the one-time token. See [maintenance](../../update-skills/SKILL.md).

3. **Routing policy and hooks**:
   - `install_routing_policy.py --check` and `install_codex_guard.py --check` verify persistent routing and optional user-level hooks without modifying files. Ask before `--apply`; hooks require a new session and `/hooks` trust.
   - With trusted hooks, explicit formal write tools (`agent_task_start`, `agent_workflow_init`, `agent_workflow_start`, formal `case_run`) auto-bind the active QA guard; idle/non-QA turns exit via fast-path with zero prompt injection.

4. **Single-call Tier 2 readiness**:
   - For formal Tier 2 QA, pass `include_readiness=true` to `agent_task_start` to register the task and retrieve online Scouts/devices in one round-trip, instead of running separate `agent_guide` + `agent_task_start` + `agent_task_event(startup_delivered=true)` calls.
   - Call `agent_guide` directly only when you need detailed contracts/sections not yet cached. If MCP is unconfigured or returns auth failure, use `onboarding` instead of substituting another tool.

## Required dependencies versus optional maintenance

An available or unchecked update is not an unavailable runtime. Verify actual required MCP/Scout dependencies and proceed when they work. Report `unknown` / `deferred` checks honestly.
