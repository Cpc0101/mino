中文翻译；[英文主版本](guide-execution-discipline.md)。按需阅读，保留原文/UI/API 字面量。

## 执行纪律

- 已有锁定工作流的执行/续接先读取原 task/workflow 并复用来源快照和 expected_units，不重读或重新 init；只有新建工作流时，用户要求“写所有用例”或“跑全部用例”才先用 Mino MCP `cli_query` 的 `feishu` CLI（或其他原文来源 CLI）机器读取完整 ID 清单，再以 `expected_units` 初始化 Nexus workflow；禁止用 Computer Use、浏览器截图或手工抄页面代替正文读取。每批按 `coverage.next_actions` 的 stage/action 继续，`next_units` 只是前十项 ID；只有 `all_implemented=true` 才能说脚本全集写齐，只有 `all_verified=true` 才能说正式全集通过。`testing_closed` 需要全部目标真实执行与完整判定、无活跃调查和未知写；blocked/deferred 不关闭测试，`complete` 只是前者的兼容别名。当前文件数不是全集，`case_ids=[]` 也只代表当前目录脚本，不得只跑/写几条就报告全部完成。
- 长任务进行中用户插话必须先按本条请求重新分类；明确停止/暂停优先，切到非测试工作不得续跑旧任务。同一测试任务的补充才回应后再读 `agent_workflow_get.summary.continuation`：required=true 就按 next_action 继续，不能只回答这句话结束本轮。`continuation` 由本机 Codex hook（PostToolUse 记录、UserPromptSubmit 解除旧保护并提示重新分类、Stop 阻止提前收尾）软续接；新增或修改 hook 后必须新开 Codex 会话并在 `/hooks` 里信任，旧会话不会自动生效。Nexus 自身不启动 Agent，服务端不会替客户端续跑。
- MCP 工具名把点写成下划线，例如 `agent.guide` 是 `agent_guide`。
- 先查项目、应用、设备和渠道，再 `case_run`；内部参数缺失先查 schema 和已知映射自行修正，只对真正的业务歧义或授权缺口提问，不猜值。
- 编写工作区由本机 Agent 编辑；`debug_case` 直接绑定该目录，不拉仓、不要求 commit。正式 `case_run` 从固定 Git 版本进入独立执行工作区，按 task_id / attempt 保存源码与运行数据。Nexus MCP 不编辑工作区文件。
- 新会话先观察并验证定位，再扩展用例；远端节点不承担编写调试。调试工具未部署时如实说明，不能宣称具备保留现场能力。
- push 前运行 `mino-scout check --require-cases .`，有可操作问题就修复后重跑。
- 凭据、OTP、token 和安装命令一次性凭证不写入回复、日志、记忆或提交。
