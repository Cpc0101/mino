## Dispatch and follow-up

1. Distinguish local host from device-owning Scout. Local status/probe uses CLI; remote nodes use actual MCP facts. record_api_version=1 is needed for new records; missing capability follows consented node upgrade, not inferred support.
2. repo_apps_get confirms app/revision. Identity-sync gaps use repo-config; missing repository uses onboarding gate 5 repository binding, not new unrelated Git.
3. device_list with app_id/env_profile/required env_surface gets fresh current-account devices. Use a compatible target with executable=true or queueable=true; prefer an immediately free target only when the user did not fix a device. Respect the specified device. Report pending capacity using waiting_resources, not as an environment failure. Web capacity is runtime-returned. Never preempt another task.
4. Check scout_list/plugin_status and install only needed supported channel programs after matching user intent: Web Chromium; iOS Appium; Android keyboard adb.keyboard. Preserve operation_id, verify status before running, no unrelated plugins.
5. Dispatch fixed pushed SHA, workflow/project/target bindings, and script_targets:

```text
case_run(app_id, sn, revision=<pushed SHA>, workflow_id=<locked workflow>, client_request_id=<stable request identity>,
         project_id=<matching project>, script_targets=[{requirement_id, case_ids}])
```

requirements are registered with requirement_save; Scout uses host Git credentials, Nexus does not pull.

6. Preserve task/case/session/attempt/original node IDs. Prefer task_snapshot(view=summary), then task_wait(after_version,timeout_sec=30). No-change waits return only summary; retain the same version and do not reread workflow/source/events. Changed evidence is read through filtered byte-bounded task_snapshot(view=page) pages. Only if unavailable use low-frequency task_get (at least 5s), not shell sleep. Accepted/queued/running is not PASS. Duplicate same attempt must not execute twice; controlled repair uses new attempt/evidence.
7. When assertions or attribution require details, read relevant session_events pages via next_seq. Fetch screenshots only for visual expectations or insufficient structured evidence; large JSON/tree/source uses session_artifact offset/length and MIME/length/hash checks. Internal record.* RPC names are not assumed MCP tools.

queued or waiting_resources present: Nexus starts the waiting units when their resources become available before the independent resource-queue deadline (`queue_timeout_sec`, default 900 seconds), even if the conversation ends. Read `waiting_resources[].blockers`, `queued_at` and `queue_deadline_at` on the original task. `resource_queue_timeout` is an unexecuted admission outcome, not a script failure. Retain the original task/version; never redispatch automatically for capacity or timeout. running: wait by version and read events only for a concrete need, do not interrupt/edit active source. pass: verify intended assertions/evidence before reporting. fail: follow disposition, not automatic rerun. blocked: distinguish information/assertion/node/isolation gaps. cancelled: report only verified executor stop, no unauthorized restart. Case-level declined/skipped mean refusal/unexecuted, not product/environment failure.

No duplicate concurrent case_id+sn runs, new-task creation for lost ACK, or blind fail reruns. cancellation request is cancel_requested, not stopped. Even cancelled may retain resource_isolated/execution_started=unknown and unknown last-write state.

For `record_store_changed`, keep the original attempt and quarantine; do not retry against a replacement Scout store. For a Scout `nexus_error.account_blocker`, report the classified allocation failure and retain original execution evidence. `resource_retryable` describes the allocation condition, not permission to replay a script that may already have acted. Missing or ineligible accounts do not prove the requested identity does not exist.

For known account IDs authorized for the target app/environment, pass `case_inputs[case_id].account_slots` (for example, `{buyer: buyer_pool_id, seller: seller_pool_id}`), or use `account_id` for the default slot. If an ID is not known but pool conditions are fixed, use a slot filter such as `{all: [{facet: role, op: eq, value: buyer}]}`. Use canonical facet values. The match assigns a distinct account to each slot. Nexus queues the original unit and acquires its target and all declared slots together. Do not swap accounts or submit again. For `record_store_rollback` or `record_history_unconfirmed`, retain the original attempt and do not replay or free resources from a restored backup.
