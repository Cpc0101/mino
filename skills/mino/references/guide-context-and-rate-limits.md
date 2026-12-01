## Context and rate limits

[中文参考](guide-context-and-rate-limits-zh.md). English is the maintained agent reference.

Read default brief `agent_guide` once per session; request full detail only as needed. Resume from original task/workflow summaries and cursor increments, not repeated skill/source/full-log scans. Paginate `response_too_large` using returned references; do not replay writes. On 429, honor the server wait hint; sustained limits require a concrete blocked receipt preserving the task, not endless retries or environment switching. Reduced output is not proof that client rate limiting is fixed.

Progressive catalog: index → exact tool schema → invoke; cache schema_hash. Task summary → version wait → needed filtered page → original evidence. No-change waits do not reload workflow/source/catalog. Read agent_guide(section=...) for the current stage; extensions also accepts topic.
