## Long-running matrices

[中文参考](guide-long-running-matrices-zh.md). English is the maintained agent reference.

- Freeze material kind/validity/hash; validate_inputs structure still needs actual business probes.
- flow.require(shared=True) caches only failures within same task/target/account/source; successes still read back, blockers are not PASS.
- One representative stable debug path → verified close/stop/version → fixed-commit case_matrix. Web begins with 2–4 lanes subject to actual capacity, not a custom product executor.
- run_wall_budget_sec is task SLA, case_wall_budget_sec per-case, phase_budgets flow.phase. Zero total derives from real reserved lanes, unknown as one; short budgets block rather than shrink coverage.
- Phase checkpoints bind this task/attempt/input/source/account; complete outputs need current observation and do not replace assertions. Resume parent_task_id/purpose is explicit; reconcile freshly reads history, never replays writes automatically.
- Unknown writes retain isolation; read-only reconciliation, old executor stop, and release are separate facts. No request/node switching bypass.
- task_snapshot(status,phase) paginates next_offset; task_wait waits progress; debug_case_wait(original request,terminal_only=true) preserves request/next_version on timeout. Unsupported old Scout gets explicit low-frequency reads of that same request, not mixed logs/temp files/shell sleep. Queries neither start nor cancel execution.
- session_network pages URL/method/status/phase via original Scout next_seq and request_id; exported curl is not execution, redacted credentials must be supplied separately, body_omitted/capture_gap is not full capture.

Capture useful confirmed failures/corrections/fixtures/decisions via [retain-test-knowledge](../../retain-test-knowledge/SKILL.md), with provenance/review/applicability. Indexes are not full evidence; pending memory is not authority. Writeback preserves expectations, reruns preserve attempts, and historical Sheets/baselines remain immutable.
