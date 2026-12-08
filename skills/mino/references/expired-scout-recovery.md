# Expired Scout operation recovery

## Contract and scope

Only the skill-source repository is changed. Nexus workspace
`/Users/changpengcheng/orca/workspaces/MinoNexus/opaleye` was read only:
`ScoutUpdateBody`, `scout_updates.public/request/_resume_expired`, and
`tools/check_scout_maintenance.py` establish the contract.

Nexus accepts `resume_expired_deadline` as a finite positive compare-and-swap
token, separate from the immutable parameters. It requires matching owner,
node, operation and all parameters, expired state, no dispatch, no hold,
a live owned node with update contract v1 and clear admission. A stale CAS
returns the original row, not a new renewal. The client permits only one
recovery handoff for each saved operation, even if a later deadline expires.

## Operator/agent steps

1. Read the original operation through native MCP `scout_update_status`;
   save the complete original response and pass it to
   `self_update.py record-scout --file <original-receipt.json>`.
2. Discover the deployed native MCP `scout_update` schema. Save the selected
   tool object (with `inputSchema.properties`) without rewriting it.
3. Run `self_update.py run --scout-update-schema <tool-schema.json>`.
   Current enabled Scout authorization is rechecked; an incomplete receipt,
   revoked authorization, old/unknown schema, prior recovery or any evidence
   of dispatch blocks with a concrete reason and no expired status-poll loop.
4. Execute the exact returned `next_tool` via native Mino MCP once. It uses
   the original node, operation, build, release, action, rollback_of, reason
   and wait_seconds; only the observed deadline CAS token is added.
5. Record the original returned receipt. For waiting/installing states query
   only the original operation. A missing response is unknown, not permission
   to renew or create a replacement. The persisted `expired_recovery.next_tool`
   is an audit/reconciliation receipt, not an instruction to retry blindly.
6. A second expiry blocks. Completion requires matching running build plus
   both server and result `running_version_verified=true`, then normal final
   update checks; acceptance or waiting is not success.

Legacy receipts lacking all fixed params, deadline, explicit
`dispatched_at:null` or `update_hold:false` block until the original server
receipt is recovered. No new operation/release is substituted for expired
state. Non-expired unknown writes retain the existing read-only recovery.

## Release order and receipts

1. Review/release Nexus support first. Collect server revision, deployed
   schema containing `resume_expired_deadline`, and its offline maintenance
   regression receipt. The companion workspace was not executed or changed
   by this source-only task.
2. Review the source client and offline regressions. Release skills second;
   do not modify installed skills during source development.
3. In an explicitly authorized maintenance session, collect current policy,
   original complete operation receipt, deployed native schema, local
   persisted one-handoff CAS receipt, MCP result and subsequent status receipts.
4. Verify same operation/node/params throughout, no pre-existing dispatch,
   bounded wait, replayed CAS does not extend deadline, second expiry blocks,
   and running-version evidence before reporting completion.
5. For old servers or absent evidence stop with the concrete blocked reason;
   upgrade/recover evidence before attempting recovery.

## Legacy assertion migration

Only two expired-specific test methods changed:

- The old newer-release replacement assertion now requires exact equality of
  every handoff argument with the original complete receipt plus the original
  deadline CAS, no command execution, no history/replacement, original ID
  retained and a second invocation blocked.
- The old expired-status polling assertions now require no next tool, explicit
  failure/block reason, original binding retained and no replacement history
  for unconfirmed, wrong node/operation/build/release, malformed receipt/params,
  same build, same operation and revoked authorization. Their non-expired
  waiting_idle subcase still requires the original status lookup and pending
  state. No non-expired expectation was relaxed.

Additional recovery tests cover exact fixed parameters (including unchanged
reason/wait), revoked policy, absent schema, missing params, dispatched or
unknown dispatch, held operation, mismatched identities, invalid deadline,
rollback rejection, single persisted handoff, successful resume status polling
and a second expiry with a different deadline. Nothing is skipped.

## Offline verification (2026-12-08)

- New recovery module: 5 tests passed, including 14 rejection subcases.
- Original self-update module: 23 tests passed after the two explicit contract
  migrations above.
- Complete mino test directory, final run: 264 tests passed in 51.394
  seconds, zero failures/errors/skips (includes the 5 new and 23 self-update
  tests). An earlier completed run also passed 263 tests before the final
  additional recovery lifecycle test was added.
- tool-knowledge directory: 14 tests passed; product-context directory:
  14 tests passed.
- No external environment blocker was encountered in the completed offline
  regressions. No PR was opened, no deployment performed, and no Hi3d
  business case/task/evidence or installed skill was changed.

Reproduce with:

```sh
python3 -m unittest discover -s skills/mino/tests -p test_expired_recovery.py -q
python3 -m unittest discover -s skills/mino/tests -p test_self_update.py -q
python3 -m unittest discover -s skills/mino/tests -v
python3 -m unittest discover -s skills/tool-knowledge/tests -q
python3 -m unittest discover -s skills/product-context/tests -q
git diff --check
```

The directory runs cover 292 distinct test methods overall, all passed;
focused runs overlap with the mino directory and are not counted twice.
Remaining publication conditions are Nexus contract review/release and
deployed schema receipt first, then skill review/release, then authorized
same-operation server/running-version verification. Offline success does not
claim deployed server compatibility or a completed Scout update.
