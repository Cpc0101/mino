## Steps and verdicts

[中文参考](guide-steps-and-verdicts-zh.md). English is the maintained agent reference.

nexus is the retained script API name; prep/do/check/note persist on Scout, account leasing uses Nexus. Business scopes map source behavior; locator comparison/screenshots/models/waits/debugging are diagnostics. note is a fact, not a defect/assertion.

Debug fragments do not require complete source coverage; formal case_run verification/regression does. Changing RUN_PURPOSE alone does not convert formal execution to debugging. Preserve repair attempts separately from prior failures.

Report scope and expectations passed/failed/unverified/not-executed with differences/evidence before diagnostics. fail is not automatically a product defect: locator/script/OCR/model-policy faults are automation issues, missing resources blockers, and business differences require evidence/attribution. Use structured test_report/assertion-result, not log keywords for counts.

- Concrete titles reflect source actions/expectations, not “step 1”/“action.” Map every P/S/E item to prep/do/check respectively, preserving order. Split one source item into adjacent numbered substeps, not invented behavior. Gaps/mismatch/unjudgeable source stays explicit.
- Put setup in this file's run before do (same-file pretest only when supported); even genuinely empty setup has a precise no-setup reason, not “none.” Android cache cleanup uses clear_cache; iOS declined must not be bypassed.
- One step's actions per with block. Helpers inherit current source_ref; static mapping is not execution coverage or business PASS.
- Formal action failures abort with actual status/reason_code. Do not swallow them or discover replacement components during execution. Authoring-only unresolved non-assertion steps may record inconclusive and continue independent probes, but cannot count as source coverage/path validation/business PASS; actual assertion failures and unknown writes remain latched. Each check executes registered text/state/count/value/semantic/model/fact assertions; on_page/expect(page) alone is identity only. Empty check/screenshots/notes/native Python assert do not supply registered business evidence.
- Supplemental facts use nexus.note, not print. Accounts use nexus.account with server constraints or explicit requirements={all,prefer}/prefer. Labels rank, not block by default; validate actual source conditions at use, not a full inventory. data_need records demand. No account/login/OTP policy in Git.
- No email/phone/password literals anywhere, including debug or invented “temporary test accounts”; hardcoded_account_literal/hardcoded_account blocks them. Only an actual public demo identifier may have a narrowly reviewed # account-literal-ok: reason, never account/password exceptions.
- New-account 0→1 behavior proves that lifecycle only. Historical-account checks use the SAME account_id/existing objects and before baseline; never reset/recreate history. Missing historical samples require help. OTP follows one issuance boundary per [session/authentication](../references/session-authentication.md): account code → configured fixed/Gmail/hitl strategy → old compatibility fallback → otp_requires_human. Never guess. Automatic account preparation is governed by actual login.mode=auto, not script policy.
