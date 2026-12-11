# Delivery and script publication

This contract applies to requested business-test script work, not ordinary product/skill-repository development. Reclassify new requests before recovery; old workflow state must not take over development.

## Current activity is not a final result

After compaction/resume/long local work, recover original agent_task_get/coverage/linked runs only while continuing that test task. Reuse task/workflow/actual workspace. Probes stay inside the bound authoring workspace; do not infer execution revision from chat cwd, a same-name repository, current HEAD, or file count.

- Commentary reports verified actions/blockers; sustained execution uses factual heartbeats around every 60 seconds.
- Read incremental/small necessary evidence, not repeated full source/events without new facts. Fix admission script errors before retrying; no new session/request bypass.
- Compaction is not task completion. Continue authorized progress; if this turn must end, save/read back agent_workflow_report(final=false) and deliver actual phase results, not future plans.
- State scope/environment, completed actions, verified/unverified IDs, last task/session/request/blocker, report reference, and commit/remote verification. Zero formal cases means formal verification 0/N and no business conclusion.
- Session alive, command active, fragment terminal, formal assertion, and resource release are five separate facts. ready+active_command=null is idle, not continuously RUNNING. Attribute blocked/failed commands by request_id, not product defect. Open sessions may retain leases; no automatic cancel/release/unknown-write replay.
- Tool/report/local-log output is not a visible receipt. Send results visibly before recording delivery. Server gates cannot guarantee the external client never ends with a plan; do not claim a universal final-response interceptor.

## Publish each owned script batch

Each pages/flows/tests/config batch—including one repair—requires checks/selective commit/push/full remote SHA verification within the requested script-delivery scope, not deferred accumulation.

1. Obtain or confirm the isolated authoring worktree with `scripts/authoring_workspace.py ensure --project-id <id> --repo-url <url> --branch <base_branch> --task <task_key>` (base bare repo + per-task worktree under `~/.mino/authoring/`, never polluting a business source repo in `cwd`). Record actual absolute workspace/branch/HEAD/origin/existing dirty and staged changes before editing. Publish only owned changes; separate other edits even in shared files. No git add . or overwrites.
   Concurrent tasks use separate worktrees/branches (`mino/<task>`). Publication serializes per repository; a failed staging or commit attempt leaves the real index unchanged.
2. Inventory new dependencies/full source. Keep credentials/screenshots/raw networks/one-time probes outside Git. Verify reusable material provenance; never delete user artifacts.
3. mino-scout check --require-cases . must succeed; static success is not business PASS.
4. Review each diff; create repository-relative paths JSON and use installed scripts/publish_repo.py (pass `--project-id <project_id>` when `config.yaml` is changed). It constructs an external HEAD+selected-files candidate tree, checks it independently from unrelated dirty files, rejects staged changes/HEAD drift/invalid paths/common secrets/check failures/files changed during checking, verifies committed hashes/scope, pushes non-force, verifies ls-remote SHA, and—when `config.yaml` is published—automatically runs `mino-scout sync-repo-apps` against that committed SHA. `static_ready` means batch static admission; `formal_ready` stays false.
5. Failed push preserves local commit and reports committed/not published with SHA/reason; if push succeeds but `mino-scout sync-repo-apps` fails, `published=true` and `ok=false` (`published_but_repo_apps_sync_failed`) with the exact sync error. Read remote before retrying; no recreated run or “synced” claim. `published=true` proves verified publication.
6. Confirm `repo_apps_sync.synced=true` in the publish receipt whenever `config.yaml` changed (no manual MCP `repo_apps_sync` needed unless local Scout sync is unavailable). Formal `case_run` pins the verified SHA.

```bash
python3 "<installed-mino>/scripts/publish_repo.py" \
  --repo "<actual-script-workspace>" \
  --project-id "<project_id>" \
  --paths-json "<outside-repo>/reviewed-paths.json" \
  --expected-head "<full-pre-edit-HEAD>" \
  --message "fix: repair observed case assertions" \
  --receipt "<outside-repo>/publish-receipt.json"
```

The agent invokes this tool; it is not an automatic Git hook or takeover of other clients. Common-pattern secret checks do not replace review.

## Explicit backlog recovery

Only when requested, preserve accumulated work on codex/recovery-* using --recovery-reason. Static failure may still permit safe recovery-source publication with fixed title WIP recovery (NOT VERIFIED), formal_ready=false, actual errors/unverified scope. It is not formal admission. Preserve unrelated dirty/staged work; move temporary artifacts only after external hash-verified backup. Do not silently discard historical evidence to clean Git.

## Before ending this test turn

Confirm original task/workflow/environment/source/workspace; visibly send actual terminal/blocker receipts and unexecuted IDs; incomplete work uses phase reports, not completed/testing_closed; distinguish command/session/leases without unauthorized stop/release; owned batch publication has verified SHA or explicit failure; final response contains outcomes/evidence/gaps, not future plans.
