---
name: retain-test-knowledge
description: Retain reusable test decisions, human corrections, defect patterns, code mappings, and fixture methods with provenance, applicability, and review history. Use for requested knowledge capture or useful testing closeout; logs, speculation, and a single pass are not business rules.
---

# Retain reusable test knowledge

[中文翻译](SKILL-zh.md). Read [feedback-driven review](../mino/references/feedback-driven-review.md) for corrections and proof that a subsequent task actually used memory.

Knowledge lives in Nexus; skills describe retrieval/verification/use. Do not copy the knowledge base into SKILL.md or treat chat history as authority. Independent memory maintenance does not create business testing; ongoing testing keeps its original task/workflow.

## Select useful knowledge

- business_rule: expectations/boundaries established by explicit documents/decisions.
- implementation: fixed repository commit file/symbol/API mappings to rules/cases.
- defect_pattern: evidenced historical fault, triggers, detection, applicability.
- strategy: reviewed coverage combinations, surface differences, priorities/evidence methods.
- fixture: reusable data preparation/lifecycle/verification; actual account objects remain in account-data memory APIs.
- correction: corrected assumptions/cases with evidence and explicit exclusions.
- observation: facts for this build, not generalized expectations.

Revise existing knowledge_id rather than duplicate “latest” entries. Exclude repeated failures without new facts, raw logs/screenshots, credentials/OTPs/tokens, noise, and unconfirmed generalizations. Nexus stores evidence indexes; original Scout retains full screenshots/events/assertions.

## Sources, boundaries, and proposals

Deduplicate with `quality_memory_list` and inspect `quality_memory_history`. Check actual propose/revise/decide schemas. Include kind/title/content/reason/feature_id/requirement_id/app_ids/platforms/environments/builds/needed valid_from/valid_until/source_refs. Unset scope means general: do not generalize single-target experience accidentally.

Supported provenance:

- document: exact revision_id/anchor/verifiable quote, e.g. cell:A2 or paragraph:2 (stored content lines). Read revision before quoting.
- decision: traceable reference, actual author, timezone-aware decided_at. Do not fabricate a human decision from agent reasoning.
- case: immutable case revision_id.
- code: repository/full 40- or 64-character commit/path/optional symbol. Implementation binding additionally maps rule_ids/case_ids/API. Reviewed mapping is not proof of execution.
- execution: same task/session/seq record reference. `verification=index_reference_only` only verifies an index; offline/unread full evidence does not establish reverification.

Use stable request_id; unknown responses query history/retry the same payload/ID. Revisions require expected_revision; read/compare conflicts, not overwrite.

## Review and reuse

Propose/revise yields pending. Do not automatically approve for the team; `quality_memory_decide` requires explicit review request and sufficient evidence, with rationale. Business rules need complete documents/explicit decisions, not historical passes/current code/observations alone.

Approve/reject/retire append revisions without rewriting old knowledge/decisions/baselines. Pending/rejected replacements leave the previous approved revision effective; retirement/approved replacement changes it. Read effective_revision/effective_status separately from candidate status. Explain changed scope; retire obsolete rules/cases/strategies instead of deleting history. Rebuild context after approval; old packages keep their hashes.

Use `quality_context_build` applicability/fixed baselines for the next requirement. To evaluate memory benefit, `quality_evaluation_save` records human-labeled with/without-memory comparisons with identical model/configuration and a knowledge cutoff. It computes usability/key-rule coverage/change recall, not model execution or product PASS.

Deliver candidate IDs/kinds/scopes/provenance/pending state; retain useful additions/corrections, not all logs to meet a quota.

## Reconcile actual effectiveness

Confirm Nexus memory_id/revision, then effective_status/effective_revision after review; build/paginate context. Record selected revisions and CASE_KNOWLEDGE usage. pending_submission/local Markdown/chat summaries/unreviewed candidates/server upgrades are not effective memory. Missing tools mean pending; no database/control-plane review bypass. After repair, reuse original request_id and reconcile.
