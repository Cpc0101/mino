## Full-set and formal gates

[中文参考](guide-full-set-and-formal-gates-zh.md). English is the maintained agent reference.

Before authoring, obtain complete expected_case_ids and successful case_source_read.read_id, initialize source_read_id, and reconcile returned expected_units. Process 5–10 per batch via coverage.next_actions/next_units until all_implemented=true. Blocked/failed/deferred are explicit gaps, not full implementation. implementation_complete/complete may indicate phase disposition, not fully implemented or formally verified. Formal verification separately needs verification_missing/all_verified. Report implemented/expected_total and remaining IDs every batch; files/current runnable subset are not the total.

Use installed runtime signatures, not memory; inspect source when uncertain:

```bash
python -c "import mino_scout, pathlib; print(pathlib.Path(mino_scout.__file__).parent / 'runtime' / 'script_exec.py')"
```

Formal case_execution.v1 freezes source read/hash, full commit, app/platform/environment/channel/build, inputs, and reviewed knowledge. Literal CASE_ACTIONS declares required capabilities per S item; only successful action receipts within that source-step scope cover it. CASE_KNOWLEDGE maps actual verified reviewed rule/correction revisions to P/E items. Retrieval is not application.

Split compound E1 into E1.1/E1.2 checks with source_ref="E1", obligation="E1.1" and real assertions for each. assert_equal accepts an app.observe signal, or actual plus observation=signal with matching values. Constants/fabricated values/empty do/check/page identity are not business PASS. Scout formally checks this case/dependency snapshot; a local check does not replace formal admission. Shared state imports use public mino_scout.runtime.business_state, not private runtime internals.

Missing/generated/reused resources follow [test assets](../../mino/references/test-assets.md); no current account material alone does not end the task, and preparation is not business validation.
