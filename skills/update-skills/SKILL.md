---
name: update-skills
description: Check or consentedly install/update Mino skills, Scout releases, and persistent routing for Codex/Cursor or an explicitly used Claude client. Use for update/reinstall/version requests or preflight updates; maintenance does not create a business test workflow.
---

# Skill updates and Scout release checks

[中文翻译](SKILL-zh.md). Source: https://github.com/Cpc0101/mino.git, skills/ with root VERSION/CHANGELOG.md.

## Read-only preflight

```bash
python3 "<mino-skill-dir>/scripts/check_updates.py" --json
```

Inspect per-root/per-Scout current/latest/state and top-level overall_state: current/update_available/action_required/unknown/not_installed. unknown/check_complete=false means failed verification, not latest.

For consent_required=true, use each consent_actions question/impact/stable ID. Skill/Scout/AGENTS.md updates change persistent local state: obtain explicit consent, then the agent executes approved commands, with independent client permission dialogs if applicable. Preserve unapproved actions.

- update_skill/update_scout/install_routing_policy: execute returned structured command; fixed Scout build/release only.
- install_scout: ask first, then onboarding MCP scout_install_token and matching installer; no credential exposure.
- resolve_conflict/repair_error: read-only diagnosis/explanation, no deleted partial markers/overwrites/invented installers.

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
