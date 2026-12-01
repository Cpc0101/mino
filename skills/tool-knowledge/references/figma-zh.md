# Figma 来源读取契约

官方资料：[MCP 指南与技能](https://github.com/figma/mcp-server-guide/tree/b87e166152958ad0cac17c709db63c7cf0e40e56)、[REST OpenAPI](https://github.com/figma/rest-api-spec/blob/af027cd20aca8326a41115e4d15bbdf875158e81/openapi/openapi.yaml)。Figma 技能受 Figma 开发者条款约束；本包未将其复制或改写为 MIT 许可内容。

## Mino 当前实现

Scout 的 `mcp/figma` 插件私密保存个人访问令牌。Workbench 在节点 → 设计来源中配置令牌，请求和上下文文档都不携带令牌。插件只访问固定的官方 HTTPS GET 端点，不运行任意 MCP 服务器或可执行脚本。已保存凭据不能证明其权限范围或文件访问能力；检查操作只证明基础身份可访问。

1. 发现 `figma_read`。用设计 URL 执行 `operation=index`，返回页面/画框 ID、流程起点和 `version`；沿 `next_offset` 读取到 `complete`，后续分页继续使用同一个已返回的版本。需要页面级原型起点时使用 index 的 `section=flow_starting_points` 分页；画框快照不能声称已读取这些父页面字段。
2. 只选择相关根节点。`operation=snapshot` 要求 `version` 和根节点 ID（或链接中的 node-id）。分页读取 `section=nodes|interactions|flow_starting_points|gaps`。`complete` 仅表示该页的该 section 已读完；`scope.complete` 只表示所选子树完整，绝不表示整个文件完整。没有根节点时使用 index，不要导出整份文件。
3. 对相同的节点 ID/版本执行 `operation=images`，返回临时 PNG 渲染 URL。将其视为设计参考，不要把签名 URL 当作持久溯源信息；持久的引用依据是节点与版本。
4. 为新的 QA 设计上下文调用 `quality_document_figma`，把完整的规范化子树快照保存为不可变项目文档；再用 `quality_requirement_document_bind(role=design)` 绑定该修订。稳定的 request_id 会重放原导入而不重新读取来源；更新使用 document_id 和 expected_revision。
5. 从已冻结的上下文读取 `quality_context_get` 的 design sections。设计属于声明内容，不是运行时验证结果。评论和版本列表读取的是当前、未固定的数据，并会暴露上游分页；它们不能作为验收规则。读取版本列表时先读完本地页，再用 next_cursor 且 offset=0；只有 all_pages_complete 才证明上游列表已穷尽。

交互只来自 Figma 显式的 `interactions`（trigger/actions）；旧式 transitionNodeID 的触发方式未知。落在所选根节点之外的连线是缺口，不是产品功能缺失。没有原型交互不能证明元素不可交互。节点 ID、边界和图层文本都不是 DOM 选择器或运行时坐标。

固定版本的快照页共享按凭据隔离、带哈希校验的 Scout 缓存，最长十分钟。`cache_hit` 表示复用此前读取的设计数据，不代表刚完成授权或已观察运行中的应用。切换凭据会改变缓存身份；index 和当前评论不缓存。已有的 execute-only 工作流使用冻结上下文，不重新读取 Figma。

401/403：修复凭据、权限范围或文件共享；404：核对准确的文件、节点和版本；429：遵守 retry_after，持续重试时停止；响应过大：缩小根节点范围；版本或作用域不匹配：保留缺口。来源 API 失败时，不得用浏览器点击替代。
