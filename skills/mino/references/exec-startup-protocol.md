# Non-interactive startup continuation

Use this only for explicit `codex exec` automation or investigation of a startup-only exit. It is not a requirement for ordinary Desktop progress, and does not start/recover a business task.

The startup gate is a same-turn sequence: registration → visible commentary → delivery event → verified current workflow binding → authorized next action. A model's reasoning about “commentary” does not establish the actual response phase. With compatible transports, attach progress to the following tool call in the same model response; do not emit startup-only content as a terminal response. Real blockers and exhausted budgets still permit factual non-final checkpoints, not forced dispatch.

## Opt-in launcher

The bundled `scripts/run_codex_exec.py` runs one native exec, preserving the chosen model, working directory and original request. It prepends `EXEC_INSTRUCTION` from `scripts/exec_startup.py`, streams all JSON events immediately, and records a startup-chain and current-scope closeout audit. Native arguments are passed using `--codex-arg=<argument>`; sandbox/trust/config are not changed automatically. New output files are required and created with mode 0600. It never reads session/authentication stores or discovers past tasks.

```bash
python3 /path/to/mino/scripts/run_codex_exec.py \
  --cwd /path/to/workspace \
  --model deepseek-v4-1-flash-261017 \
  --prompt-file /path/to/workspace/outputs/prompt.txt \
  --events /path/to/workspace/outputs/new-exec-events.jsonl \
  --receipt /path/to/workspace/outputs/new-exec-startup.json \
  --last-message /path/to/workspace/outputs/new-last-message.txt \
  --codex-arg=--skip-git-repo-check --require-startup
```

Only invoke this for the work currently authorized by the user. An investigation request is not permission to rerun its original business task.

- A startup-only normal exit, announcement with no subsequent current-task work, incomplete/invalid event stream, or failed child returns nonzero. `--require-startup` additionally rejects a completed run without a successful observed QA registration.
- `agent_task_start(resume_task_id=...)` is a read-only receipt reuse, not a fresh registration. Failed/nested-error tool responses, unrelated task activity and heartbeat do not satisfy continuation.
- An actually accepted current-task blocker event with explicit status/summary/next_action is a checkpoint, not PASS. It does not force a credential query, more writes or an automatic retry.
- Audit v2 requires phase, owned binding, accepted progression AND authoritative current task/report closeout or an explicit non-final checkpoint. A lookup alone or a first action with unfinished scope fails. Successful audit is protocol validation only; the receipt always says `business_verdict=not_evaluated`. Full source coverage, sealed Scout evidence, writeback and reporting remain separate gates.
- The wrapper does not silently restart/resume, activate hooks, install skills, cancel server runs or release unknown-write isolation. Interruption reports execution unknown. This catches apparent success; it cannot guarantee an arbitrary model will obey its prompt.

## Read-only incident audit

`scripts/exec_startup.py --jsonl <explicitly supplied file>` supports native exec JSON events and the user's named rollout JSONL. It does not enumerate history. Receipts contain task/session IDs, original board URL, event line references and message phase—not prompts, raw tool results or credentials. Exit 2 flags incomplete startup or unverified long-task closeout. Explicitly authorized board reuse is audited with runner --task-id and optional verified --workflow-id. Passive get does not seed it; these options never issue Codex resume or recover old tasks. No Mino cloud operation is performed.

The server's additive `startup_protocol` receipt (`agent_startup.v1`) marks startup as nonterminal, identifies the delivery tool and same-turn continuation, and explicitly denies automatic resume/execution authorization. This is guidance, not proof of client hooks or actual visible delivery. Read-only task responses never activate QA.
