# Native Cursor and Claude guards

This installation is local maintenance, not a business QA task. It never arms a testing session. Preserve third-party settings, instructions, existing hooks and original recovery receipts.

## Install and verify

```bash
python3 "<mino-skill>/scripts/install_native_guard.py" --client cursor --apply
python3 "<mino-skill>/scripts/install_native_guard.py" --client cursor --check
python3 "<mino-skill>/scripts/install_native_guard.py" --client claude --apply
python3 "<mino-skill>/scripts/install_native_guard.py" --client claude --check
```

Claude uses user-scope `~/.claude/CLAUDE.md` and native hooks in `~/.claude/settings.json`. Cursor uses user-scope `~/.cursor/hooks.json`; `sessionStart.additional_context` loads the managed routing file `~/.cursor/mino-routing.md` across projects. This does not pretend that Cursor reads a global AGENTS.md or that an arbitrary global `.mdc` file is a User Rule. Existing instructions and non-Mino hook entries are retained; original changed settings/instructions have hash-addressed backups under the client's `mino-guard/backups`.

Each client owns an isolated `mino-guard/engine.json` plus `mino-guard/hooks` state directory. This internal engine configuration is not installed as a native client's hook schema. The adapter normalizes native event names, tool names, MCP parameters/results, session IDs and outputs. Cursor always receives schema-valid permission/continue responses; Claude receives its native hookSpecificOutput/decision format. Real session identity comes from callbacks, not transcript/auth/history discovery.

Only after explicitly classifying a business QA request, use the absolute installer command injected by the native hook with `--client cursor|claude --activate-startup-session <real-session-id> --profile testing|execute-only`. After verifying the workflow, promote with `--activate-session`, the exact `--workflow-id`, original task ID when known and correct profile. A real startup blocker uses `--checkpoint-startup-session` with `--reason`, `--next-action` and one or more `--evidence` references. Ordinary development/real-device validation uses normal tools without activation. Task switching uses `--deactivate-session`; it preserves remote runs and unknown-write recovery.

For `agent_context.py`, pass `--hooks-path <client-home>/mino-guard/engine.json`; for QA cached preflight, pass `--session-cache-dir <client-home>/mino-guard/hooks`. Never use Codex's default state from Cursor/Claude.

## Native differences

- Claude supports SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PreCompact, PostCompact and Stop. Its Stop decision directly blocks completion; its last_assistant_message is supplied by the callback.
- Cursor beforeSubmitPrompt only accepts continue/user_message, so it detaches state without pretending to inject context there. SessionStart injects persistent routing and postToolUse provides a turn identity reminder. A changed generation also detaches residual state if a prompt callback was missed.
- Cursor stop uses followup_message, not Claude's decision:block. The adapter retains only a short-lived SHA-256 of its own pending follow-up and consumes it once, preserving that exact guard-generated continuation while real user messages detach. Aborted/error stops never enqueue follow-ups. afterAgentResponse supplies the bounded current answer for checkpoint acknowledgment; no transcript is read.
- Cursor's MCP-specific callbacks carry server identity and original JSON result; generic postToolUse does not double-count the same MCP response. Shell/native browser UI bypass checks apply only to an active explicit QA binding.
- Installing or checking files does not prove that an already-running client has loaded or trusted them. Cursor sessionStart is fire-and-forget; it is context injection, not a synchronous startup gate. User hooks do not apply to Cursor cloud agents. Native event simulation is not live-client or Scout business evidence.

Primary schema references, checked 2026-12-06: https://cursor.com/docs/agent/hooks and https://code.claude.com/docs/en/hooks.md; user instruction scope: https://code.claude.com/docs/en/memory.md. Client callbacks/configuration, not shared names alone, establish compatibility.
