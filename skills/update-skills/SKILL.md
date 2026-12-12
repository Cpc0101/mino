---
name: update-skills
description: Check or consentedly install/update Mino skills, Scout releases, and persistent routing for Codex/Cursor or an explicitly used Claude client. Use for update/reinstall/version requests or preflight updates; maintenance does not create a business test workflow.
---

# Skill updates and Scout release checks

Source: https://github.com/Cpc0101/mino.git, skills/ with root VERSION/CHANGELOG.md.

## Read-only preflight

```bash
python3 "<mino-skill-dir>/scripts/check_updates.py" --json
```

Inspect per-root/per-Scout current/latest/state and top-level overall_state: current/update_available/action_required/unknown/not_installed. unknown/check_complete=false means failed verification, not latest.

For consent_required=true, use each consent_actions question/impact/stable ID. Skill/Scout/AGENTS.md updates change persistent local state: obtain explicit consent, then the agent executes approved commands, with independent client permission dialogs if applicable. Preserve unapproved actions.

- update_skill/update_scout/install_routing_policy: execute returned structured command; fixed Scout build/release only.
- install_scout: ask first, then onboarding MCP scout_install_token and matching installer; no credential exposure.
- resolve_conflict/repair_error: read-only diagnosis/explanation, no deleted partial markers/overwrites/invented installers.

## Authorized self-update

An explicit update/self-update request already approves its stated scope: explain the impact and execute, not another permission question. Enable ongoing updates only when the user requests them:

```bash
python3 "<mino-skill-dir>/scripts/self_update.py" enable
python3 "<mino-skill-dir>/scripts/self_update.py" run --refresh
python3 "<mino-skill-dir>/scripts/self_update.py" status
python3 "<mino-skill-dir>/scripts/self_update.py" disable
```

`enable --components skills,scout,routing,hooks` snapshots only already installed components and exact managed paths in the OS user's config directory (`mino/self-update.json`). Enable only requested components. `check_updates.py` remains read-only and splits policy-authorized `automatic_actions` from `consent_actions`. `run` shares one official source checkout across roots, installs real directories, refreshes existing managed hooks/routing from updated sources, and checks actual versions again. Missing installs, new client roots, conflicts, unknown states and downgrades are never silently approved. No policy means check-only. Unrelated skills, client auth and task recovery records are preserved. New sessions load instructions; the updater never activates QA or trusts hooks for the user.

The CLI update requires a stopped installed node. A running node is not proof that it is idle: never stop it to make the CLI accept an update. The runner returns a fixed `next_tool`; discover its current MCP schema, match scout_list to the local CLI node identity, and submit scout_update once with the exact operation/build/release. Query only scout_update_status for that operation. The server waits for idle and fences new admissions without interrupting existing tasks. On ordinary QA startup, defer busy-node maintenance rather than queue a hold ahead of testing; explicit maintenance can queue the bounded idle wait. Write original MCP `data` to workspace JSON, then run `self_update.py record-scout --file <file>`; mismatched identities and unverified running builds are rejected. Pending/unknown operations are not up to date. A previous unresolved operation returns status-only even if another release appears. For `needs_operator`, retain the original receipt, stop automatic polling and report the required reconciliation; do not invent a fresh operation. If the operator explicitly requests reconciliation and the original status reports `can_reconcile_unstarted=true`, use the deployed MCP `scout_update_reconcile_unstarted` once with the original node and operation IDs and read back that operation. A verified unstarted fence means the install did not run, not update success. After a manually repaired CLI update use `self_update.py reconcile-local` once; for an MCP update read the original operation via `scout_update_status` and `record-scout`. A CLI status wait does not lock out receipt recording or policy changes. Failed local updates retain their original operation; do not delete locks, force recovery or invent a replacement ID.

## Real directories, not symlinks

Do not symlink installed skills to local business/source repositories. Clone the official GitHub source once, validate, and copy real directories/files. install_skills.py rejects source/root symlinks.

| Client | Root |
|---|---|
| Codex | CODEX_HOME/skills, default ~/.codex/skills |
| Cursor | ~/.cursor/skills |
| Claude, only when requested/used | ~/.claude/skills |

Use preflight's command after approval. Equivalent example:

```bash
python3 "$HOME/.codex/skills/mino/scripts/install_skills.py" \
  --root "$HOME/.codex/skills" \
  --ref main \
  --expected-version "<preflight latest>"
```

Installer clones temporarily, checks VERSION, copies skills/* as real directories, and preserves third-party skills. expected-version prevents moving-remote races. Report actual changelog changes and new-session loading. Installed copies contain English files only; `SKILL-zh.md`/`*-zh.md` remain source-only translations and are omitted, with links to them removed.

Installed 0.1.18 or earlier may lack the installer: after consent clone the official source temporarily and run its install_skills.py --source-dir <clone> --root <root>. The agent executes it, not manual user commands. Subsequent upgrades use normal preflight actions.

## Persistent routing

Soft skills/MCP initialize.instructions are not guaranteed tool removal. The managed AGENTS.md installer replaces only mino-routing start/end content, preserving unrelated rules.

```bash
python3 "$DEST/mino/scripts/install_routing_policy.py" --check
```

current: no write. missing/outdated: explain cross-session routing and ask using consent_actions before --apply. conflict: stop/preserve file and diagnose, not delete markers. Use --path only for a confirmed AGENTS.md-reading client/project rule file; do not pretend Cursor/Claude compatibility with other rule formats. New sessions load changes; current routing still applies.

```bash
python3 "$DEST/mino/scripts/install_routing_policy.py" --apply
```

Default CODEX_HOME/AGENTS.md or ~/.codex/AGENTS.md. Agent performs approved writes. Optional hook updates are also separate consented persistent changes; never activate testing merely because hooks are installed.

## Scout

```bash
mino-scout update-check
```

Only update_available=true establishes an available update. Preserve returned build_id/release_tag. On an idle formally installed node after consent:

```bash
mino-scout update --operation-id <stable-operation-id> --release-tag <release_tag> --build-id <build_id>
```

Do not force-stop executing nodes, delete locks, replay device actions, or treat offline/unknown as failure. Use update-status <operation-id> and the Scout repository's docs/PACKAGING.md.

## Versions and maintenance

Read actual installed-root VERSION/CHANGELOG, not the local development repository unless source maintenance is explicitly requested. For wrong instructions: follow facts and preserve user intent, do not permanently patch installed copies; record skill/section/original/actual behavior/nonsecret evidence for the source maintainer. Do not continue a blocked task just to avoid reporting failure.

Maintainers edit source, update VERSION/CHANGELOG, verify, and publish only when requested. Keep each skill focused, evolving lists runtime-derived, and descriptions explicit about triggers/non-testing exclusions. Ordinary skill-repository development/checks do not start business QA or require Scout installs.

### Expired original Scout update

An expired receipt must not cause an endless `scout_update_status` loop or
a replacement operation. Recover its complete original native MCP receipt
first. When the deployed `scout_update` tool schema explicitly supports
`resume_expired_deadline`, save that selected schema object and pass
`self_update.py run --scout-update-schema <tool-schema.json>`. Execute only
the exact returned same-operation handoff and record its original result.
The client allows one bounded recovery with the original deadline CAS token,
only while Scout authorization remains enabled, all original fixed params
are present, and the server explicitly confirms no dispatch and no hold.
Missing/old schema, incomplete evidence, unknown results or a second expiry
are blocked, never permission to renew indefinitely or change the target.

See [expired recovery contract and release receipts](../mino/references/expired-scout-recovery.md).
