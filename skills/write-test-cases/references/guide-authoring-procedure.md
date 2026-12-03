## Authoring procedure

Read [runtime data/flows](../references/runtime-data-and-flows.md) for objects/preparation, [session/authentication](../references/session-authentication.md) for resume/leases/login/OTP, and [debug workspaces](../references/debug-workspaces.md) on first local authoring.

1. Lock source/version/setup/actions/expectations using analyze-test-case; brief in_scope governs current subset while full source stays locked.
2. Check mino-scout status and MCP device inventory for this local node. No local target means source analysis/gap reporting, not guessed locators/path claims. Remote nodes are formal-only.
3. Maintain config/tests/pages/flows in the app authoring workspace; debug_case gets actual local node_id/sn/absolute workspace/app key/environment/request ID, not Git/commit. Verify deployed support.
4. debug_case_execute code/script_path calls Scout hierarchy/screenshot. debug_case_status/session_events and screenshot/artifact interfaces read original evidence by cursor; acceptance is not completion.
5. Build pages from actual nodes/hierarchy, uniqueness/actionability, then act/read back state. Record session/request/workspace_hash/code_hash/events. Same-state evidence may be reused; changed state/locator version needs reverification.
6. Validate needed shared paths in one retained session with reloaded pages/flows. Ordinary errors end one fragment; unknown writes require reconciliation, not repeat/reset bypass.
7. Expand to full per-case run with local business ownership/all expectations. Missing data needs verified authorized preparation; abort-only files are gaps, not complete implementation.
8. debug_case_close and verified stop/resource settlement; static gate, fixed commit, independent-state formal case_run on local/remote Scout. Debug fragments cannot be stitched into PASS.
9. Repair from actual failure, reverify affected paths, freeze new SHA, and preserve new formal attempt.

Report expected_total/declared/drafts/fully-implemented/path-validated/formally-executed/pass/fail/blocked/not-executed with revisions/evidence. Read coverage after each batch, not memory/file count. Before formal commit run mino-scout check --require-cases ., resolve error/warning and rerun; source_remote/info remains. Debug fragments still obey Scout routing/error/evidence requirements.

## Small patches and evidence-first forms

Do not rewrite an entire shared flow to fix one failed function. Read its callers and current code first, change the smallest evidenced function/selector, and review the diff for unrelated changes. Validate in order: syntax/static gate → changed pure helper → observed locator uniqueness/actionability → that function in the original safe debug context → affected callers → independently scoped full case. Preserve old evidence and source hashes; re-check the new version before a path_validated claim. Never re-enter an unknown write just to validate a patch.

Before writing form selectors, obtain the form's ancestor/container chain and **all** visible candidate interactive nodes from Scout, including anchors without a button role. Button-only scanning is incomplete. Use [form-candidates.js](form-candidates.js) through Scout app.exec in authoring; it returns one bounded node per page with offset/next_offset/total and up to five ancestors, never input values or href query secrets. Iterate every page until next_offset == total, freeze the observed form state, and validate uniqueness/actionability before tapping. It redacts identities, not a general-purpose secret detector; do not add raw form text/values. Reusable formal locators still require source-linked Scout transition evidence, not this structural dump alone.
