# 非交互启动续接

仅在明确 `codex exec` 自动化或排查“发启动说明后退出”时阅读。不是普通 Desktop 进度消息的新要求，也不启动/恢复业务任务。

启动门禁是同轮链路：登记 → 可见 commentary → 声明发送 event → 核验当前工作流绑定 → 已授权下一步。模型推理里的“commentary”不证明实际响应 phase。兼容传输中让过程文字和后续 tool call 同一模型响应发送，不能用只有启动内容的终结回复结束。真实阻塞和预算耗尽仍可给事实非最终检查点，不强制派单。

## 可选 launcher

随技能提供的 `scripts/run_codex_exec.py` 只运行一次原生 exec，保留选定模型、工作目录和原请求，前置注入 `scripts/exec_startup.py` 的 `EXEC_INSTRUCTION`，立即流式转发全部 JSON 事件并写启动链路与当前范围收尾审计。原生参数用 `--codex-arg=<参数>` 传入，不自动改 sandbox/trust/config。输出文件必须全新，以0600创建；不读取认证/会话存储，不发现历史任务。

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

只为用户当前授权的工作调用；事故排查不等于获准重跑原业务任务。

- 只有启动说明的正常退出、声明后无后续当前任务工作、事件流缺失/损坏或子进程失败均返回非零；`--require-startup` 还拒绝未看到成功QA登记的完成轮次。
- `agent_task_start(resume_task_id=...)` 只读重取收据，不算新登记。失败/嵌套错误、无关任务动作和 heartbeat 不能作为续接成功。
- 已接受的当前任务阻塞 event（明确status/summary/next_action）是检查点，不是PASS；不强迫继续查询凭证、写操作或自动重试。
- 审计 v2 要求阶段、归属明确的绑定、实际接受的推进，以及权威当前任务/报告收尾或显式非最终检查点。只查询或首个动作后未收尾均失败；审计成功仅证明协议门禁，回执始终 `business_verdict=not_evaluated`。源全集覆盖、Scout封存证据、回写和报告分别保留门禁。
- wrapper 不自动重启/恢复、激活hooks、安装技能、取消服务器任务或解除未知写隔离；中断明确执行未知。它检测“假装成功”，不保证任意模型一定遵守提示。

## 只读事故审计

`scripts/exec_startup.py --jsonl <用户明确给出的文件>` 支持exec原生JSON事件和指定rollout JSONL，不枚举历史。回执只有任务/会话ID、原看板URL、事件行号和消息phase，不复制prompt、原工具结果或凭证。启动链路未完成或长任务收尾未核实返回2；复用已授权看板时显式 --task-id 和可选已核验 --workflow-id，未显式绑定的 get 不激活审计，也不自动调用 Codex resume 或恢复旧任务；不调用Mino云端。

服务端新增 `startup_protocol` 收据（`agent_startup.v1`），明确启动非终结、下一声明工具及同轮续接，同时注明不授权自动恢复/执行。这是引导，不证明客户端hooks或可见发送已实际发生。只读任务响应不激活QA。
