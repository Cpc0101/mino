## Long flows

[中文参考](guide-long-flows-zh.md). English is the maintained agent reference.

After shared paths stabilize, use fixed-commit formal matrices instead of per-product endless debug. flow.phase(name,timeout_sec), validate_inputs(schema), and real business observations define boundaries. phase.complete(outputs,evidence) records phase evidence, not whole-case PASS. phase.reconcile(probe,expected) reuses historical objects only after fresh readback assertions, never automatically skipping/replaying unknown writes. Shared environment prerequisites use flow.require(...,shared=True). Wait for a fixed debug command via debug_case_wait(original client_request_id,terminal_only=true); reuse next_version/original request on timeout, not mixed event polling/resubmission. Source changes alter recovery keys; do not combine versions.
