# Agent 执行结果不明的恢复

[English](guide-agent-write-recovery.md).

## 组件职责

Agent hooks/scripts 管启动策略、schema 复用、紧凑检查点和下一步决策。Nexus 管鉴权派单、准入回执及原始 Scout 记录转发。Scout 管持久化执行回执、调试请求幂等、命令状态与 UI 证据。Agent 检查点不能替代执行事实。

如果缺少原请求查询、稳定准入回执或记录转发合同，应改 Nexus；如果缺少持久命令状态、重放防护、控件树、截图或定位证据，应改 Scout。本轮放在 mino，不代表其他组件永久不改。

## unknown 不等于失败

写请求未获得可确认响应时保留 unknown：超时、空/格式错误响应、传输错误、回执身份不匹配，都不能证明动作是否执行。客户端 hook 在 MCP 调用发出前先写入派单意图（仅身份与哈希，不含源码），因此传输失败且没有 PostToolUse 时仍会留下 unknown 记录。不得换请求 ID 重发。这里同 ID 也优先只读恢复；Scout 的幂等能力不代表可以盲目重试或改参数重发。

状态只描述执行，不是业务判定：
- unknown：无法确认准入或执行结果。
- accepted：有明确成功回执，尚未证明命令结束。
- waiting：匹配任务 execution_pending=true，或匹配调试命令 queued/running。
- terminal：匹配任务 execution_pending=false，或调试命令 completed；仍需原始断言和证据。

## 恢复闭环

1. 用真实、当前激活的客户端 session 读取 agent_context。压缩后 PreCompact/SessionStart(source=compact) 只重新装载同一绑定，不重置预算或未知写；保留原 workflow、调试 session、请求 ID 和代码版本哈希。
2. 根据 recovery_actions 并核对当前工具 schema。调试请求用 debug_case_status 传原 session_id/client_request_id；必要时用 debug_case_wait 等原命令并续用返回版本。会话 idle/closed 或 command 缺失不能证明原命令结束。
3. 只有匹配 session 和 command.request_id 的 queued/running/completed 才能消除调试 unknown。超时、离线、其他命令、command=null 都保持未确认。已确认终态不被过时 queued 状态回退。
4. 读取原 session_events、断言、产物后再作业务判定；恢复回执不是测试通过。
5. 正式执行缺少 task_id 时暴露 original_task_receipt_missing。已核实的 MCP 表面没有仅按 client_request_id 查询正式原请求的受支持接口；不得手调 Nexus HTTP、猜查询参数或重发 case_run。恢复需要原 task_id 或操作者提供的准入回执，当前适配器不会自动解决这个缺口。

## 限制范围

调试写结果 unknown 时，客户端 hook 拒绝同一调试 session 的 execute/reset，以及当前 workflow 新的正式 case_run；正式写 unknown 时拒绝新 case_run。原请求 status/wait、证据读取、普通本地编辑仍允许；新的这层限制不阻止另一个明确的调试 session。其他工作流/预算限制仍可能生效。

只要存在未确认写入，检查点的 retry_same_probe=false 是保守的“不要再派一次探测”建议，不是禁止只读恢复。Hook 是否生效取决于客户端支持，不能作为服务端保证。没有超时自动清除 unknown 或自动取消执行的逻辑。
