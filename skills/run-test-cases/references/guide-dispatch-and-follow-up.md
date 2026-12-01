## Dispatch and follow-up

[中文参考](guide-dispatch-and-follow-up-zh.md). English is the maintained agent reference.

1. Distinguish local host from device-owning Scout. Local status/probe uses CLI; remote nodes use actual MCP facts. record_api_version=1 is needed for new records; missing capability follows consented node upgrade, not inferred support.
2. repo_apps_get confirms app/revision. Identity-sync gaps use repo-config; missing repository uses onboarding gate 5 repository binding, not new unrelated Git.
3. device_list with app_id/env_profile/required env_surface gets fresh current-account devices. Select executable=true/platform-compatible targets. Report status/busy_task_id/blocking_code/blocked_reason/platform/model/node_name. Respect specified device; unresolved multiple targets need a concrete choice. Web lane capacity is runtime-returned, not hardcoded four slots/empty busy_task_id assumptions. All busy means report owners, not preempt. Isolated resources follow recovery below.
4. Check scout_list/plugin_status and install only needed supported channel programs after matching user intent: Web Chromium; iOS Appium; Android keyboard adb.keyboard. Preserve operation_id, verify status before running, no unrelated plugins.
5. Dispatch fixed pushed SHA, workflow/project/target bindings, and script_targets:

```text
case_run(app_id, sn, revision=<pushed SHA>, workflow_id=<locked workflow>,
         project_id=<matching project>, script_targets=[{requirement_id, case_ids}])
```

requirements are registered with requirement_save; Scout uses host Git credentials, Nexus does not pull.

6. Preserve task/case/session/attempt/original node IDs. Prefer task_snapshot(view=summary), then task_wait(after_version,timeout_sec=30). No-change waits return only summary; retain the same version and do not reread workflow/source/events. Changed evidence is read through filtered byte-bounded task_snapshot(view=page) pages. Only if unavailable use low-frequency task_get (at least 5s), not shell sleep. Accepted/queued/running is not PASS. Duplicate same attempt must not execute twice; controlled repair uses new attempt/evidence.
7. When assertions or attribution require details, read relevant session_events pages via next_seq. Fetch screenshots only for visual expectations or insufficient structured evidence; large JSON/tree/source uses session_artifact offset/length and MIME/length/hash checks. Internal record.* RPC names are not assumed MCP tools.

queued: wait original version, never redispatch. running: wait by version and read events only for a concrete need, do not interrupt/edit active source. pass: verify intended assertions/evidence before reporting. fail: follow disposition, not automatic rerun. blocked: distinguish information/assertion/node/isolation gaps. cancelled: report only verified executor stop, no unauthorized restart. Case-level declined/skipped aggregate to task fail but mean Scout refusal/unexecuted, not product/environment failure.

No duplicate concurrent case_id+sn runs, new-task creation for lost ACK, or blind fail reruns. cancellation request is cancel_requested, not stopped. Even cancelled may retain resource_isolated/execution_started=unknown and unknown last-write state.
