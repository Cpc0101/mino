## 0.1.72 · 2026-12-14

- 全面切换核心技能与持久路由模板至 CCG Fabric + `mino-runner` + COS 中心化产物架构，移除旧版 `mino-scout` / `debug_case` / `case_run` 路由分支。
- 更新 `check-test-cases` 为 `mino-runner check --json` 与 `native/` Playwright/Appium 静态与本地 dry-run 检查门禁。
- Hook 自动绑定（`mino_binding.py`）支持 `mcp__mino__fabric_run`；`check_updates.py` 优先识别 `mino-runner` 不再提示安装旧版 Scout，并纳入 Antigravity 插件技能目录。

## 0.1.67 · 2026-12-10

- 更新路由发布 fixture：调试派发携带稳定 `client_request_id`，仍验证 localhost/dev-port 命令受限而合规工具参数不被误拦。

## 0.1.66 · 2026-12-10

- Hook 派发回执按稳定请求身份隔离，区分明确拒绝与结果未知，保留原任务恢复边界。
- 更新与发布操作增加跨进程锁、版本重读及暂存区恢复；安装失败回滚保护旧目录。
- 状态维护与网络检查分离，减少 Hook 争锁并清理可证明已过期的本地缓存。

## 0.1.65 · 2026-12-09

- 发布用户工作树 `78aac1f`：允许 design/report 合法收口，非执行任务不启用执行 watchdog，记录 hook 错误并缩减提示词。
- 同步 Scout 0.1.198 的 Web/flow 原语文档，保留未知写、原工作流及正式证据边界。
- 发布版本化技能源码与完整分发校验清单；不自动替换本机已安装技能/hooks，也不作为云端常驻服务运行。
- 静态与打包检查另记发布回执，不重跑业务用例。

## 0.1.64 · 2026-12-08

- 修复 self_update.run 对已过期 Scout 更新的持续轮询：仅在原授权有效、固定参数完整、服务端确认未派发且支持 resume_expired_deadline 时，以原 deadline CAS 有界恢复同一操作。
- 保留原节点、operation_id、build/release 与全部参数，不创建替代操作；已交付一次恢复、旧服务端、未知状态或缺失回执明确阻塞。
- 增加原操作恢复生命周期和拒绝边界回归，迁移与新合同冲突的过期单测；发布前 292 项客户端相关离线测试通过。

## 0.1.63 · 2026-12-08

- 增加 Cursor / Claude 原生 hooks 安装与事件适配；客户端独立维护 QA 绑定及恢复状态，保留其他配置。

## 0.1.62 · 2026-12-06

- 收窄业务 QA 路由：普通对话及开发中的实机验证、UI 检查、联调、连通性检查和截图不自动进入测试流程，不强制应用注册、测试看板或 Scout 专用工具。
- 区分当前用户请求与附件、截图和引用的旧指令；仅明确请求业务用例、测试执行或正式 QA 断言/证据时启用测试保护。
- 工具守卫与续接共享会话有效性检查：已解除绑定、无效 profile、缺失或不匹配的工作流标记不再误拦；新消息清除残留标记，迟到响应不恢复旧测试任务。
- 保留明确 QA 的 Scout、execute-only、原始工作流及未知写恢复保护；增加开发实机验证和残留标记回归，250 项客户端单元测试及 47 项路由契约检查通过。

## 0.1.61 · 2026-12-05

- 已核验过期且未派发的 Scout 升级不再永久挡住已授权的新版本；保留原操作及完整回执，不重放未知写。
- 补齐回执身份、固定版本、授权与历史保留边界的回归检查。
- 包含持久资源排队与原始执行恢复的已提交修复。

## 0.1.60 · 2026-12-04

- 修复长任务监督只看工具活动的问题：hooks 单独观察原始正式回执中的逐条结论，5 分钟无新增业务判定时给出可见停滞提示；同数量但结论指纹变化仍算进展，心跳、schema、调试和 shell 活动不刷新业务时钟。
- execute-only 恢复不再把旧 authoring/debug 检查点直接当成当前阶段；投影为 binding_recovery，保留原工作流、来源、顺序、回执与未知写，要求先核实原正式执行绑定。
- checkpoint 独立记录接单、调试完成、证据、断言判定、正式逐条结论和写回读回，禁止把辅助探针或调试观察计作正式业务完成；execute-only 拒绝 authoring/debug 检查点。
- 文档补齐 65 条非 PASS 增量续跑、多账号 slot、probe 与正式执行语义、邮件能力边界和长任务零判定诊断。

## 0.1.59 · 2026-12-04

- 修复真实安装后复检输出再次分类时丢失已授权路由/hooks 动作的问题；授权分类保持幂等，撤销授权重新要求确认，最终回执保留未执行动作。
- 增加实际 CLI 预检数据形状的执行闭环回归，确保 Skill 更新后继续刷新托管路由与 hooks，而不是只安装 Skill。

## 0.1.58 · 2026-12-04

- 修复「用户已要求自更新，但 Agent 仍只报检查结果并重复索要许可」：新增明确启用的 OS 用户级自更新策略，限定已有组件与路径，预检分离已授权动作和待确认动作。
- 新增自更新执行器，共享一次官方源码检出、更新真实 Skill 目录与已有托管 hooks/路由、重新核验版本；未知/失败/版本竞态不冒充成功，保留第三方技能和任务恢复数据。
- 在线 Scout 使用固定版本 MCP 维护门禁与原操作回执，忙碌时不强停；离线更新核验实际运行 build。此前未决操作即使有新版本也只读恢复，不重发。
- 版本查询并发执行，保留同会话只读预检缓存；默认不启用持续授权，首次安装及冲突仍须单独确认。

## 0.1.57 · 2026-12-04

- Lark/Meego/Figma 改由 Agent 自行连接官方工具与 Skill；只维护入口、完整来源交付与原写/读回契约，删除内置上游执行资料与同步代理。
- 新增可编辑的用例/缺陷规范 Skill，任务及资产冻结规范修订；生成、修改、归档、恢复与外部提交分离。
- 默认逐例推进，只准备当前用例；业务缺口按影响范围即时提问，答案读取与核验分开，独立用例继续，真实进度直接呈现在看板。
- 增加冻结来源字面量和完整交付辅助工具，保留未知写原请求恢复；外部 Agent 不因保存答案自动唤醒。
- 发布源与安装更新分开；本次发布不自动替换用户本机 Skill 或 hooks。

## 0.1.56 · 2026-12-03

- 任务生命周期与运行态分离：已结束/已暂停不再被迟到工具调用或旧心跳重新激活，等待工具、等待用户、待接管仅做运行提示。
- 压缩恢复补充精确 schema 缓存索引与 `cache --name` 读取；checkpoint 支持 `next_tool={tool,arguments}`、成功写修订和资料分块 offset/hash 续读。
- 429 处理保留 retry_after/retry_at 冷却，冷却期拒绝 MCP 派单但保留本地等待与只读恢复；连续限流生成非最终阻塞回执，不自动重放未知写。
- 补齐 hooks 回归：216 项 unittest 全部通过；源码验证不代表客户端 hook 已重新信任、在线服务已部署或业务用例已通过。

## 0.1.55 · 2026-12-03

- 移除累计硬停：客户端不再按历次工具字符、调用数、耗时或自动续接总次数停止；服务端移除生命周期/计划修订/依赖/映射/审核/变更历史和托管任务数量的终身上限。保留观测计数、分页、缓存、压缩与真实无进展/阻塞检查点。
- 新工作流默认时间预算为 advisory，默认调查次数仅作参考；新增同工作流审计 `adjust_budget`（request_id、expected_revision、reference、note），`null` 取消对应次数上限，不重置范围、来源、哈希、回执或未知写。旧显式硬预算保留原值。
- 修复预算投影按生效硬预算计算并返回 investigation_remaining；压缩大摘要保留 budget_control 与 CAS 修订号；匹配原任务的长轮询不再计为停滞；深层 JSON 递归错误安全处理；失败或重复输出不重置停滞。
- 未知写 anti-replay、原请求/任务身份和有界未决台账保留；新增 task.admission 目录暴露当前用户原请求回执，供读取原任务而不重放。
- 技能文档只维护英文；安装器保留旧双语包兼容清理。来源裁决新增功能/UI 两套优先级、已确认聊天门槛、显式取代锚点与目标/版本/端/时区适用性，并新增可选本地 JSON 裁决辅助工具与回归测试。
- 校验：客户端 210 项与来源裁决 14 项通过，Nexus 10 个检查脚本退出 0，14 个技能入口 quick_validate 通过。

## 0.1.54 · 2026-12-03

- 安装器只部署英文文档：Git 源仓继续保留双语文档便于中文阅读，用户电脑不安装 `SKILL-zh.md`/`*-zh.md`，并移除英文文档中指向中文副本的链接。
- 双语文档与安装源打包检查只在完整源码检出中运行，安装目录明确跳过，不再把 `~/.codex` 等安装根误判为仓库根。
- 不改变运行时、hooks、路由或业务行为；源码全量回归与临时安装布局回归分别验证。

## 0.1.53 · 2026-12-03

- 补齐 0.1.52 发布中缺失的轮次计时与压缩恢复 hook：UserPromptSubmit 记录匿名首动作/耗时，PreCompact/PostCompact/SessionStart(compact) 保存并重装 workflow、检查点、缓存引用、预算与未知派单，不重置预算或业务状态。
- 修复 Codex MCP transport 超时不发 PostToolUse 时的未知写 fence：派单前预写原始请求身份与哈希（不存源码），换请求重发被拒；匹配回执只读推进 waiting/terminal，终态仍不是业务 PASS。
- 新增真实 Codex 压缩/恢复与 pre-dispatch 回归；本地检查点、terminal 回执和 UI 结构校验均不冒充正式业务 PASS。
- 真实 Scout 业务执行仍未覆盖；P0-2/P0-3 业务行为保持未验证。

## 0.1.52 · 2026-12-03

- 新增本机 OS 用户级 `startup_think` 偏好，默认关闭；启动、同轮提升和下一轮续跑分别保留/刷新快照，不改变模型推理参数或门禁。
- 新增显式活跃绑定的压缩恢复检查点与工具 schema 缓存引用：8 KiB 上限、事实去重、证据引用和深层 UI 路径结构校验；本地记录不冒充正式 PASS。
- 执行派单保留原始请求身份、固定版本和代码哈希；传输中断保留 `unknown`，按原请求只读核对，禁止换请求重放。匹配的调试/任务回执可恢复等待或终态，终态仍需原始证据判业务结果。
- 增加作用域写保护、启动两分钟/无进展五分钟边界提示和深层 UI 候选路径验证；两分钟提示不取消原等待，Hook 可见性取决于客户端。
- 补充偏好、压缩恢复、未知写恢复和深层定位回归；源码发布不自动更新已安装客户端或修改 Nexus/Scout。

## 0.1.51 · 2026-12-03

- 修复非交互 `codex exec` 把启动说明当成最终回复、任务刚建看板就正常退出的问题：启动声明必须作为 commentary，同一轮继续绑定工作流并实质推进。
- 预检、建看板和「已开始」不能结束任务；只查询、心跳、绑定成功或第一次推进都不算完成。
- 新增 exec 启动协议与启动器：若只发说明就退出则返回失败；启动空窗可用 `--activate-startup-session` / `--checkpoint-startup-session` 保护，不声明工作流或恢复旧任务。
- 补充启动回归测试。

## 0.1.50 · 2026-12-03

- Scout 预检按语义化版本比较；本机已高于公开 latest 时不再建议降级，旧二进制把每一层变化都报成可升级时予以纠正。
- 补充来源与执行路径校准指南：验收项锁原文，实际 UI 只作为运行事实；调查预算不拦截读原命令、等待、未知写核对与 finish。
- 明确等效表格回写、正式失败不得吞成 PASS、定位必须唯一冻结，以及会话认证与取证约定。

## 0.1.49 · 2026-12-02

- 同会话预检新增真实 session_id 缓存；保留原 checked_at，十分钟间隔、任务切换/续跑与压缩不清除成功回执。
- testing 和 execute-only 都复用成功 guide/schema；规范化默认值、查询空白与非语义参数；返回可复用原结果，不要求 Agent 猜测 schema。
- PostToolUse 覆盖本地预检；失败封套和嵌套错误不记成功，失败释放短期重试额度；不完整预检重试。
- 本地版本、Scout 二进制或托管 hooks 变化自动失效缓存；明确 --refresh 强制维护核验；服务端 tool_schema_changed 解除 schema 缓存。
- 成功回执独立于每轮 discovery 限额；Prompt 重注入有效会话完成项。仅记录托管检查信息，不读客户端历史或操作业务任务。
- 新增隔离烟测覆盖两个 profile、十分钟间隔、恢复/切换、新会话、失败回显、显式刷新、版本变化与并发预检单次执行。安装和 hooks 信任仍需明确授权及新会话加载。

## 0.1.48 · 2026-12-02

- 修复 testing/full 模式忽略 live execution/work_package 检查点；保留编写能力、原范围/顺序和请求身份，不强制 execute-only。
- 将 report/rerun_completed 记录为查询结束但报告待交付；子集阶段报告封存与可见交接分开确认，不扩范围、不派替代任务、不关闭整份工作流。
- Stop 检查身份/事实绑定的非最终可见回执；发出提示不再等于确认。两次纠正失败明确记录 unconfirmed 交接失败，保留未完成状态和预算，不无限循环。
- 真实阻塞也须事实检查点；保留嵌套 execution_state 的未知写、活动 attempt 和原 task/request 身份，部分投影不能清除旧恢复身份。
- 首次激活强制非空 workflow 与显式 profile；只读查询不再写入可被后续激活误用的工作流绑定，同任务省参恢复仍支持。
- 统一失败封套校验，失败 task_wait/task_snapshot 回显不改变原等待身份、版本、执行状态或停滞计数。
- 以 per-session 跨进程/线程事务锁保护 hook 与显式激活/停用的完整读改写，避免并发丢失预算、等待、终态和任务切换更新。
- 新增 22 项针对性回归；130 项 unittest、47 项路由检查、提示路由 29+5 项均通过。源码验证不代表已发布/安装、客户端 hooks 已信任运行或 Hi3D 业务测试完成。

## 0.1.47 · 2026-12-02

- 修复全新轮次缺少真实客户端 session_id 的激活盲区：Prompt hook 只提供路由/会话身份，不自动启用 QA、不读取旧工作流。
- 明确测试执行前显式绑定真实 session/workflow/profile；新激活和同任务续跑必须读取新鲜有界检查点，不能凭安装成功或旧终态提前退出。
- 预算、停滞和准备检查点退出先有界拦截一次，要求实际执行/回写、未执行范围、停止原因与恢复身份；不再仅提示后放行“我会继续”。
- 保留任务切换/停用/过期的退出优先级、范围/顺序、原在途/未知写身份及预算；不自动恢复或派发旧业务任务。
- 隔离回归 108 项、路由 47 项及提示路由检查通过；代码验证不代表 hooks 已信任运行或 Hi3D 实测完成。

## 0.1.46 · 2026-12-02

- 区分人工用例与脚本完成状态；缺少绑定先检查，错误 execute_only 模式通过同任务审计纠正，不重建锁定范围或重复索要脚本。
- 可恢复准备缺口有界继续处理，真实阻塞保留非最终检查点与原任务、来源、顺序、输入、在途及未知写回执。
- 复测保留固定请求身份；证据核验、回写及未知写核对持续作为待办，持久确认后收口，不重复派单或无限复核。
- 参考关联不作为任务范围，源匹配不按项目或标题猜测；本轮配套 Nexus 0.1.175、Workbench 0.0.94，Scout 无升级。
- 安装更新仅替换 Mino 技能及托管 hooks，保留第三方技能、路由规则和任务恢复数据；新会话加载并重新审阅 hook 信任。

## 0.1.45 · 2026-12-02

- 新增 `product-context` 与 `tool-knowledge`：业务理解、官方 Lark CLI 与 Figma 只读设计来源按需加载，工具资料与测试授权、目标 UI 操作分离。
- 上游 Lark 参考按固定 commit、SHA256 与字节数锁定；官方相对链接沿用原仓库路径解析，不把缺失脚本当成 Mino 本地能力。
- 修复双语文档回归：上游原文保持不翻译、不改写，Mino 自有的 Figma 适配契约提供配对中文参考，并校验本地链接与代码围栏。
- 配套 MinoNexus 0.1.174、MinoScout 0.1.187 与 MinoWorkbench 0.0.93；源码回归通过不代表服务已部署或技能已在客户端生效。

## 0.1.44 · 2026-12-01

- 英文技能入口、引用与路由模板，提供配对 `-zh.md` 中文参考；安装保留两种语言但不重复发现技能，原文/UI/API 字面量不翻译。
- 新消息先解除旧轮测试保护并重新分类，开发、单元测试、部署与普通咨询不被未完成测试抢占；同任务显式恢复原绑定，新任务明确绑定新 workflow/profile。
- 只读与迟到回执不自动启用测试，其他 workflow 不覆盖恢复绑定；停用、过期、待分类与旧 `required=true` 不阻断 Stop。
- 主入口渐进加载；hooks 解析 tool_invoke 保留执行专用保护，支持任务版本等待和调用/文本/耗时预算，显式恢复才重置预算与发现计数。
- 修复执行专用缺绑定重建、原文修订、Python 原文声明、模型断言、报告收口与 onboarding 门禁引用的矛盾；看板不替代即时正式回执。
- 增加隔离 hook、路由和双语打包回归；源码交付不代表已安装、线上部署或模型效果评测。

## 0.1.43 · 2026-12-01

- 任务类型按真实环节组合：需求理解、用例设计、脚本编写、环境准备、执行、报告可任意组合，由 `activity_plan` 声明顺序与依赖，不再默认六步全走。
- 已锁定用例直接执行时必须传 `intent="execute_only"`：服务端拒绝含 analysis/case_design/authoring 的计划与 phase 变更，看板过滤设计阶段；需求未变只复用来源/全集/脚本，不再重新理解。
- 需求变化才进入增量分析：以来源快照哈希或 expected_units 变化为判据，产出变更点与受影响用例的修订任务。
- 配套 Nexus 0.1.170 与 Workbench 0.0.92：长 MCP 调用在途不判心跳超时、看板展示在途工具，Web 按 lane 并发且准入结构化拒回，不再空转或单任务独占节点。

## 0.1.42 · 2026-12-01

- 云端 MCP 与本机 Scout 数据边界固定：禁止本地 Nexus 数据库、测试端口及客户端鉴权状态补位；旧 MCP URL 定向迁移为无端口入口。
- 已写好用例的执行/续接复用原工作流与锁定版本，不默认重做需求分析；失败修复不扩展用例范围。
- guide 默认 brief，续接使用摘要/增量分页；连续限流保留原任务并报告，不重放写操作。
- 显式测试会话的 PreToolUse guard 增加本地 Nexus/鉴权状态/开发端口访问拦截，不影响普通开发和 Scout MCP；客户端须新会话并信任 hook 后才生效。
- 新增 `--profile execute-only` 会话模式：用例已锁定并只执行/续接时，guard 拒绝重读来源、重新 init 和重进分析/编写阶段，只允许从原工作流恢复绑定后准备、执行、报告。

## 0.1.41 · 2026-12-01

- 每个环境目标最多一个完整 case_suite，同一正式任务覆盖本环境全部适用原文用例；遍历和多个小套件不拼接需求全量通过。
- 配套 Nexus 0.1.162；仅遍历计划单独报告，不替代用例套件。

## 0.1.40 · 2026-12-01

- 分项计划统一数据遍历和用例执行，冻结逐环境适用全集、输入与脚本 SHA，单次完整 run 才能关闭分项，局部通过不拼绿。
- 持久固定脚本调度与外部 Agent 恢复分开；查询/补充不结束任务，未知派单只核对原准入，脚本修复重置计划代次。
- 准备配方、诊断完整复测与质量基线变更影响关联，Workbench 展示详细状态并可配置重要 IM 事件。

## 0.1.39 · 2026-12-01

- 每批脚本编辑必须选择性提交、推送并核验远端 SHA；发布工具拒绝已有暂存、HEAD 漂移、敏感字面量和静态失败。积压只能以未验证恢复分支保全，不进入正式准入。
- 压缩和续接回读原任务与实际工作区；结束本轮先交付真实阶段报告，禁止最终回复只有未来计划。调试命令、会话存活、正式结果和资源释放分别报告。
- 配套修复调试空闲会话的只读展示和命令回执；不重启或更新 Scout。技能更新后新会话加载，不宣称客户端最终回复已被强制拦截。

## 0.1.38 · 2026-11-30

- 长流程采用输入前置、代表性调试与固定提交矩阵，优先使用有界 snapshot/wait，避免 sleep 与全量状态重复读取。
- 生成、建单、支付、生产分阶段取证，公共阻塞使用只读前置探针；历史阶段必须以新鲜观察核验，不重放未知写。
- 配套 Nexus 0.1.160、Scout 0.1.184、Workbench 0.0.87。仓库工程检查不等于业务通过，技能更新后需新会话加载。

## 0.1.37 · 2026-11-29

- Scout 新增 `case.api`（真实 HTTP、冻结响应、状态/字段/头/时延/Schema 断言与脱敏）与独立 `api` 平台，脚本不再借 UI 执行目标。
- Allure 3 接管用例报告：封存记录生成标准结果，跨 Scout 汇聚后渲染自包含 HTML/ZIP，只存 Scout 本地资产库；Nexus 只保存有界索引，Workbench 提供隔离展示与 SHA 校验下载。
- 正式业务失败自动写入 Jira/Meego：本地 outbox、指纹查重、复现评论、证据附件与未知创建只读核验；Nexus 负责跨节点创建许可。
- 数据矩阵：共同输入与逐行输入合并，每行独立 unit/session/attempt，失败按精准单元更新，重复行/歧义目标/超大矩阵拒绝。
- 页面资产：由完整 Scout 结构生成唯一原生选择器并逐个回读，失败恢复、构建失效与重复采集幂等；Agent 自行采集、修复与复用，不设人工点选降级。
- 移动端网络只读断言与失败证据：Android OkHttp / iOS URLSession SDK 沿原客户端接入，动作前冻结请求窗口，失败网络日志自动进入记录与 Allure 附件。
- 弱网/离线/限速：移动端租约控制与 Web CDP 真实条件切换，断言读回真实状态与字节/时延，结束恢复；不把配置成功当成通过。
- 配套 MinoNexus 0.1.155、MinoScout 0.1.180、MinoWorkbench 0.0.86。宣传图目录仅在本机保留，通过 `.gitignore` 排除。

## 0.1.36 · 2026-11-29

- 全集按原文锁定，按待办继续修脚本、补前置和复测；延期、未执行、部分判定及未知写不能标测试完成。
- 正式执行绑定冻结原文、完整脚本 SHA、目标、输入、构建与已审核知识；记忆检索、审核和实际使用分别核验。
- 负向交互先触发再断言；禁止仅用页面身份、自造 actual 或空操作凑通过，复合预期逐项留证。
- 配套 MinoNexus 0.1.154、MinoScout 0.1.179、MinoWorkbench 0.0.85。发布不自动更新已安装技能；安装后新会话加载。

## 0.1.35 · 2026-11-29

- 新增 `design-test-cases`：读取多应用、多类文档与经过审核的历史记忆，固定版本上下文，设计可追溯人工用例并保存来源。
- 新增 `retain-test-knowledge`：将测试中确认的业务规则、代码映射、缺陷模式和用例修正沉淀为可审核、可版本化的团队记忆。
- 开工简报与执行收口复用质量上下文；待审记忆不作为已确认业务规则，历史版本保留独立 Sheet。
- 配套 MinoNexus 0.1.153、MinoWorkbench 0.0.84；MinoScout 0.1.178 无需变更。安装后新会话加载。

## 0.1.34 · 2026-11-28

- 新增 `brief-test`：需求提示词先收成开工简报（环境、测试端、本次范围、覆盖矩阵、运营前置、结果回写），然后直接继续。空用例表写入飞书并回读，不再等人确认。未知项跳过，其余工作继续。
- 安装后新会话加载。

## 0.1.33 · 2026-11-28

- 结束报告的 `closeout` 必须包含通过、可接受差异、缺陷草稿、仍未测。指定构建可使用 https `package_url`。
- 配套 MinoScout 0.1.178、MinoNexus 0.1.152、MinoWorkbench 0.0.83。安装后新会话加载。

## 0.1.32 · 2026-11-28

- 空格、大小写和连写永远不是缺陷。Best Sellers 与 Bestsellers 改用例，表格里的 FAIL 和「需求为…」备注不能当成需求正文。
- 对话结论只写通过、可接受差异、缺陷草稿、仍未测。不要先报 PASS/FAIL 数量，也不要让用户选择下一步。
- 安装后新会话加载。

## 0.1.31 · 2026-11-28

- `expect_text` 默认接受空格、大小写和连写，记为可接受差异；需求或设计稿要求的原文用 `strict=True`。
- 用例输入有 `package_path` 时，版本不符会安装该本地包再读版本。
- 回执会进入下一批覆盖：已通过不再重排，待改脚本和可接受差异等改完用例，构建不符和历史样本不再重跑，并写入编辑中的缺口草稿。产品不符不会自动记成缺陷。
- 配套源码在各仓 main；已发布运行时仍是 MinoScout 0.1.177、MinoNexus 0.1.151、MinoWorkbench 0.0.82。安装后新会话加载。

## 0.1.30 · 2026-11-28

- 测试文件放在本机 Scout 库，生成、复用和用例执行分开。
- 正式回执按归属决定下一次只跑该跑的用例；需求收口看 testing_closed 和分类计数。
- 需求或设计稿要求的文案和位置记为缺陷草稿，只在 Mino 中编辑查看，不向外部提交。其余小差异改用例后再测。
- 配套 MinoScout 0.1.177、MinoNexus 0.1.151、MinoWorkbench 0.0.82；安装后新会话加载。

## 0.1.29 · 2026-11-27

- 区分会话、执行片段及当前/历史请求，按原请求时钟和停止证据续接。
- 账号槽位与执行身份一致，认证前置检查业务响应，登录与兴趣引导分别判断。
- OTP 原请求进度只读，禁止并行取码；显式输入与 request 隔离输出避免跨会话覆盖。
- 配套 MinoScout 0.1.176、MinoNexus 0.1.148、MinoWorkbench 0.0.80；安装后新会话加载。

## 0.1.28 · 2026-11-27

- 明确取消、重启与租约到期不能代替停止证明；按原 Scout 停止证据与 Nexus 原子退出回执判断资源释放。
- 恢复错误保留原因码与细节；未知历史写结果走显式复核，不让用户等待 TTL 硬重试。

# 更新记录

每个版本写清需要的 Scout / Nexus 版本。技能说的和实际对不上时，先核对这里。

## 0.1.27

- 按当前用户测试意图启用工作流：产品开发、审查、部署、域名/TLS 运维和普通对话不自动创建测试看板。
- 控制面诊断保留 MCP 路由，但只读调用不绑定新业务测试。
- Codex UI guard 改为显式会话级开关，默认不阻断，结束/切换任务后关闭；失效标记不影响普通会话。

技能与持久路由更新后需新开会话加载。

## 0.1.26

- 测试看板先发送后执行：显式声明 startup_delivered，测试和工作流入口校验业务任务绑定；跨上下文保持原 task_id。
- 上报阶段、范围、环境、当前业务动作和下一步；独立 MCP 调用移入诊断，不覆盖业务动作及待回答状态。
- 源用例未关联或未锁定禁止 debug_execute/正式执行；先补写发布回读锁定。

需要 MinoNexus `0.1.134`、MinoWorkbench `0.0.73`；技能更新后需新开会话加载。发送声明不证明用户已读。

## 0.1.25

- 来源补写：来源确实为空时先 `agent_workflow_bootstrap` 登记，`agent_workflow_draft` 记录当前动作与原文未明确的问题；补写人工用例并通过已配置文档工具发布、回读后，再用 `agent_workflow_init` 锁定来源。读取失败不是空表。
- 交互与上下文：每批读取 `help_requests.answer` 与 `contexts`，人工答案只作调查依据，不是原文变更或通过证据。
- 报告：`agent_workflow_report(final=true)` 封存交付快照；成功、失败、阻塞、取消、预算耗尽都要先结束活跃调查再交付，`delivered_with_gaps` 不等于通过。
- Agent 运行看板：多步任务先 `agent_task_start` 登记，后续 Mino 工具带 `agent_task_id`；本地不可见动作显式 `agent_task_event`，缺数据用 `agent_task_question`，心跳不冒充进展；60 秒无心跳显示 unknown。
- 终态门禁：关联工作流的外部 Agent 任务必须先封存最终报告才能结束；补充证据会生成新回执 ID，续接仅确认原问题，不吞掉新问题。
- 可见交付完整性：多步任务先 `agent_task_start`，立即把 `startup_message` 与 `board_url` 发到可见对话；回执完整输出 `case_receipts[].text`；结束时交付六章报告、报告 ID 与看板链接。
- 告警、暂停与批次准入：群聊系统告警是环境观测，不归因、不解释根因；用户暂停某需求后不再执行该需求；批量执行前先给可执行/阻塞清单和耗时预估。

需要 MinoNexus `0.1.132`、MinoScout `0.1.169`；技能更新后需新开会话加载。

## 0.1.24

- 正式 `case_run` 增加 workflow 绑定门禁：带 `script_targets` 时必须传 `workflow_id`，且项目、`case_source_read` 收据、范围锁定与 `expected_units` 一致；`workflow_not_found` / `workflow_scope_unlocked` / `workflow_source_unverified` / `case_not_in_workflow_scope` 都是配置错误，不得绕过。
- `task_get.observability.active_cases` 增加 `started_at`、`elapsed_ms`、`step`、`waiting_on`、`last_evidence`、`heartbeat_due_sec` 等字段；技能要求每 60 秒输出固定格式心跳，终态逐条带 `receipt_id`。
- 禁止脚本硬编码邮箱、手机号、`password=` 等账号字面量；Nexus 静态检查与 Scout 运行时都会以 `hardcoded_account_literal` / `hardcoded_account` 拦截，debug 同样生效。仅允许同行 `# account-literal-ok:` 豁免。
- 飞书来源查询固定阶梯：wiki 节点 → 文档/表格正文 → `im +chat-search --query` 找群后读消息；权限拒绝或范围截断保存原始失败，不用截图替代。
- 新账号 0→1 与老账号历史基线分开建立结论，缺历史样本时求助而不是重置老账号。

需要 MinoNexus `0.1.127`、MinoScout `0.1.168`；技能更新后需新开会话加载。

## 0.1.23

- 测试质量门禁：正式通过必须绑定 Scout 原文覆盖、断言和执行身份；准备、探针与正式验证分开，不以动作成功替代测试通过。
- 累计调查时间预算与结构化求助，缺口先核对可追溯来源，不编造账号，不擅改原文预期；区分新账号初态和历史账号基线。
- 每条用例结束即时输出可见回执，去重关联 task/session/attempt/revision；未确认客户端展示时不得宣称已送达。
- 工作流范围以服务端成功的 case_source_read 回执为准，正式验证完成须核对同项目、同身份的真实任务证据。

需要 MinoNexus `0.1.120`，沿用 MinoScout `0.1.167`；本版不发布 Scout 或 Workbench。技能更新后需新开会话加载。

## 0.1.22

- “写所有用例”“继续测试”“跑全部用例”增加全集门禁：先从飞书 CLI 或其他原文机器读取完整用例 ID，再把同一清单作为 `agent_workflow_init.expected_units` 锁定；禁止用当前 `tests/` 文件反推全集，禁止用 Computer Use 或浏览器截图代替飞书 CLI 正文读取。`case_run.script_targets[].case_ids=[]` 只表示当前需求目录脚本全集，不表示原文用例全集。
- Nexus `agent.workflow.init` 现在要求 `source`；`units` 必须是 `expected_units` 的子集，省略时默认声明全集。默认总预算至少为 `expected_units × 4`，42 条用例即至少 168 轮，既有工作流迁移时自动扩展到完整范围的最低预算。
- `agent_workflow_get/start/finish` 返回机器可读的 `coverage`，含 `missing`、`verification_missing`、`blocked_units`、`next_units`、`implemented`、`path_validated`、`formal_verified`、`implementation_complete`、`verification_complete`、`all_implemented` 和 `all_verified`。`implementation_complete`/`verification_complete` 表示当前阶段已无未处理项但仍可能含终态阻塞；只有 `all_implemented=true` 才能说脚本全集写齐，只有 `all_verified=true` 才能说正式全集通过。`complete` 保留为 `implementation_complete` 的兼容别名。每批 5–10 条后从 `coverage.next_units` 自动续跑；只有当前交付阶段完成、剩余条目均有明确阻塞/失败/延期结论、需要用户输入、Scout 不可用或预算耗尽才能停。
- `mino-scout check` 只证明现有脚本静态合格，不证明全集覆盖；交付前必须同时核对 `coverage.missing`、静态检查和 Scout 正式证据。
- 新增可撤销的 Codex `PreToolUse` guard：阻断 `cua_repl`、屏幕捕获，以及 `node_repl` 中夹带的 Playwright/Puppeteer/Selenium 等浏览器自动化；普通 JS 计算和文件处理保留。预检把 guard 状态列入 `codex_guard`，未安装/过期时只生成确认动作；不会静默写入用户目录。安装后需新开会话并在 `/hooks` 中审查、信任用户级 hook，否则 Codex 会跳过。guard 是本地 guardrail，不撤销插件暴露，也不等同于管理员级 `requirements.toml` 强制禁用。

需要 MinoNexus `0.1.117`。本版不要求重新打包 MinoScout 或 MinoWorkbench；技能及路由更新后需新开会话加载。

## 0.1.21

- 本机编写通过保留现场的 debug_case 分段观察、验证定位和刷新 pages/flows；远端 Scout 仅执行正式用例。
- 编写与执行工作区分开，输出和证据按任务/attempt 保存；正式源码副本保留。
- debug_case_checkpoint 固定草稿、完整实现和路径验证阶段，绑定实际代码版本与执行证据；case_run.debug_origin 关联固定 commit，并在设备动作前核对版本。
- 调试取消、重置与结束分别管理，未知写仅允许读取核验；片段成功不计正式通过率。
- 更新 Agent 流程和路由模板：先观察、再实现，再从独立初始状态正式执行。

需要 MinoScout `0.1.154`、MinoNexus `0.1.89`、MinoWorkbench `0.0.60`。技能及路由更新后，新开会话加载。

## 0.1.20

- 缺数据的查找、构造和续跑决策只归 Agent；账号标签和对象台账辅助选数，缺记录不阻塞执行。
- 用例使用运行时数据绑定和动态对象定位；应用 flows 复用 Scout SDK 阶段观察、有限等待和对象验证，明确生成模板随 Scout 分发。
- Agent 四阶段进度和调查预算通过 Nexus MCP agent_workflow_* 保存到服务端数据库；移除技能仓新增的三个 Python 执行脚本及本地进度数据库。
- 探针、准备和正式验证分开统计，报告绑定原 task/session/attempt/revision 和带时区时间，后续成功不覆盖旧任务。

需要 MinoScout `0.1.153`、MinoNexus `0.1.88`、MinoWorkbench `0.0.59`。技能更新后需要新开会话加载。

## 0.1.19

- Mino 启动预检升级到 schema 3：需要本机变更时返回 `consent_required=true` 和逐项 `consent_actions`，包含稳定的 `id`、中文问题、影响、可执行命令、是否需新会话及服务中断标记；预检本身仍严格只读。
- Skill 更新不再要求用户复制 clone / `rm` / `cp` 命令。用户确认后由 Agent 直接运行新增的 `install_skills.py`：校验 GitHub 源 `VERSION`、复制真实目录、拒绝软链、保留第三方技能，并在中途失败时整体回滚。
- 本机缺少 Scout 时新增 `install_scout` 确认动作。用户同意后再进入 `onboarding`，通过 Mino MCP `scout_install_token` 获取一次性本机安装请求；不得提前申请 token 或在对话中暴露凭证。
- Codex Skill 根目录和 `AGENTS.md` 路由目标都优先遵循 `$CODEX_HOME`，未设置时回退 `~/.codex`。路由仍只替换 Mino 托管标记区间，不覆盖用户其他规则。
- 最新 Skill 版本优先读取 GitHub Contents API，失败时回退 raw，降低分支刚发布时 CDN 旧缓存造成的误判；Scout 更新仍只使用预检返回的固定 `build_id` / `release_tag`。

需要 MinoScout `0.1.152`、MinoNexus `0.1.87`。本版仅更新 Skill 与其更新预检，不要求重新打包 Scout、Nexus 或 Workbench。

## 0.1.18

- 将技能版本检查、安装文档与示例地址切换到迁移后的正式仓 `https://github.com/Cpc0101/mino.git`。旧仓库路径的 raw 内容仍有独立 CDN 缓存，会继续返回 `0.1.16`，正式地址已返回新版本；启动预检不再依赖旧路径。
- 本版仅修复 Skill 发布源地址，继续要求 MinoScout `0.1.152`、MinoNexus `0.1.87`，不要求 MinoWorkbench 升级。

## 0.1.17

- 修复 `mino` 启动更新预检在部分 Python 环境中因系统根证书缺失导致的 `SSL: CERTIFICATE_VERIFY_FAILED`。检查器现在优先使用 `certifi` CA，无法通过 urllib 获取时再用系统 `curl` 兜底；联网成功时不再把 Skill 状态误报为 `unknown`。
- 本版仅为 Skill 更新检查修复，继续要求 MinoScout `0.1.152`、MinoNexus `0.1.87`，不要求 MinoWorkbench 升级。

## 0.1.16

- 新增 `mino` 统一入口技能：Nexus 控制面只走 Mino MCP，本机 Scout 只走 `mino-scout`，被测 Android / iOS / Web / 桌面软件和页面操作必须写成用例脚本并经 `case_run` 交给 Scout；不得因为平台提供 Computer Use 而静默换工具。
- 新增经用户确认的 `AGENTS.md` 持久路由托管块：Skill/MCP 作为软引导，跨会话路由写入 `~/.codex/AGENTS.md`；安装器可幂等检查、应用、移除，只改自己的标记区间。
- 新会话首次进入 Mino 工作流时，先运行 `scripts/check_updates.py` 只读比较本地 Skill、`mino-scout update-check` 与路由策略，再处理更新和持久路由，最后调用 `agent_guide` 进入业务；输出 `overall_state` / `check_complete` / `unknown_checks`，未知不再被误读为已最新。Skill 更新后需新会话生效；Scout 更新必须使用固定构建并向用户说明中断影响。
- `update-skills` 覆盖 Codex、Cursor、Claude等(如有)，动态复制 `skills/*/`，禁止软链。

需要 MinoScout `0.1.152`、MinoNexus `0.1.87`。本次不要求 MinoWorkbench 升级。

## 0.1.15

- 用例编写与自检说明对齐确定性断言、原生节点和本地 OCR；模型调用须明确声明策略与预算，断言和原文映射保存在用例自己的文件中。
- 新增断言与模型使用参考，明确元素、文本、视觉断言的选择以及无有效断言、模型无结果的阻塞语义。
- 执行汇报使用业务报告与原始证据，保留失败、阻塞和资源隔离状态。

需要 MinoScout `0.1.151`、MinoNexus `0.1.86`、MinoWorkbench `0.0.58`。

## 0.1.14

- 把单文件业务归属规则并入 `mino-scout check`。仓库中每条用例必须由自己的文件直接承载 `prep/do/check`、原文映射、业务断言和阻塞路径；共享 `flows/`、`scripts/` 只能提供机制或纯计算，不能接收整个 `case`、按用例编号分派、调用 `case.nexus.*` 业务事件或写业务断言。
- `case_isolation` 现在是 `mino-scout check` 的 finding 类型，并与语法、导入、config、pages、原文映射和断言检查使用同一套英文输出、warning 语义和退出码；不再安装或调用独立的 `check_case_isolation.py`。
- `check-test-cases` 与 `write-test-cases` 都只要求运行 `mino-scout check --require-cases .`，不再描述“两层检查”或“任意 Python 环境检查器”。该命令需要已安装的 MinoScout CLI，不能脱离 Scout 运行时单独执行用例。
- 新用例不再创建同名原文 YAML；`CASE_SOURCE` 是唯一的新脚本原文来源。旧 YAML 仅为已有仓库运行时兼容。
- 增加脚本仓 push 强制门禁：`mino-scout check --require-cases .` 的 `error` 和可操作 `warning` 会以非零退出码阻止 push；`source_remote/info` 是每条 `CASE_SOURCE` 固定的静态边界提示，不再是待解决问题，也不会因运行成功而消失。真实原文映射、页面定位、断言和设备行为仍由 `case_run` 单独核验。

需要 MinoScout `0.1.150`。本次不要求 MinoNexus 或 MinoWorkbench 升级。

## 0.1.13

- `write-test-cases` 新增 Web 分辨率用例配置：`case.init(case.config.<KEY>, web_resolution="2K")`，默认 `1080P`，支持 `720P`、`1080P`/`1K`、`2K`、`3K/4K`。分辨率是具体用例配置，不是跑批参数；一个分辨率一份用例，定位、坐标、显隐和断言按该视口分别维护。
- `write-test-cases` / `check-test-cases` 对齐 `case.init` 的唯一额外关键字 `web_resolution`，并覆盖 1280×720、1920×1080、2560×1440、3840×2160 四档视口。
- Web 的 `app.screenshot()` 默认 `full_page=True`，截取完整文档；仅明确需要当前视口时传 `full_page=False`。
- Nexus 读取 Web 截图时区分完整文档尺寸与交互视口，避免 full-page 图片高度影响坐标和定位判断。

需要 MinoScout `0.1.145`、MinoNexus `0.1.84`。本次不要求 MinoWorkbench 升级。

## 0.1.12

- 新增 `analyze-test-case`：保留原文版本与 P/S/E 编号，先厘清输入、前置、动作、预期、未知项，再由 Agent 编写普通 Python；不新增强制测试 DSL。
- 用例同名 YAML 保存原文，`prep/do/check(source_ref=...)` 建立映射；静态映射、实际执行及有效断言分别核对，原文缺失与未覆盖不会冒充完成。
- Scout 将事件、截图、界面节点、原文快照、断言与文件哈希保存在账号隔离的本地执行目录。`script.submit` 先持久接单，独立进程执行，通过可重传、可确认的摘要同步完成。
- Nexus 的 Python / Cloudflare 启动方式采用同一记录协议：保存准入、归属、资源占用、路由及最后确认摘要，代理读取原 Scout 的详情；取消确认与资源隔离分开处理。
- Workbench 任务页按需读取事件和媒体，显示离线、过期、分页及同步状态；任务返回可直接打开的 `report_url`。
- 云端账号池接通，`case.nexus.account(requirements=..., prefer=...)` 区分硬条件与偏好。动态业务标签只参与选择，不能证明设备登录态或业务初态。
- 空校验、零断言、失败设备动作及陈旧截图判定不能产生正式通过；观测脚本可以保存证据，但结果为 blocked，后续补齐断言再交付。

需要 MinoScout `0.1.144`、MinoNexus `0.1.83`、MinoWorkbench `0.0.56`。

本批需配套更新 Scout、所用 Nexus 后端与 Workbench；旧节点保留同步执行兼容路径。验证包含隔离数据库、模拟协议节点、独立 worker 和浏览器场景；真实账号与真实设备仍需单独联调。

## 0.1.11

- **`update-skills` / README**：Cursor 安装改为从 GitHub **复制**到 `~/.cursor/skills/`；**明确禁止**软链到本机开发仓。

## 0.1.10

- **约束 agent**：`overview` 硬约束（先告知再动手、禁止擅自建远程仓、不把 `app_create` 当完成）。
- **MCP vs CLI**：本机 `mino-scout`（status / probe / check），云端 MCP。
- **`onboarding` 门禁**：注册 → MCP → **`scout_install_token` 申请安装命令 → 确认弹窗 → 本机安装**（禁止 Workbench 抄命令 / 用户粘贴）→ `project_create` / 绑仓 / sync（直接调 MCP，不写「没工具就去网页」绕路）→ 需求与用例关系说明；示例 key 用 `baidu_*`。
- **`repo-config` / `write-test-cases` / `run-test-cases` / `check-test-cases`**：对齐绑仓、CLI 探活、需求列表不含用例正文。

需要线上 MCP 含：`project_create`、`scout_install_token`（`POST /runtime/nodes/install-token`）、`project_script_repo_set`、`repo_apps_sync` / `get`、`app_delete` 等（与 Cloudflare README / HTTP 对齐）。

## 0.1.9

- `run-test-cases`：开跑前先 `plugin_status`，缺的渠道程序按需装完再 `case_run`。执行用 `script_targets`（需求 ID + 用例 ID），不从用例库取正文。
- `onboarding`：脚本仓库用 `project_script_repo_set`；需求用 `requirement_save`，`case_list` 返回需求链接。
- `update-skills`：更新改为在 mino 检出里 `git pull`，不把技能文件复制到本地技能目录。

需要已部署的 Cloudflare Nexus（含 `script_targets`、`requirement_list`、`project_script_repo_set`、`repo_apps_sync`）和 Scout 0.1.143（`script.list`）。

## 0.1.8

- `repo-config`：新增 §0「新增应用：先问齐再写」——加安卓 / iOS / Web 前必须问清项目环境与各环境 package / bundle_id / url；完成态是写 `config.yaml` + push + `repo_apps_sync`，**仅 `app_create` 不算完成**。
- `onboarding` 第四节补「先确认环境再加应用」；`overview` 路由表增加「加应用 / 配包名」指向 `repo-config`。

需要 Scout / Nexus 版本同 0.1.7（Scout 0.1.141、Nexus 0.1.80）。

## 0.1.7

- 脚本仓优先：`config.yaml` 只认应用 key，**不再要求 `app_id` / `project_id`**；`repo_apps_sync` 可不传 `app_id`，Nexus 按 key 对齐或自动创建应用。
- MCP 边界写清：只通信（查询、同步元数据、触发跑数），不写脚本；脚本由 agent 本机编写并 Git 推送。
- 固定验证码迁到脚本仓：可选 `otp.code`；不写则 `case.scout.otp` 报 `otp_requires_human`，向人要码。同步载荷禁止带 `otp`。
- 登录动作仍在 `flows/`；账号仍由 Nexus 号池租用。

需要 Scout 0.1.141、Nexus 0.1.80。

## 0.1.6

- 技能安装：把仓库地址交给 agent，按该 agent 惯用方式安装（技能在 `skills/`）。
- `overview`：说明 Nexus / Workbench / Scout 三端分工；用户电脑只装 Scout，本地状态在 `~/.mino/`。

需要已部署的 Cloudflare Nexus（`nexus.minocc.top`）与 Workbench Pages。

## 0.1.5

- `onboarding` / `overview` / `README`：默认使用线上 MCP 与 Workbench 地址。

需要已部署的 Cloudflare Nexus（`nexus.minocc.top`）与 Workbench Pages。

## 0.1.4

- 写用例先选定一台可执行设备。页面定位、点击、截图和界面结构都写在用例脚本里，由 `case_run` 交给 Scout 的 `script.run`。
- `locator_spec` 只从这次运行 `tool/result` 里 `capability_id=hierarchy` 的 `nodes` 或 `hierarchy_text` 抄。写完覆盖原文的脚本后，用同一台设备再跑一次调试。

需要 Scout 0.1.136、Nexus 0.1.78 把 `app.hierarchy()` 的 `nodes` / `hierarchy_text` 写入该次 `tool/result`。

## 0.1.3

- `run-test-cases` 只写通过 `case_run` 跑脚本仓。
- `overview` 里 Nexus 的职责与现在的派发方式一致：下发仓库、提交和设备，脚本在 Scout 执行。
- `onboarding`、`overview`、`README`：MCP 接入是浏览器里的 OAuth。配置只写 `<NEXUS>/mcp`。

需要 Scout 0.1.134、Nexus 0.1.76。

## 0.1.2

- `write-test-cases`：前置写成 `prep`，操作和预期至少各覆盖原文每一条，一条可以拆成 `2-1`、`2-2`；清理缓存用 `app.clear_cache()`。没有动作要做时也写一条 `prep`，标题说明为什么。
- `locator_spec` 只抄设备界面节点上的 `resource_id`、`text` 或 `content_desc`。没有节点就不写选择器，也不写对应的 `tap` / `input`。
- `check-test-cases`：`tests/` 下的用例必须有 `prep`，标题只写「无」不算。自检不证明选择器来自真机。
- `run-test-cases`：通过 `case_run` 跑项目脚本仓。

需要 Scout 0.1.134、Nexus 0.1.76。`prep` 的标题沿用现有步骤回调写入 Nexus。

## 0.1.1

首版，七个技能：`overview`、`onboarding`、`repo-config`、`write-test-cases`、`check-test-cases`、`run-test-cases`、`update-skills`。

需要的 Scout 和 Nexus 版本及变更：
- Scout 0.1.133 起、Nexus 0.1.75 起；
- `script.run` 改为下发 `repo_url` / `branch` / `revision`，Scout 自己拉仓库；
- `case.init(case.config.<KEY>)` 的 `app` / `case.scout` / `case.nexus` 写法，`case.nexus.do("标题")`；
- `mino-scout check`；
- MCP 工具 `repo_apps_sync`（差异更新）、`repo_apps_get`、`app_create`；`config.yaml` 每个应用带 `app_id`。
