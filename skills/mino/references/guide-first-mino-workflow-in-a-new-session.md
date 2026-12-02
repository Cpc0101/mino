## First Mino workflow in a new session

[中文参考](guide-first-mino-workflow-in-a-new-session-zh.md). English is the maintained agent reference.

1. Run the installed skill's read-only preflight before business operations:

```bash
python3 "<mino-skill-dir>/scripts/check_updates.py" --json
```

It compares local `VERSION` and `mino-scout update-check`, and reports `routing_policy` and `codex_guard`. Read top-level `overall_state`; unavailable network yields `unknown` with `check_complete=false`, not “up to date.” Run once per session, not before every request.

2. If installation/update is needed, ask first and execute after explicit approval:
   - For `consent_required=true`, present each `consent_actions[].question` and `impact`. The agent performs approved actions; never ask the user to copy commands or edit `AGENTS.md` manually.
   - Approval may cover all or selected actions. Preserve unapproved state; OS permission dialogs and this consent gate are separate.
   - Skill updates: run the returned command, copy real directories from GitHub, validate the target version and reject symlinks. Stop business work after the update and request a new session because live reload is not assured.
   - Scout updates: use only the returned fixed `build_id`/`release_tag`, explain stop/replacement and possible execution interruption, then execute after approval. Do not use `latest`, lose running tasks, or replay unknown writes.
   - Missing Scout: ask using the install action before requesting MCP `scout_install_token`; after approval run the matching local OS installer. Never expose/store the one-time credential.
   - For an old CLI without update-check or missing manifest, query MCP `scout_release_meta` and compare `mino-scout status`; if still unverifiable, retain `unknown`.

3. Check persistent routing (or use preflight's result):

```bash
python3 "<mino-skill-dir>/scripts/install_routing_policy.py" --check
```

If not `current`, explain that skill/MCP instructions guide selection while the managed `$CODEX_HOME/AGENTS.md` block (default `~/.codex/AGENTS.md`) persists across sessions. Ask before `--apply`; never silently edit the home directory or require manual copying. Use `--path` for another client's path. Stop on `conflict`, preserving its file. New sessions are normally needed after policy changes.

4. Check `codex_guard`: distinguish guidance from actual tool interception. If not current, explain that the optional user-level hooks intercept known UI/environment bypasses only during explicitly activated test turns; ordinary work is not blocked. Ask before `install_codex_guard.py --apply`. It is reversible, not a sandbox or administrator `requirements.toml`; failing/hosted/special tool paths may bypass it. Start a new Codex session and review/trust the hook in `/hooks`; untrusted hooks are skipped.
5. Call MCP `agent_guide` once (default brief; `detail="full"` only for needed complete rules/extensions). Use the actual tool schema, not remembered names. If MCP is unconfigured, complete `onboarding` first, not a substitute tool.
6. Continue according to the actual MCP/CLI/install need and preflight state. Report `unknown` honestly.

Versions `0.1.15` and earlier lack this unified preflight entry. Use `update-skills` to install `0.1.16+` after approval, then start a new session; the agent executes installation.

Session preflight uses `check_updates.py --json --session-id <real-client-session-id>`. The completed result persists independently of turn activation and context compaction. No session ID means a standalone uncached diagnostic, not a QA startup. `--refresh` is only for explicit maintenance; local skill-version/Scout-binary changes invalidate the cached preflight automatically. A cached `checked_at` is the original observation time, not a new network verification. Completed brief/full guide sections and normalized tool-schema queries are reused through hook receipts in both QA profiles; errors and incomplete checks remain retryable.
