# Sessions, authentication, and one OTP request chain

Read for explicit test resumes, leases, auth/login/OTP, and generated-job waits. These are behavioral gates, not claimed undeployed SDK/MCP capabilities. Use actual guide/schema; absent fields remain unknown. New user intent is classified before consulting old test sessions.

## Execution identity first

Same chat/workspace/Web sn/email is not same session. Keep business agent_task_id/workflow_id separate from execution task/run/session/attempt/client_request_id/original Scout/app/environment, all actual receipts, not inferred ID syntax. Workflow continuation does not preserve browser context/lease automatically.

- For same-task debug continuation, query ORIGINAL session and command status; ready with matching workspace/environment favors reuse. Ready/idle is no active fragment, not closed/released.
- Same run/slot lease reuse follows actual server contract; another run's mutex is not “my own account.” Requested account_id differing from returned identity stops, no old-slot account/slot switch bypass.
- Named slots persist across fragments of the same debug session. Use `case.nexus.account(account_id=<verified-id>, slot="free")` and a different named slot for another identity; reusing the same slot/account is idempotent. account_slot_already_bound returns redacted holder/slot/scope, retryable=false and recovery guidance. Reset does not release leases; do not auto-release another slot/run. A new login/context still needs fresh identity evidence.
- Read redacted holder/request run/session/slot/resources; legacy missing fields use original task/lease queries, never guessed holder. Unknown writes reconcile original attempt/object.
- New sessions require an explicit choice about retaining/closing old resources. debug_case_close plus original stop/Nexus release receipts verifies closure. Request/cancel/fragment terminal/TTL/disconnect is not release. No force lease/node restart/isolation bypass.
- Independent-account parallel business work must explicitly match run/slot/account/purpose, not hide prerequisite gaps by switching accounts. Reused data needs current-context auth verification.

Command timeout uses original request state/started_at/finished_at/elapsed/budget/deadline, not session age. Legacy calculations are disclosed local; no started_at means unknown, queued is not timed from session start. Completed command is not executing because session is old. Preserve exact timeout/cancel/interrupt reasons.

## Current-context authentication

Leasing proves resource identity, not login. Earlier fragment/another run's cookie/email variable/navigation is insufficient. Formal independent context does not copy old cookie/token/localStorage/debug variables.

1. Explicit target account_id → nexus.account → matching identity/environment; without fixed identity record actual leased account.
2. Observe actual login entry/form/auth UI. Missing email input may mean unopened form, not logged in.
3. Observe issuing/login HTTP/business outcomes through supported Scout network windows or documented read-only current-context app.exec facts, then the application's actual documented identity endpoint. No guessed API/external HTTP client replacing context or secret event dumps.
4. Business user ID need not equal Nexus account_id; use verified mappings/identity features. Missing reliable mapping means auth identity unverified and dependent writes pause, not model approval.
5. Registered assertions belong to correct original prep/check; auth setup never counts as generation/payment expectation PASS.

HTTP and business codes are distinct: HTTP 200/body code=401/login expired is business auth refusal, not HTTP 401 or proof of token/cookie root cause. Check actual success-code contract BEFORE taskId/object waits; explicit auth/business failure stops immediately with original code/redacted message/evidence. Missing identity is not guessed expiry. No repeated failed-response reads/clicks or missing-taskId camouflage. Login-under-test follows its source; otherwise auth prerequisites are blockers, not generic product bugs.

Reset/launch/close/context/session/environment changes require fresh auth observation; retained lease does not preserve cookie/user proof. Read-only identity checks and new login actions are separate; neither automatically replays unknown business writes.

## Login versus new-account onboarding

Use specific observed controls/outcomes, not any large modal:

| State | Evidence/action |
|---|---|
| Logged out/entry | Actual login entry/unverified identity → open form |
| Form/waiting OTP | Verified email/code controls/issuance status → wait original request |
| Login submission failed | Explicit business/error evidence → stop, no guessed codes |
| New-account interests | Specific questions/options/Skip/Confirm and separate auth proof → requested/authorized action, reobserve |
| Authenticated ready | Current identity/business success/target readiness → dependent steps |
| Marketing/unknown modal | Handle separately or report unknown, not automatic relogin |

Interest onboarding does not prove logged out; dismissing it proves neither backend auth nor generation. Registration/auth/onboarding/initial data are separate. No universal no-dialog/Logout success predicate for old/new accounts. Missing authorized skip is a gap; do not DOM-delete the modal as user completion.

## One OTP request boundary

For account switching, first identify the current context. Reuse a verified matching identity; otherwise use the supported fresh-context/account-bound launch or a verified visible logout/login flow. After logout, wait for the observed logged-out entry, then the actual form, then verify the requested identity and target readiness after submission. Do not treat a failed `ensure_login_panel` probe as proof of either login or logout. `CN login panel did not appear` is an automation/preparation error until Scout evidence distinguishes wrong entry/locator, retained identity, navigation timeout or a real login-under-test failure. Capture bounded URL, visible login controls and redacted identity evidence at the failing transition; never turn that exception into a product FAIL or clear unknown-write resources to retry it.

Supported nodes prepare request=scout.otp_request(account) BEFORE issuance, establish precise network response window BEFORE click (do not success-filter errors), trigger/verify real HTTP/business outcome, then scout.otp(account,request=request). Fixed policy may yield None without issuance failure. Unsupported nodes disclose capability, never fabricate inbox baseline. Each actual new issuance has new boundary, not old mail/other account request.

- While OTP runs, read original command using debug_case_status(session_id,client_request_id) and actual otp_wait if available. session_events cursor pages run/snapshot.payload.otp_wait provide progress; metadata publication is not a new dedicated MCP endpoint. Missing projection/events means no progress evidence, not no mail/issuance.
- Do not invent MCP otp_status/otp_progress. Public case.scout.otp_status(request) exists only on supported Scout (0.1.176+), reads that Case's existing request without issuance/retrieval; parallel diagnostics still use MCP status/events, not another fragment. Internal callbacks/progress objects are not MCP APIs.
- Actual progress fields state/phase/elapsed_ms/remaining_ms/max_wait_ms/deadline_exceeded and optional request_ref/polls/messages/matched/connection_attempts/reconnects/error_code are samples, not live countdown/full mail. request_ref is SHA256 first 16 characters, not replayable token. Bind original command/event seq/ref, not newest snapshot for an old request. Prepared/expired/deadline/count gaps are not final command/OTP/stop/release/auth proof.
- resource_account_otp, another scout.otp, new fragment/account, or direct IMAP are NEW retrieval operations, not read-only diagnostics. Never parallelize them beside active OTP or issue another code to probe inbox.
- Separate preparation/connect/search/read/match/complete/fail/cancel; total duration is not all delivery delay. Once original OTP passed, stop mail investigation and check login/business/onboarding.
- Timeout/cancel first verifies original stop/write state. New retry/issuance needs new facts/explicit basis/budget and preserved old failure; no request-ID bypass.
- Report only redacted request reference/phase/time/count/reason/evidence. No OTP/password/token/cookie/full email. Button success is not issuance, OTP success is not authentication.
- `plugin_status` reports real per-node capability schemas/permissions. Gmail currently implements only `plugin.gmail.fetch_otp`; list/search/read_message and mail-content assertions are unsupported. Subject/from filters select an OTP candidate, not evidence that an award mail's sender/body met its case expectation. Unknown parameters are rejected before IO, not silently applied. Missing mail-observation capability is a scoped evidence gap, not product FAIL.

## Tabs are not account isolation

An additional tab in an existing actor/context shares its cookies and storage; `open_tab` is not a logout, fresh identity or login readiness assertion. Prefer a supported account-bound fresh context for a different identity. Within the already verified same identity/origin, the existing supported navigation contract and a bounded target-readiness assertion avoid gratuitous new-tab creation. Discover deployed support rather than guessing options on `open_tab`.

A navigation timeout is an automation error until source-bound login/business assertions establish a product discrepancy. If `write_outcome_unknown` follows navigation, retain the first failed action/event/request; later read fragments blocked by the latch are not a new root cause. Read `session_record.first_unknown_write` when supported, then original event evidence; absent legacy metadata is not proof of no write. Never replay or release because a new tab was closed.

## SDK and authentication diagnostics

Use `case.scout.wait/otp` for local waiting/codes, not `case.nexus.scout`. Source checks on supported Scout identify unknown namespace methods before device execution; discover that node's API instead of retrying a spelling. For authoring observations, use the supported `case.nexus.note("facts", facts=...)` receipt; raising `RuntimeError` to print data falsely labels an otherwise successful probe as a script failure. Notes are observations, not assertions or business PASS.

On supported authenticated `app.launch` paths, `auth_preparation.stage` identifies controls/snapshot/launch/identity/readiness/entry. `web_auth_identity_unverified` means missing, ambiguous, hidden or incomplete identity evidence, not an expired credential; only a complete unique visible identity with a different value supports mismatch invalidation. Readiness and URI failures preserve the credential. Diagnostic failure must preserve the original error/request/unknown-write receipt; a diagnostic note is never permission to retry or release.

## Reading original debug evidence

`debug_case_execute` acceptance and `debug_case_status` / `debug_case_wait` completion are control receipts, not guaranteed complete output or business PASS. Keep the original full session_id and client_request_id; use wait's next_version, never redispatch to obtain logs. Discover exact `session_events`, `session_record` and `session_artifact` schemas once. A zero-match multiword search does not establish a missing tool; try the exact known name or returned group once, then report the concrete capability error.

Read original events with `from_seq` (exclusive); continue with `next_seq` while has_more. Legacy events use their returned next_from_seq. A byte limit can return fewer than requested limit; a short page alone is not EOF. Select the original debug/started and debug/finished payload.request_id matching client_request_id, and the tool/call + tool/result action_seq in that fragment's first_action_seq/last_action_seq. Do not attach the latest run/snapshot or another command's output to an old request.

- Tool results may include `payload.data.stdout`; absent stdout is unknown/not emitted, not a product failure. Python print is not a guaranteed structured-output interface.
- `case.nexus.note("facts", facts=...)` records `script/note.payload` text/fields when supported. Read that event; do not deliberately raise RuntimeError to transmit probe facts.
- `debug/finished.payload` carries the command status, assertions and action bounds. Notes/stdout are observations; only source-bound assertions from formal sealed execution support a business verdict.
- For an event artifact_id, use session_artifact and assemble bytes with `offset += bytes_read` until eof, validate whole-file sha256, then decode UTF-8/JSON. Characters are not byte offsets; never infer full output from a truncated preview. Screenshots use session_screenshot.

If the original Scout is unavailable or evidence expired, retain the precise unavailable receipt and stop inventing API/file paths. Evidence reads never justify releasing an unknown write or replaying a fragment.

## Inputs/output isolation

See [runtime data/flows](runtime-data-and-flows.md). Bind this request's identity/model/input hashes. Shared /tmp/old q_tag/latest paths/debug globals are not historical frozen input or current account proof.

## Executable identity checks and private diagnostics

Before any login, read the application's source-verified current-identity endpoint in the current Scout browser context. Hash the target and observed identity in memory using the same per-task HMAC key; do not persist that key with the hashes. Normalize identity only according to the documented application contract. A leased account/email variable is not current identity evidence.

Use [authentication-checks.py](authentication-checks.py) as the pure gate template. It requires explicit callbacks, not guessed API paths or fields:

1. Current target hash matches: retain the context; do not issue OTP/login again.
2. A different authenticated identity is proven: verify no running/unknown write and the permitted context boundary, then supported Web `app.close(); app.launch()` (no saved-auth injection), or a source-verified visible logout. Re-read identity and require an explicit unauthenticated result before login. Do not guess `app.logout`, `clear_cookies`, or a reset option.
3. Already unauthenticated: run exactly one authorized login/OTP chain.
4. After submission, re-read identity and compare hashes. Wrong identity is `identity_mismatch`; an explicit auth refusal/logged-out response is `unauthenticated`; no identity API response within its bounded window is `api_timeout`. An available response with missing/unknown identity semantics is **identity_unverified**, not a fabricated timeout or logout. HTTP status and business code are separate facts.

For login-under-test, the source determines the assertion. Otherwise an authentication prerequisite failure is BLOCKED/automation preparation, not a business FAIL. The helper raises `AuthenticationBlocked`; the caller maps it to the current supported `case.nexus.blocked(...)` with original evidence and scope. `read_identity` must implement its source-defined bounded read-only wait; the helper does not poll or retry writes.

Use `note_identity(case, sample)` to emit only state/hash/HTTP status/business code. No email, username, password, OTP, bearer token, cookie, complete whoami payload, or credentials in `note`, stdout, JSON, screenshots exported by the Agent, or generated artifacts. Email is private too: hash it, including nested payloads and exception messages. Do not assume SDK secret-key redaction recognizes email. Keep source screenshot evidence on Scout with authorized access; do not rewrite original evidence. Do not upload the HMAC key. Old artifacts containing identities need an explicit retention/redaction action, not silent deletion.
