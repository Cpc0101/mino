# 官方知识与 Mino 调用适配

[英文入口](SKILL.md)。这份技能只解决“选什么工具、参数怎么传”，不自行启动测试、安装工具或操作被测 UI。

- 首次进入一个操作时，用 `cli_capabilities` 读取该 Scout 已安装 CLI 的版本、所选命令帮助及 schema_hash；按节点/命令/版本缓存。旧部署缺工具时，只查一次该命令 help 并保留具体缺口。
- 官方参考版本不等于执行节点版本。command_supported=false、帮助截断或参数缺失时不猜；仅根据明确错误修正一次。权限错误按 onboarding 修复，429 沿实际等待提示退避；未知写先核对，不能为确定是否成功而重放。
- 需求正文按需读 [doc-fetch](references/upstream/doc-fetch.md)，Wiki 读 [node-get](references/upstream/wiki-node-get.md)，表格先读 [workbook](references/upstream/sheets-workbook.md) 再读 [read-data](references/upstream/sheets-read-data.md)，结果回写读 [write-cells](references/upstream/sheets-write-cells.md)。原文快照、提交及 SHA256 见 [锁文件](references/upstream.lock.json)，不一次加载全部上游资料。
- 上游原文中的相对链接按锁文件的原 upstream_path 所在目录和固定 commit 解析，不按本地扁平目录解析。仅清单六份文件随包提供，缺少的进阶资料/脚本不代表本地能力；按需查固定提交的原路径，操作仍核对当前节点帮助。
- 官方 `lark-cli domain shortcut --flag=value` 转成 Mino MCP 的 `command=[domain,shortcut]`、`options={flag:value}`。不运行上游 shell、安装/登录步骤、本地脚本；不借此绕过 Mino 的来源、身份与读写边界。资源 URL 和 user/bot 由当前桥接验证，本地路径、自定义 API 地址与凭据参数不支持。
- 分清进程输出截断、上游分页/截断、真实源条数。ok=true 和非空结果不是读全；长编号不使用格式化显示值代替原始值。用例来源仍固定 Wiki/工作簿/子表/range/revision/完整 ID；回写沿原用例→行映射读回值和样式。
- Figma 见 [适配契约](references/figma.md)。当前 Mino 是只读 REST，不是官方 `use_figma` 脚本执行器；设计数据不是被测页面定位、截图或 PASS 证据。业务理解读 [product-context](../product-context/SKILL.md)。
