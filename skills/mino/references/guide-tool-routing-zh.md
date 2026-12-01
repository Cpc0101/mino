中文翻译；[英文主版本](guide-tool-routing.md)。按需阅读，保留原文/UI/API 字面量。

## 强制路由

只要任务属于 Mino 的测试或 Mino 节点管理范围，按下面选路，不要按平台默认偏好换工具：

| 工作 | 唯一默认路径 |
|---|---|
| Nexus 项目、应用、需求、账号、设备、任务、记录 | **Mino MCP** |
| 飞书需求正文、用例表格与节点信息 | **Mino MCP `cli_query` 的 `feishu` CLI** |
| 本机 Scout 状态、探测、静态检查 | **`mino-scout` CLI** |
| 本机编写、观察与调试 | **Mino MCP `debug_case` → `debug_case_execute`** → 本机 Scout 保留现场 |
| 正式执行 Android / iOS / Web / 桌面用例 | 固定脚本版本 → **Mino MCP `case_run`** → 本机或远端 Scout |
| 被测页面截图、控件树、界面定位、点击和输入 | 用例脚本里的 Scout Case API，经调试会话或 `case_run` 留存证据 |

**禁止默认改用**平台 Computer Use、浏览器控制、Playwright、adb、Appium、WDA 或桌面自动化工具来代替 Scout。调用工具成功、Scout 接单或动作走通都不等于测试通过；只有目标断言和证据成立才算通过。

只有两种例外：

1. 用户明确指定使用其他工具；
2. 已检查 Mino MCP/Scout，确认不可用，并先向用户说明原因。

不能因为当前客户端同时提供 Computer Use，就静默切走。Mino 不可用时先走 `onboarding` 修复，而不是用别的 UI 工具继续同一测试。
