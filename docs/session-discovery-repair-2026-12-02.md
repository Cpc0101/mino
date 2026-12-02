# 同会话重复预检与发现修复：2026-12-02

版本：0.1.49。

## 修复映射

1. `check_updates.py --session-id` 保存成功完整预检结果，保留原 checked_at；无真实 session ID 的独立诊断不缓存。相同会话读取缓存，不重复网络预检。
2. 两个 QA profile 都依据成功回执去重 guide/schema/预检；不只保护 execute-only。
3. 成功记录不采用五分钟滚动窗口；十分钟间隔仍复用。旧五分钟窗口仅限制尚未成功的短期重复请求，明确失败解除该额度。
4. 成功记录存入独立 `.checks.json`；每轮停用/续跑、工作流切换和预算重置不清除。新真实 session 不继承旧记录。
5. 发现身份规范化默认 brief、查询空白及非语义 limit/agent_task_id 参数；预检识别 Python 解释器及引号路径，不按原命令字符串去重。新工具名、guide topic/section/detail 保留独立身份。
6. PostToolUse 成功响应才记完成；嵌套错误/失败回显/非零退出/不完整预检不记成功，允许重试。本地工具 PostToolUse 也接入。

缓存保留有界原结果，拦截重复发现时返回可复用回执，不要求 Agent 猜测 schema。安装版本、二进制及托管 hooks 变化失效指纹；明确维护可使用 --refresh。收到实际失败的 tool_schema_changed 清除 schema 缓存，不重放原业务调用。

Prompt 注入有效完成项，以应对压缩后重新分类；不会把新消息当成自动恢复 QA，不改变任务绑定或源范围。会话缓存只写托管检查信息，不读取客户端历史、凭据或业务库。

## 验证

- 130 项既有 unittest 通过。
- 新增 `scripts/check_session_discovery.py` 实际通过：两个 profile、十分钟间隔、guide/schema/命令归一化、恢复与切换、新会话隔离、错误回显、刷新、安装变化、不完整重试、四线程预检仅执行一次、实际安装到临时目录的本地 PostToolUse/PreToolUse/Prompt 串联。
- 47 项路由契约、29+5 项提示路由检查通过。
- Python 编译与 git diff --check 通过。

均使用隔离数据，不代表已安装客户端 hooks 获得信任并实际触发。仅客户端 skill/hooks 变化；无需 Nexus/Scout 重启。旧客户端无 hook 支持或无真实 session ID 时，不能承诺强制去重。

## 已安装

用户明确选择“更新本机 Codex”后，使用官方 install_skills.py 从已推送源码安装 0.1.49 到 Codex；官方 install_codex_guard.py --apply 更新四个托管事件，--check 返回 current，PostToolUse matcher 为 *。未安装到 Cursor/Claude，未改路由块、任务绑定或运行记录，未重启 Nexus/Scout。需要新会话加载并信任 hooks；未验证旧会话热加载。
