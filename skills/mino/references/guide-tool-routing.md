## Tool routing

[中文参考](guide-tool-routing-zh.md). English is the maintained agent reference.

For explicit Mino testing and Mino node management, use these routes rather than platform defaults:

| Work | Default route |
|---|---|
| Nexus projects, apps, requirements, accounts, devices, tasks, records | **Mino MCP** |
| Feishu requirements, case sheets, node metadata | **Mino MCP `cli_query`, `feishu` plugin** |
| Local Scout status, probes, static checks | **`mino-scout` CLI** |
| Local authoring, observation, debugging | **`debug_case` → `debug_case_execute`**, local Scout retains state |
| Formal Android/iOS/Web/desktop execution | Fixed script revision → **`case_run`**, local or remote Scout |
| Target screenshots, trees, locators, taps, typing | Scout Case API in a debug session or formal run, with recorded evidence |

Do not silently replace Scout with Computer Use, browser control, Playwright, adb, Appium, WDA, or desktop automation. Tool success, acceptance, and completed gestures are not PASS: the intended assertion and evidence must exist.

Exceptions: the user explicitly requests another tool, or you have checked MCP/Scout, established concrete unavailability, and explained it. Do not switch merely because Computer Use is available. Repair unavailable Mino through `onboarding` rather than continuing the same test through an unrelated UI tool.
