## Read original results

[中文参考](guide-read-original-results-zh.md). English is the maintained agent reference.

- task_get: status/cases/pass_rate/resource_isolated.
- session_record: live summary/sealed test_report. Use content/events, not report-page screenshots except requested layout review. Read visual evidence only when source requires it or structured facts are insufficient.
- session_events: items seq/ts/type/payload, next_seq/high_watermark/has_more/sealed; node enter/leave, tool call/result, assertion/result. Link source_ref/source_hash/step_id/observation_id/artifact_id. Use actual schema/legacy compatibility.
- run/snapshot: this execution's CASE_SOURCE snapshot (legacy YAML compatible), redacted config/file hashes. Later repository content cannot replace historical source.
- Offline original Scout may leave last-known Nexus conclusions but unavailable details. Report node/last sync/availability; empty evidence is not no errors, offline is not test failure, another node's record is not substitution.

| Reason code | Action |
|---|---|
| locator_missing/control_unknown/method_unknown | Repair page/script using actual evidence, not product defect |
| config_missing/app_not_in_repo_config | repo-config/identity sync |
| otp_requires_human | Check resource_env_get/configured strategy; approved correction via resource_env_set, never Git OTP policy |
| vlm_failed | Read prompt/note/screenshot before attribution |
| revision_missing | Verify fixed SHA pushed; no latest-branch fallback |
| repo_unavailable | Verify owning host Git/credentials |
| script_missing/script_ambiguous | Repair unique tests/**/case_id.py binding |
| assertion_missing/check_empty | Add effective business assertions; collection is not PASS |
| source_read_failed | Verify source URL/sheet/range/ID/columns and owning Scout authorization; no old snapshot fallback |
| source_coverage_missing | Fix missing source-ref implementation, not delete expectations |
| node_disconnected/scout_restarted/worker_interrupted | Read durable execution boundary; no replay |
| record_not_found/evidence_temporarily_unavailable | Distinguish absent record/offline node; no unsupported PASS |
| write_outcome_unknown | Preserve isolation and obtain stop/state evidence |

### Disposition determines recovery

- script_repair: repair locator/script, check/push, then targeted new formal attempt; no expectation changes/bug claim.
- bug: explicit requirement/design wording/position/functional violation; preserve failure. agent_workflow_finding creates editing draft. Scout alone performs configured Jira/Meego sealed-evidence writeback; no agent duplicate tickets.
- accepted_difference: only justified non-strict, nonrequired minor differences. Explain and revise the agent-authored case/script through authoring before targeted rerun; do not hide required wording/position violations.
- product_mismatch: classify against original requirement/design as bug or justified difference; not automatic defect.
- source_repair: align source_ref/actions/assertions; login/page arrival does not cover another business expectation.
- precondition: creatable UI state uses finish disposition=precondition_creatable and preparation; historical samples use precondition_historical and help, never newly manufactured history.
- build_mismatch: compare tested_build/expected_build; install a known actual package and reread version, otherwise ask for package path. Not product failure.
- excluded: verify actual reason; missing prerequisite is not an authorized skip.
- unconfirmed: read sealed attribution/assertions; no rerun without new facts.
- verified: effective sealed evidence permits continuation.

When required, pass expected_build; scripts read actual version before dependent writes/assertions. Supported package_path/HTTPS package_url input may install on mismatch and reread. Missing package/read capability stays build_mismatch; cannot handwrite a version or retain earlier PASS.

expect_text(strict=True) preserves exact wording/format. Only source-justified non-strict whitespace/case differences may be reviewed; never normalize prices/signs/decimal points/percent/different words/substrings/synonyms to pass. Accepted differences are not full formal PASS.

Non-UI expectations use nexus.fact(nexus.observed(actual result,path),expected) inside the right source check. Missing/None historical facts are precondition_historical, not fabricated product failures or page-identity substitutes.

Record each formal result with original workflow, stage=verification, Scout task_id, and actual disposition. Then coverage.next_actions routes repair_script/repair_source, prepare_data/prepare_build, request_historical_sample, review_difference, run_formal. Only repaired authoring items enter script_rerun; bugs/historical/build gaps are not blindly redispatched. Preserve observed_dispositions/editing findings with steps/case/expected/actual/evidence; required wording/position is strict bug. Read original task_defects_status; unknown external writes get read-only recovery, not duplicate ticket creation.

testing_closed alone permits final=true; all_verified alone means all formal PASS. Pending repairs/creatable prerequisites/history/build/not-executed/incomplete assertions remain final=false. Review expectations not executed after a failure rather than blind whole-case rerun. closeout is an optional review note, not an agent-authored PASS/FAIL count override.

### Resource isolation

Keep resource_isolated until actual stop/release evidence. Cancellation acceptance/terminal status/restart/lease TTL do not release resources. Read actual task/write-safety tools; only a user-authorized resource recovery invokes task_resource_reconcile for their ended Web task. Original Scout verifies process/browser stop; Nexus atomically checks record/lease generations and releases accounts/resources.

stop_evidence_required needs proof; evidence_temporarily_unavailable needs original connection; resolution conflicts need current versions; resource_baseline_required uses supported baseline verification, not Web API for non-Web runs. Historical unknown writes use only actually available baseline capabilities after explicit recovery request, never replay.

Show reason_code/message/detail/HTTP status. Success/one screenshot/isolation=false alone does not prove account release. Confirm isolation_exit.committed and release list, then fresh resource status. Unknown/missing receipts retain isolation without new IDs/repeated writes. Recovery changes no historical verdict and does not prove business reset or authorize rerun.
