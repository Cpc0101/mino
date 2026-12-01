# API, matrices, page assets, reports, and defect writeback

[中文翻译](testing-extensions-zh.md). Check ACTUAL deployed Scout/Nexus capability schemas: source implementation/host fixtures do not prove installation, app SDK integration, or physical-device acceptance. These interfaces are for explicit testing, not automatic development takeover.

## API targets and preparation

Use case.api.request/get/post/put/patch/delete and response.expect.status/json_field/header/latency/schema; response.observed(path) supplies nexus.assert_equal signals. Requests/assertions bind current observations; capture only explicit capture_fields, body size/SHA, and redacted tokens.

Account-local Scout settings use scout_testing_settings/configure; scripts reference profiles, not passwords/tokens in Git/inputs/Nexus. Unknown write timeout/cancellation/incomplete receipt must not replay; preserve isolation. Pure APIs select actual platform=api channel/executor from device inventory, requiring api.testing and connected api capability, not Web/browser disguise. config apps use platform:api/url, environment channel kind=api/platform=api/base_url, not server-operations channel.

API cases use case.api, not case.init. Relative URLs use frozen environment base_url; profiles must match it; cross-origin requests are rejected. CASE_ACTIONS api.request covers real read/write HTTP receipts; plan object app_key=api/control=full actual URL/field=actual response field. Actual deployment vocabulary/support must match; source presence is insufficient.

Preparation is a separate source_context.purpose=prepare task, verified responses/nexus assertions and data.bind objects/account; register actual assets then resume. Preparation is not business PASS. Agent repairs locators/parameters/tool usage and chooses explicit preparation, not user manual data fabrication.

## Matrices and page assets

case_matrix maps source ID/script path to unique {id,inputs} rows. case_inputs supplies shared inputs overridden by row fields. Each row has independent unit/session/attempt/frozen input hash while source case_id stays stable. One row PASS is not all; no overwritten same-case/device rows. Limits come from actual schema/plan contract: do not conflate plan, per-case, and run limits or truncate silently.

Authoring assets.capture_page(app,page_key) uses current complete Scout hierarchy, unique selectors, and individual readback to publish page_snapshot/control IDs/labels, not guessed coordinates/manual maintenance. Formal assets.use_page(app,asset_id,version) fixes app/platform/environment/package/build and verifies current page/locators. Expiry/failure needs new Scout exploration preserving old failure; no manual UI fallback or skipped business assertions. Page/locator validity is not business correctness.

## Allure and defects

Sealed cases generate local Allure source results; task completion/task_report aggregates using configured Scout Allure runtime. Reports/source live in account-isolated local reports assets, not Nexus DB/temp files/script Git. Workbench views/downloads them. Offline originals are unavailable; missing instances yield broken/skipped, never summary-fabricated PASS. Use actual pinned renderer version, not guessed installed support.

Scout enqueues only sealed formal business failures with bound observations to configured Jira/Meego, not preparation/authoring/invalid-assertion infrastructure faults. task_defects_status reads original receipts; sync verifies/continues queued work. Agent findings are editing drafts, not duplicate external issue creation.

Reproduction attaches source/expected/actual/build/SHA/observations/local ZIP. Actual Meego attachment field/browser link is configured, not guessed from API URL. Unknown create/comment/attachment is read-only reconciled, not recreated because search is delayed. Account nodes never borrow another owner's credentials. Nexus coordinates unique owner/target-hash/fingerprint creation; only indexes/issue IDs go cloud, drafts/secrets/attachments stay local. Unknown/offline coordination is not reassigned; absent/old coordination capability keeps queue pending.

## Mobile/Web network evidence and conditions

Only explicitly requested integration work exports mobile-network-sdk --platform android|ios --destination <test-build-source> and follows actual INTEGRATION.md after reading app networking source. Android keeps original OkHttp application interceptor; iOS keeps original URLSession/auth delegate/streaming hooks. No replacement client bypassing cert/pinning. Binary-only/no source/test build is a gap, not manual UI/fake-log substitute.

Establish network.expect_response(method,path,capture_fields) BEFORE real action; verify response.expect.status/json_field. Offline uses expect_failure/response.expect.failure("offline"), never old request matching/write resend.

network.conditions(offline,latency_ms,download_bps,upload_bps) uses ms and bytes/s; zero rates mean unlimited. response.expect.conditions/latency checks real request bytes/duration/end lease, not configuration ACK. Mobile scope is instrumented HTTP client, not entire radio; SDK lease at most 10s, finally restores/readback, lost-worker renewal cessation self-restores. Missing recovery proof retains isolation. Failure logs persist as Scout artifacts/Allure/defect evidence.

Web same conditions/failure/latency API requires actual web_capabilities network_conditions. Scope is original Chromium target, not host/all tabs. Offline reads navigator.onLine, throttling uses actual request bytes/time. Finally restore and original process-tree/context retirement prove cleanup; mobile 10s lease does not apply. No recovery proof retains isolation.

Cross-host matches explicit host/method/path; plan control is METHOD HOST/PATH and field actual status/error_code/latency/conditions/JSON path. SDK generation changes invalidate old windows; restart does not replay old control files. Unknown controls/ACK require recovery/readback/isolation.

## Integration settings and report integrity

scout_testing_configure.settings merges profiles, not blanket replacement. Updating profile base_url with omitted/empty stored-token update preserves actual secret according to schema; profile:null deletes; auth:null/{} clears API auth. Headers/defect fields replace wholly when supplied, omitted preserves, {} clears. Reads show nonsecret fields/saved-name metadata, not complete overwrite payload. Owner-local OS locks/atomic publication protect writes.

Workbench testing integrations configure API/Jira/Meego; task form supports shared inputs/JSON matrices/row results. Inputs stay page memory; persisted browser references identify original requests only. After refresh unknown acceptance queries original request; do not resend missing-input payloads.

Allure monotonic publication generations prevent late old/incomplete reports replacing newer complete ones. Downloads verify fixed report_id/SHA. Original-node reconnection paginates account-isolated missing-source indexes; corrupt sealed source/HTML is an integrity error, not fabricated PASS. Renderer installation uses local staging/pinned-version readback/atomic publication; interruption preserves existing directories.

Jira/Meego 429 persists Retry-After across threads/restarts. Read all required search/comment pages before deduplication; duplicate cursors/page-budget/absent pagination proof rejects creation. Unknown writes remain original read-only recovery; delayed search visibility is not new permission.

Old Allure sources/reports remain immutable; resealed source_v2 needs explicit execution_unit_id, missing identity returns report_source_execution_identity_missing rather than guessed matrix rows. New source/HTML/ZIP stays in local library. allure_library.v2 disables default outbound analytics, report-frame storage is in-memory only, CSP permits inline/data/blob, no allow-same-origin/Workbench credential access; new format creates new report, not rewrites old HTML/ZIP.

## Cross-origin iframes and large sweeps

Cross-origin payment/login/risk iframes are ordinary supported UI components, not reason to abandon cases. Scout hierarchy merges child-frame nodes with frame_path/frame_selectors/frame_url/cross_origin/node_ref/snapshot_id and document-space bounds/center. cross_origin_frames_hidden (no layout) differs from cross_origin_frame_errors (detach/nonunique selector/evaluate failure); only actual errors mark missing cross_origin_frame.

Use tap_node/fill_node on observed nodes (<select> selects options; stale_node_ref is blocked); app.frame(selector-chain) scopes tap/input/fill/tap_text/wait/hierarchy/text; or frame= on supported app actions. Unique iframe id/name/title/src preferred, verified nth otherwise, outer-to-inner chains. Non-Web frame returns web_capability_platform_invalid. Actual CAPTCHA/bank top-level 3DS remains a real business prerequisite. See the Scout repository's docs/web-cross-origin-frames.md.

Sweeps reuse scripts with explicit case_matrix rows and actual deployed limits, not copied cases/one failure-swallowing loop. case_wall_budget_sec 0 retains defaults, supported range 0..86400, smaller case-owned bounds win. Node-shared lanes cover run/debug/script/headed/headless; effective parallelism is min(case count, actual run reservation limit, free lanes). Defaults/env controls are executor configuration, not admission facts; use returned capacities. Receipt completion order may interleave, never infer scope from first products. Requirement QA is original assertions; sweeps are matrix data scope, partial timeout is not whole PASS. See the Scout repository's docs/data-sweep-runs.md.
