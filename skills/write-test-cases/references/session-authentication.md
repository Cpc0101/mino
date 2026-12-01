# Sessions, authentication, and one OTP request chain

[中文翻译](session-authentication-zh.md). Read for explicit test resumes, leases, auth/login/OTP, and generated-job waits. These are behavioral gates, not claimed undeployed SDK/MCP capabilities. Use actual guide/schema; absent fields remain unknown. New user intent is classified before consulting old test sessions.

## Execution identity first

Same chat/workspace/Web sn/email is not same session. Keep business agent_task_id/workflow_id separate from execution task/run/session/attempt/client_request_id/original Scout/app/environment, all actual receipts, not inferred ID syntax. Workflow continuation does not preserve browser context/lease automatically.

- For same-task debug continuation, query ORIGINAL session and command status; ready with matching workspace/environment favors reuse. Ready/idle is no active fragment, not closed/released.
- Same run/slot lease reuse follows actual server contract; another run's mutex is not “my own account.” Requested account_id differing from returned identity stops, no old-slot account/slot switch bypass.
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

Supported nodes prepare request=scout.otp_request(account) BEFORE issuance, establish precise network response window BEFORE click (do not success-filter errors), trigger/verify real HTTP/business outcome, then scout.otp(account,request=request). Fixed policy may yield None without issuance failure. Unsupported nodes disclose capability, never fabricate inbox baseline. Each actual new issuance has new boundary, not old mail/other account request.

- While OTP runs, read original command using debug_case_status(session_id,client_request_id) and actual otp_wait if available. session_events cursor pages run/snapshot.payload.otp_wait provide progress; metadata publication is not a new dedicated MCP endpoint. Missing projection/events means no progress evidence, not no mail/issuance.
- Do not invent MCP otp_status/otp_progress. Public case.scout.otp_status(request) exists only on supported Scout (0.1.176+), reads that Case's existing request without issuance/retrieval; parallel diagnostics still use MCP status/events, not another fragment. Internal callbacks/progress objects are not MCP APIs.
- Actual progress fields state/phase/elapsed_ms/remaining_ms/max_wait_ms/deadline_exceeded and optional request_ref/polls/messages/matched/connection_attempts/reconnects/error_code are samples, not live countdown/full mail. request_ref is SHA256 first 16 characters, not replayable token. Bind original command/event seq/ref, not newest snapshot for an old request. Prepared/expired/deadline/count gaps are not final command/OTP/stop/release/auth proof.
- resource_account_otp, another scout.otp, new fragment/account, or direct IMAP are NEW retrieval operations, not read-only diagnostics. Never parallelize them beside active OTP or issue another code to probe inbox.
- Separate preparation/connect/search/read/match/complete/fail/cancel; total duration is not all delivery delay. Once original OTP passed, stop mail investigation and check login/business/onboarding.
- Timeout/cancel first verifies original stop/write state. New retry/issuance needs new facts/explicit basis/budget and preserved old failure; no request-ID bypass.
- Report only redacted request reference/phase/time/count/reason/evidence. No OTP/password/token/cookie/full email. Button success is not issuance, OTP success is not authentication.

## Inputs/output isolation

See [runtime data/flows](runtime-data-and-flows.md). Bind this request's identity/model/input hashes. Shared /tmp/old q_tag/latest paths/debug globals are not historical frozen input or current account proof.
