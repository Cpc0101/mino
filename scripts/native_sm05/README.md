# CCG 测试中心：原生脚本接入

入口是已配对的 CCG Web/PWA 的 `/pwa#testing`（顶栏检查单图标，或多 Agent 中心 → 测试中心）。使用 Nexus 账号登录。项目选择器只列当前账号有权使用且已配置的组合。最近任务是账号历史，不受上方脚本选择过滤。

## 发布一个版本到目录

目录是管理员控制的**可执行版本白名单**，不是项目、设备或业务原文的真源。项目和应用、脚本仓 URL、应用绑定、环境渠道必须已在 Nexus 正确配置。目录不会向 Git 推送、修改项目配置、拉取飞书文档或授予业务验收资格。只允许已审查的代码与依赖：测试文件和 Playwright 配置会在 Scout 工作进程中运行。

脚本仓包含：

- `native/package.json`、`native/package-lock.json` 和 `native/<case_id>.spec.ts`，脚本里恰好一个同名 Playwright Test。Web 用 `process.env.BASE_URL`。不导入 Mino SDK。
- `tests/<source_id>/source/{cases.csv,canonical.json}`。CSV 首列用例 ID，另含 title、steps、expected。canonical.json 需提供 requirement_id、csv_columns、expected_count 和 content_sha256（去除表头后的二维字符串数组，UTF-8、非 ASCII 不转义、JSON 无多余空格，SHA-256）。
- 脚本显式用 `info.attach` 输出观测值，支持 JSON、PNG、ZIP。报告保留断言名称、行号和错误，不推断成功断言的 actual。

在 mino 仓根运行下例，先在环境里设置实际的仓库路径、已审核的完整提交 SHA、无凭证仓库 URL、Nexus 项目/应用/渠道 ID、槽位和站点源地址。明确指定用例，不扫描并自动发布工作区。脚本只读 Git 提交，不读取未提交副本：

```sh
python3 scripts/native_sm05/catalog.py \
  --repo "$SCRIPT_REPO" --revision "$REVIEWED_SHA" --repo-url "$REPO_URL" \
  --project-id "$PROJECT_ID" --app-id "$APP_ID" --env-profile test \
  --env-surface "$SURFACE_ID" --sn "$WEB_SN" --base-url "$SITE_ORIGIN" \
  --source-id custom-trade-phase-3 SM-05 > web.release.json
```

同源多条用例在末尾追加 ID。其他版本、来源、环境、设备分别生成数组，合并时拼接数组元素而非嵌套数组。检查后原子替换 Nexus 只读目录文件。目录最多 512 条、1 MiB；同一目标和版本不要重复用例 ID。每批最多 32 条，仅同项目、应用、环境、渠道、设备、Git SHA、依赖锁、目标地址的脚本可同批。每批一个任务，每条独立记录，单设备按目录顺序串行。

## 进程配置

1. **Nexus**：`MINO_NATIVE_CATALOG` 为目录 JSON 的绝对文件路径。未配置时才回退到单个 `MINO_NATIVE_WEB_JSON`。非法目录不回退到老版本；允许查看原报告，不允许复跑。目录变更后刷新页面。
2. **Scout**：在匹配的 `native/` 目录执行 `npm ci --ignore-scripts --no-audit --no-fund`，Web 另执行 `node node_modules/@playwright/test/cli.js install chromium`。设置 `MINO_PW_RUNTIMES` 为 JSON 对象，键为完整提交 SHA，值为含 package-lock.json 和 node_modules 的绝对目录，最多 16 项。锁一致的版本可复用同一目录。单版本仍支持 `MINO_PW_REVISION` 和 `MINO_PW_HOME`。有新版本时先更新依赖、重启该 Scout 确认注册，再开放目录。
3. **CCG Gateway**：`MINO_NEXUS_URL` 为 Nexus 根地址，不含 /mcp；远程为 HTTPS，回环支持 HTTP。网关不接受用户传入命令、Git 地址、服务器端口或任意 URL。
4. **iOS**：在 Mac 上用真实 Appium 3 + XCUITest Driver，为每个设备分别启动专属的本地 Appium 服务。用 `MINO_APPIUM_IOS_JSON` 向 Scout 提供 JSON 对象，键为 UDID，值为不重复的本机数字端口（1024–65535，最多 32 个）。设备必须接入；模拟器必须已启动且在映射中。为不同实例配置独立的 WDA 端口与派生数据目录。目录生成命令用 `--bundle-id` 替代 `--base-url`，改用对应 iOS 应用、渠道、UDID 和真实来源。不要把 Web 用例改名充当移动用例。

```sh
export MINO_PW_RUNTIMES="$(python3 -c 'import json,sys;print(json.dumps({sys.argv[1]:sys.argv[2]}))' "$REVIEWED_SHA" "$SCRIPT_REPO/native")"
export MINO_APPIUM_IOS_JSON="$(python3 -c 'import json,sys;print(json.dumps({sys.argv[1]:int(sys.argv[2])}))' "$IOS_UDID" "$APPIUM_PORT")"
```

iOS 复用 Playwright Test 作为 TS 发现、断言与报告工具，不启动网页浏览器。Scout 以 Appium W3C 创建会话并校验 UDID、Bundle ID；脚本通过 `APPIUM_SESSION_URL` 使用已分配会话，可读取 `APP_BUNDLE_ID`，不自行创建或删除会话。Scout 在 finally 删除会话，回执不明确则隔离。示例见 [IOS-SETTINGS](examples/IOS-SETTINGS.spec.ts) 和 [SHOP-ENTRY](examples/SHOP-ENTRY.spec.ts)，仅用于工程检查，不是 Hi3D 业务资产。独立运行 iOS 示例需外部先创建匹配会话并传入会话 URL，由创建者负责回收。

## 操作和故障恢复

- 勾选脚本 → 运行 → 查看任务、报告及附件。选择其他项目或版本会重置勾选。取消请求不代表资源已经释放。
- 不确定提交结果时点“核对未确认请求”，不重新点击运行。复跑创建新任务，必须是原批次、原顺序、原版本，原任务已停止、记录封存且全部资源释放。
- 设备离线、版本未安装时看目录提示；附件 503 等待原 Scout 恢复。历史报告读取不依赖目录或在线节点。撤下版本请移除目录项，不删除历史任务。
- 任务 done 只指运行结束。原生通道的 passed 是框架结果，Mino 业务状态仍为 blocked / native_passed，不授予正式 PASS。
- `verify.py` 是旧版单预设的模拟传输冒烟，不是实际节点验收。真实环境需通过 CCG 操作，核对 Nexus 任务、Scout 回执、附件摘要和 iOS 会话关闭。
