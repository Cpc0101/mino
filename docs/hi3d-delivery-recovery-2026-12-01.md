# hi3d 结果交付与脚本积压修复 · 2026-12-01

## 1. 本轮结论

原聊天“测试 hi3d 定制交易三期 prod 基础功能”运行 95 分 26 秒，结束时没有交付测试结果，最终消息只是下一步计划。原工作流 `hi3d-p3-prod-20261130` 的 smoke **正式验证 0/12**，没有足以给出产品通过/失败结论的正式回执。

本轮修复平台展示、交付纪律与脚本发布机制，并把两个实际 checkout 的积压源码分别提交、推送到未验证恢复分支。没有重跑 prod，没有创建新业务看板，没有停止或释放旧会话，没有更新或重启 Scout。

## 2. 已核实的执行与交付事实

原聊天 ID：`01a22ce0-f15b-7ea0-9a7f-bca412816b80`；Agent：`hi3d-custom-trade-p3-prod-basic`。末尾经历上下文压缩，随后以“我会先检查…然后逐条在 prod 验证…”结束。客户端 completed 不等于 workflow testing_closed。

范围：项目 PRJ001、hi3d_overseas / APP003、prod 前台 smoke；原文 80 条，本次选定 12 条。

| 调试任务 | 核实状态 | 最后结果 / 问题 |
|---|---|---|
| CR261130143903937 | done / blocked / closed | 片段超时，最后动作保留未知写核验问题 |
| CR261130150618797 | done / blocked | 被旧任务隔离挡住 |
| CR261130150725142 | running 会话，ready，无活跃命令 | 探针不在调试绑定仓，最近命令已失败，耗时 66ms |
| CR261130155451732 | cancelled / closed | SM-01 静态准入失败 |
| CR261130155903867 | running 会话，ready，无活跃命令 | SM-02 blocked / observation_required，命令耗时 127592ms |

全是 debug/authoring，不能算正式执行结果。旧 Agent 超过心跳期限显示 unknown；工具不能替失联客户端声称继续测试。已查到路径不一致和真实观察缺失，但这些不是产品缺陷判定。

## 3. 修复内容

### Nexus 与 Workbench

- 用 `active_command` / `command` 区分执行片段和保留现场的会话。ready + 无活跃命令显示空闲，而不是连续 RUNNING。
- 调试回执包含 request_id、最近命令的 blocked/failed、原因与同一命令耗时，`formal_verdict=null`。稳定去重不受 session 心跳增长影响。
- `observability` 和 debug snapshot/wait 分列 execution_pending、sessions_open、debug_sessions、status_issue；旧封存记录保持兼容，正式任务契约不变。
- 全部只读投影，原 task/case 状态、租约及未知写隔离不变。

### Mino 技能 0.1.39

- 压缩后恢复原 task/workflow/实际 workspace；有条件继续就继续，结束本轮先交付真实阶段报告，不允许最终回复只有未来计划。
- 每批脚本编辑后必须选择性 commit、push、核对远端完整 SHA；不累积到整项测试结束。
- 新发布工具在仓外构造 HEAD 加本批文件的候选树做静态检查，拒绝已有暂存、HEAD 漂移、非法路径、常见密钥字面量、源码竞争修改及提交 hook 混入额外文件。
- push 失败/超时保留本地提交并只读核对远端；回执明确 published 状态。源码发布和静态检查均不代表业务通过。
- 明确恢复分支不进入正式准入。不是新安装的自动 Git hook，也没有宣称能够强制拦截客户端最终回复。

## 4. Git 恢复与发布

| 仓库 / 工作区 | 原 HEAD | 推送分支 | 已核对远端提交 |
|---|---|---|---|
| 用户截图脚本仓：pengchengluoyi/zhw_qa | 887cd4e | codex/recovery-hi3d-scripts-20261201 | deadb62020b4840977afce01ff64415a0a2a0bb1 |
| 原 prod 调试工作区：Cpc0101/zhw_qa | 16312a0 | codex/recovery-hi3d-prod-authoring-20261201 | a30863f43c043c14e9ab41fb1e8b1232a118a4f6 |
| MinoNexus | d09347e | main | 404ef81fc564168e68090243e08a2ac3997af816 |
| MinoWorkbench | dc900df | main | ffd2de5c40d42c2ef5893e67bce97cba642e2fef |

截图脚本仓原 106 个 dirty 文件、调试工作区原 31 个 dirty 文件已分别打包，逐文件核对 SHA-256。恢复提交包含 63 / 33 个源码路径（含本轮发布纪律和恢复说明）；未跟踪的临时 work、原报告、一次性修改器、重复生成素材和 result.json 移出源码仓，原文件保留在仓外，不删除原始证据。

备份、原始 patch、哈希清单、发布回执位于：
`/Users/changpengcheng/Documents/Codex/recovery/2026-12-01/hi3d-delivery`

两个脚本 checkout 已清洁，远端 SHA 与本地 HEAD 一致。恢复分支仍有 **213 个 error + 1 个 actionable warning / 180 个 error**，没有冒充静态通过；准确检查结果来自待发布候选树。典型问题包括 action/obligation 映射缺失、真实观察信号缺失、共享 flow 准入和重复 case ID。

本轮没有夹带此前账号环境范围修改。Nexus/Workbench 其他既有 dirty 文件保留原状；Scout 原有测试文件修改也未带入本轮提交。

## 5. 已运行的工程验证

- Mino 技能 unittest：40 项通过；路由离线检查：20 项通过。
- 发布工具使用本地 bare Git remote 验证：选择性提交、删除、新增依赖范围、保留其他 dirty/staged、静态失败门禁、恢复分支、密钥/软链拒绝、源码竞争修改、提交 hook 夹带、push 拒绝、ACK 丢失后远端核验、同提交重试。
- Nexus：debug activity 契约检查、既有 Agent quality 契约检查通过；架构检查分层违规 0。两个原 MCP 任务的脱敏快照验证为空闲、保留现场、独立命令失败/阻塞与正确耗时，原会话状态不变。
- Workbench：verify、typecheck、能力检查、lint、build 已运行成功。lint 仍有 5 个既有 hook/ref warning，0 error；不宣称无警告。
- 恢复仓批处理计算/模拟测试：运行 28 项，27 通过、1 项缺本机历史素材而跳过。这不是业务验证。

平台代码已提交推送，**尚未部署线上**。本机技能按用户授权从已推送 GitHub 源安装 0.1.39；新会话加载。没有重启 Scout，不修改未授权的持久 hook。

## 6. 原测试未完成项

仍未正式验证：SM-01、SM-02、SM-05、SM-09、SM-16、SP-01、SP-04、SP-05、SP-06、SP-13、AS-01、AS-02。

没有新增正式通过结论、可接受差异或产品缺陷。恢复源码发布不证明以上用例已实现完备或已通过。恢复业务测试前仍需修正原文映射/真实观察，核对旧调试会话与未知写，再固定经过准入的源码版本；本轮未擅自做这些执行动作。
