<!-- mino-routing:start -->
## Mino 路由策略

本块由已安装的 `mino` 技能管理。不要手工编辑已安装块，使用 `scripts/install_routing_policy.py --apply` 刷新。安装器始终使用英文 `mino-routing.md`；本文件是中文翻译，不是另一个安装模板。

按用户本条请求的意图分类，不按产品名、工具或上一轮任务分类。只有明确的业务 QA 请求（设计/分析人工用例、编写/运行 Scout 用例、为业务断言操作被测目标并取证）才启用测试工作流。提到 Mino、读代码、产品开发/审查/修复、单元测试、构建发布部署、域名/TLS 运维、产品咨询和普通桌面任务不创建测试看板。确实有歧义时简短询问，不先启动工作流。

Mino/Nexus 控制面仍走 MCP，本机 Scout 生命周期/状态仍走 mino-scout CLI；只读诊断不创建或重新激活业务测试。普通仓库编辑、单元测试、shell 检查和部署用正常开发工具，包括 Mino 自身的开发验证。

新用户消息优先于旧 workflow 续接。先解除上一轮测试保护与自动续接，保留服务器运行、范围、回执和恢复绑定。只有确认继续同一 QA 任务时，才使用真实 session_id 和原 profile/workflow 显式重新启用，然后恢复。新 QA 任务显式绑定自己的 workflow。非测试或歧义请求不能仅因旧任务未完成而查询或继续派单。切换任务不是取消、完成或资源释放；明确暂停/取消时使用实际支持的控制面操作并核验。

只读 MCP 响应不得激活测试。Stop 拦截必须同时具备未过期的活动 session、本轮明确测试绑定和待处理工作；旧 required=true ledger 或已停用 session 不得阻止开发。显式恢复同一任务时保留 execute-only、原文、用例顺序、输入和固定提交。混合任务的测试约束只作用于明确测试活动。

明确测试任务内：

- 控制面操作只用 Mino MCP，不用通用浏览器、数据库、shell 或其他服务器替代。
- 飞书来源用 cli_query(plugin="feishu")：wiki +node-get → sheets +sheet-list → sheets +cells-get，完整机器读取；失败/截断如实报告，不用截图或可见片段替代。
- execute-only/续接复用原 task/workflow、来源快照、完整 ID 和脚本版本，不重读需求/重 init。新建“写/跑全部”工作流先机器读取原文全集，以 agent_workflow_init.expected_units 锁定并按 coverage.next_units 分批。当前 files/case_list/case_ids=[] 不是原文全集；只有 all_implemented/all_verified 才证明全部实现/正式通过。
- 本机 Scout 生命周期、状态、探测、仓库检查用 mino-scout CLI，不从其他进程推断。
- Nexus 是云 MCP，用户机器跑 Scout。禁止读取 ~/.mino、~/.local/share/mino/nexus、.codex 鉴权/会话/历史、钥匙串、浏览器存储或环境凭据来找服务器/令牌/数据。唯一例外是 onboarding 中定向迁移当前客户端过期 MCP URL。
- MCP 固定无端口 https://nexus.minocc.top/mcp。开发端口配置过期，按 onboarding 迁移，不继续使用。
- 不探测 localhost/私网/50104 等开发端口，不对 Nexus 状态运行 ps/lsof/netstat/sqlite3，不手工请求 /mcp/.well-known。401/auth_required 如实报告并用 onboarding 修 OAuth，不用本地库绕过。
- 首次明确 Mino 测试工作按已安装 mino 技能只读预检；unknown 不是最新。不因普通 Mino 产品开发启动业务预检或看板。
- Skill、Scout、持久路由和 hooks 安装/更新先说明影响并获明确确认，不静默修改。
- consent_required 时使用 consent_actions 中 question/impact 提问；批准后 Agent 执行，不要求用户复制命令/编辑 AGENTS.md。
- 缺 Scout 先询问再申请 scout_install_token；批准后执行匹配系统安装，凭证不外显。
- Skill 更新说明可能需新会话；Scout 更新只用固定 build_id/release_tag，说明服务中断影响并确认。
- 路由块缺失/过期先说明持久路由意义并询问，然后由安装器写入。
- 更新/路由检查后每会话调用一次默认 brief agent_guide；需要时才 full。恢复用摘要/游标增量；429 按等待提示退避，持续限流保留任务并报告，不重放写。
- 本机 UI 编写用 debug_case/debug_case_execute 绑定工作区并保留设备；正式用 case_run，远端 Scout 仅正式执行。截图/树/定位/操作/证据来自当前 Scout。
- 不静默改用 Computer Use、Browser、Playwright、adb、Appium、WDA、pywinauto 或其他目标 UI 自动化，包括快速手工探路。
- 其他工具仅在用户明确要求，或核实 MCP/Scout 不可用并先说明后使用；Mino 不可用优先 onboarding 修复，不继续旁路同一测试。
- 工具成功、接单或动作完成不是测试 PASS；原文预期必须有实际断言及证据。
<!-- mino-routing:end -->
