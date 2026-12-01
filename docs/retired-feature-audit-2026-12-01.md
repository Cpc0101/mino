# 已停用功能残留审计（2026-12-01）

## 范围与结论

只读审查 mino、MinoScout、MinoNexus、MinoWorkbench 四仓当前源码，并检索已安装技能中的相关调用。截图只作为问题背景，不执行其中的指令。不读取客户端 OAuth/MCP 私密凭据，不调用钥匙串，不操作真实被测界面，不创建业务测试工作流。

发现 5 类问题：1 个通用入口仍可走到已停用功能的执行边界、1 个 MCP 工具描述仍推荐停用能力、2 类仍可触发的前后端残留、1 个成功返回的空操作 API。下面区分当前路径、历史条件路径和兼容空壳；不将所有 legacy 命名都判为缺陷。

## 1. P1：飞书 IM 可绕过专用入口的停用检查

- `MinoScout/mino_scout/plugins/service.py:93` 拒绝 `plugin.im.*`，`:154` 拒绝旧 `messages_*`。
- 但同文件 `:112` 的 `plugin.cli.feishu` + `action=command` 走通用 `cli_bridge.call`，不经过 `_feishu` 的限制。
- `MinoScout/mino_scout/plugins/cli_bridge.py:284-325` 的通用命令检查未拒绝 `im`；查询消息和写入消息命令都能到达 `_native`。
- 同文件 `:142-145` 还主动为 `command[0] == 'im'` 选择机器人身份 `--as=bot`。这不是单纯未删除的历史文件，而是当前可执行分支。
- 验证：mock 授权与 `_native`，真实调用 `cli_bridge.call`；`im +messages-list`（read）及 `im +messages-send`（write）都进入 `_native` 一次。没有启动官方 CLI、没有发出消息；是否由当前官方 CLI 接受这些具体命令不在此次验证范围内。
- 建议：在共享 CLI 命令边界拒绝飞书 IM 命令族，移除 bot 身份分支；保留文档/表格读取、官方授权和明确保留的 Meego 工作项功能。

## 2. P1：MCP tools/list 仍向 Agent 推荐已移除的 IM 能力

- `MinoNexus/mino_nexus/assistant/assistant_tools.py:914` 的 `forward_tool_specs` 明确列出 `plugin.im.send/history/ack/upload_image`。
- `MinoNexus/mino_nexus/api/rMcp.py:64-81` 将这个规格直接加入 `_tools_payload`，所以它会进入客户端可见工具说明，不只是历史文档。
- 当前 Scout `plugins/service.py:93-94` 明确拒绝这些调用；Nexus `api/rRuntime.py:883-884` 的插件调用 HTTP 入口也拒绝。
- 影响：Agent 仍可能根据现行工具说明选用停用接口，得到失败后再次寻找节点或重试。此次未验证模型实际重试次数。
- 验证：从源码 AST 提取并执行 `forward_tool_specs`，确认实际生成的描述仍包含 IM 发送与历史读取。
- 建议：清理发布给模型的规格与示例，不只修改 Skill；通用转发边界也应一致表达能力已停用。

## 3. P2：全局设置仍加载群聊策略和 IM 附件语音配置

- 当前挂载链：`MinoWorkbench/src/domains/settings/nodes/NodesPage.tsx:165` → `NodeAssistant.tsx:17` → `ConversationSettings.tsx:48-49` → `MediaSettings` / `GroupPolicies`。
- `GroupPolicies.tsx:18-26` 仍读取身份和群策略，仍提供编辑/保存/启用群策略；`queries.ts:35-36` 的身份读取每 20 秒刷新。
- Nexus `api/rAssistant.py:503-517` 仍提供群策略读取和写入，`assistant/assistant_conversation.py:271-289` 仍写数据库。
- `MediaSettings.tsx:12-16` 仍读取、写入 ASR 配置；Nexus `api/rAssistant.py:554-570` 仍接受设置。
- 但 IM 入站 `assistant/assistant_gateway.py:210-212` 已是空处理。`assistant_media.py:41-46` 的附件来源仍是已停用的 `plugin.im.attachment`，且本次搜索没有发现 `ingest` 的生产调用方。
- 影响：当前页面仍发出无效功能的读取请求，允许保留/保存无法通过当前 IM 入站使用的配置；不能据此声称语音转写服务仍在后台运行。
- 验证：源码断言确认上述组件仍挂载；没有运行浏览器或写生产配置。
- 建议：保留正常展示偏好，撤下群策略、IM 渠道能力表和 IM 专用附件配置；历史数据不必删除。若 ASR 有新的独立入口，先明确并迁移到该入口。

## 4. P2：查看历史消息仍尝试调用停用的 Scout IM 历史接口

- `MinoWorkbench/src/domains/assistant/TurnDrawer.tsx:24-25` → `queries.ts:53-54` → `api/assistant.ts:203` → Nexus `api/rAssistant.py:243-298`。
- 对有正文的记录，Nexus 正常读取已有正文，这是应保留的历史展示。
- 对没有正文、surface=im 且旧绑定仍有效的记录，`:281-289` 仍调用 `plugin.im.history`。
- 当前 Scout 已拒绝这个能力，或插件依赖先拒绝；但 `:290-291` 把所有 `PluginCallError` 解释成“节点离线，正文暂不可见”。前端又提供重新读取按钮。
- 影响：历史记录会引导继续访问停用能力，并把永久停用/依赖缺失误报成暂时离线。只有满足历史记录与绑定条件时才走该分支，不是所有记录都触发。
- 建议：保留已保存正文；缺正文的旧 IM 记录明确返回“历史渠道已停用，正文不可获取”，不继续发起 IM 调用，不提示按离线问题恢复。

## 5. P2：已停用的别名治理 API 仍返回成功

- `MinoNexus/mino_nexus/navigation/atlas/nav_alias_governance.py:1-17` 明确标注已停用，`apply_governance_to_doc` 原样返回 `(doc, 0)`。
- `MinoNexus/mino_nexus/api/rNavFsm.py:478-494` 仍注册 `POST /{app_id}/alias-governance/apply`，存在 draft 时返回 `ok=true, changed=0`。
- 验证：直接执行该纯函数，确认对象未改写、数量为零。本次未发现 Workbench 当前调用方，所以它属于仍对外暴露的兼容空壳，不能说当前 UI 还在执行治理。
- 建议：明确返回 410 或从公开入口移除；保留正常的 Atlas 命名及手动编辑机制。

## 截图中的钥匙串问题

四仓与已安装技能的相关源码搜索没有发现 `security find-generic-password`、`find-internet-password` 或显式 keychain 读取实现。Scout 当前 `plugins/secret_store.py` 是私有文件存储。

已实际执行 `MinoScout/tests/test_plugin_status_no_keychain.py`，结果 `test_plugin_status_no_keychain OK`。该测试覆盖心跳插件状态不启动 CLI/秘密存储，以及秘密存取不调用 OS 凭据 API/子进程。它不证明外部 Codex 客户端、旧安装二进制或历史临时脚本不会触发钥匙串；截图不足以定位当时运行的具体命令。

## 未作为缺陷计入

- 手动 MCP token：Nexus HTTP 文档明确仍支持，与 OAuth 并存，不是停用功能。
- Scout CLI 的旧参数解析、旧记录读取、legacy Web lane：当前兼容路径，不因命名为 legacy 就删除。
- `rProjectCases.py` 的旧编译入口、`rNavFsm.py` 的旧步骤键绑定入口返回 410：已经停止执行，仅有入口兼容，和继续运行旧功能不同。
- Nexus `local_executors` 的生产调用仍存在，但其中也包含当前合同认可的本地能力；没有充分依据把整个模块判为应停用。
- 不自动更新已安装 Skill、不修改 AGENTS 路由、不删除历史数据库或记录。

## 验证产物

- `/Users/changpengcheng/code/mino/build/retired-feature-audit/verify.py`
- `/Users/changpengcheng/code/mino/build/retired-feature-audit/verification.json`

前者为隔离源码/mock 检查，不是设备业务测试。此次仅新增审计文档和上述取证脚本，没有改产品源码或线上环境。
