中文翻译；[英文主版本](testing-extensions.md) 是 Agent 默认入口。用户回复使用用户语言，原文/UI/标识/API 字面量保留。

# API、矩阵、页面资产、报告与缺陷回写

本页只描述源码已经接线的接口。先核对执行 Scout 的实际版本与可用能力；源码存在不表示当前节点已安装。Android/iOS 测试构建网络 SDK 与租约 backend 已接线且通过主机真实 HTTP 验证；未接入的 App、当前节点未安装版本和未验收真机不能假定可用。Web Chromium 原执行通道的弱网已接线并通过真实浏览器/HTTP fixture验证。

## API 与前置准备

使用 `case.api.request/get/post/put/patch/delete`，响应通过 `response.expect.status/json_field/header/latency/schema` 核验；`response.observed(path)` 可交给 `case.nexus.assert_equal`。请求及断言绑定本次观察。只记录指定 `capture_fields`，正文只留大小与 SHA，令牌脱敏。

配置在本账号 Scout，通过 `scout_testing_settings/configure` 管理；脚本只引用 profile 名称。禁止将密码或令牌写入脚本、输入矩阵或 Nexus。写超时、取消和不完整回执不能自动重发，原资源保留未知写隔离。纯接口任务选择 `platform=api` 的应用渠道和 `device.list` 实际返回的 API 执行节点；不要伪装成 Web 或要求浏览器。准入需要 `api.testing` 合同与连通的 `api` executor/channel。`config.yaml` 应用身份为 `platform: api` 与 `url`；Nexus 环境渠道为 `kind=api,platform=api,field=base_url`，不是无平台的 server 运维渠道。

API 脚本使用 `case.api`，不调用 `case.init`。相对路径基于本次冻结环境地址；profile 的 base_url 必须一致，跨 origin 请求拒绝。读、写 HTTP 的完整回执都可映射 `CASE_ACTIONS` 的 `api.request`，冻结验证计划用 `app_key=api`、完整请求地址 control、实际字段名。部署时先更新支持 API 词表的 Nexus，再更新 Scout；旧节点没有 API 公告不能执行。

数据准备在独立 `source_context.purpose=prepare` 任务中完成；用真实响应核验所创建对象，`case.data.bind` 输出对象与账号，按既有资产准备协议回写后恢复原用例。准备成功不计业务 PASS。定位、参数或工具用法问题由 Agent 查证修正，不让用户手工造数据。

## 数据矩阵

`case_run.case_matrix` 按源用例 ID 或脚本路径声明多行 `{id,inputs}`。行 ID 唯一；共同输入来自 `case_inputs`，行输入覆盖同名字段。每行独立 execution unit、session、attempt 和冻结输入哈希；源 case_id 不变。相同用例、设备的结果不得互相覆盖，也不得把其中一行通过当成全部输入通过。

## 页面资产

编写阶段调用 `case.assets.capture_page(app,page_key)`：使用当前真实、完整的 Scout 结构生成唯一选择器，逐个回读后发布 `page_snapshot`，禁止猜坐标。输出返回控件 ID 与 label，不要求人维护页面资产。

正式用例通过 `case.assets.use_page(app,asset_id,version=...)` 取固定版本，校验应用、平台、环境、包与构建，再验证当前页面和每个定位。失效时 Agent 使用新的 Scout 观察重新探索生成，保留原失败证据；不得让用户手动点一遍，也不跳过原业务断言。页面身份与定位成立不等于业务条件成立。

## Allure

每例封存后生成本地 Allure 源结果；结束任务自动汇总，或调用 `task_report`。渲染使用 Allure 3.33.0，运行时配置在 Scout。报告与原始结果保存在账号隔离资产库 `reports`，不在 Nexus 数据库/临时文件或脚本仓。Workbench 使用 Allure 查看和下载；离线原节点明确证据不可用，缺实例生成 broken/skipped，不从服务端摘要补造通过。

## 缺陷自动回写

Scout 对已封存、正式用途且含绑定观察的业务失败自动入队 Jira/Meego；准备、编写或无有效断言的基础设施失败不建产品缺陷。`task_defects_status` 查看原节点回执，`task_defects_sync` 核验并继续已排队工作。

每次复现附原文、预期/实际、构建、脚本版本、观察编号与本地证据 ZIP。Meego 必须配置实际附件字段；部署浏览链接不能从 API 地址猜。创建、评论、附件写结果未知只读核验，不因暂未搜索到或读失败再次写入。不同账号节点不能借用节点所有者的凭据发布其他账号的失败。多 Scout 创建先经 Nexus 的 owner/目标哈希/失败指纹唯一许可；只有索引和缺陷编号进入 Nexus，草稿/凭据/附件仍在本地。未知创建不因节点离线或等待超时转交其他节点重建；未取得协调回执（含旧服务不支持）保持队列，不退回无协调创建。


## 移动网络与弱网

Agent 先读取被测 App 网络源码；使用 `mino-scout mobile-network-sdk export --platform android|ios --destination <应用源码的测试构建目录>` 导出 SDK 和 INTEGRATION.md，自己接入、构建并经 Scout 安装验证。Android 沿原 OkHttp 客户端加 application interceptor；iOS 沿原 URLSession 与原认证 delegate 接入逐块接收/流式上传 hooks。禁止换成绕过证书/pinning的新客户端；只有二进制、拿不到源码或对应测试构建时明确报告具体阻塞，不让人点UI、造日志或手工维护资产。

`with app.network.expect_response(method="GET",path="/api/items",capture_fields=["data.id"]) as response:` 在业务动作前建立窗口；执行真实动作后用 `response.expect.status(200)`、`response.expect.json_field("data.id",id)`。预期离线失败用 `expect_failure` 和 `response.expect.failure("offline")`。不匹配旧请求，不重发写动作。

弱网作用域用 `with app.network.conditions(offline=True,latency_ms=0,download_bps=0,upload_bps=0):`；单位为毫秒/bytes per second，0表示无限速。`response.expect.conditions(...)` 和 `latency(max_ms,min_ms=...)` 核验本次请求的真实字节/持续时间/结束时租约，而非把配置ACK当断言通过。范围是 instrumented HTTP client，不是整个设备无线电。SDK 租约最长10秒，finally读回恢复；worker/连接丢失停止续租后 SDK 自恢复，缺恢复证据不解除资源隔离。失败日志自动入本地记录artifact，与Allure和缺陷附件共用，不增加用户操作。


Web 用相同 `app.network.conditions(...)` / `expect_failure` / `response.expect.conditions/latency/failure` 接口，需要该次执行 `web_capabilities` 包含 `network_conditions`（当前默认授权已加入）。作用域是原 Chromium page target；offline读回navigator.onLine，限速另用真实request字节/时长断言。不是宿主或所有tab弱网。finally恢复，worker退出由原进程树/context退役核验，不套用移动SDK的10秒租约；恢复缺证据保留隔离。


跨域请求用显式 `host` 与 method/path 共同匹配。冻结校验计划的网络对象 control 为 `METHOD HOST/PATH`（例如 `GET api.example.test/api/items`），field 为 status/error_code/latency/conditions/JSON字段路径，来自真实封存响应；不能由 Agent 编造 actual。应用 SDK 重启使 generation 改变时旧窗口拒绝复用，重启不重放上次遗留控制文件。控制写/ACK未知时仍必须恢复读回或隔离。

## 配置更新与工作台入口

`scout_testing_configure.settings` 按 profile 名称合并，不会替换其他 profile。例如 `{"api_profiles":{"orders":{"base_url":"https://api.example.test","auth":{"type":"bearer","token":""}}}}` 更新地址并保留原令牌。`{"api_profiles":{"orders":null}}` 删除配置；`auth:null` 或 `{}` 清除 API 认证。请求头 `headers` 和缺陷附加 `fields` 整体替换，省略则保留，`{}` 清空。读取只返回非秘密字段、已保存秘密/请求头/附加字段的名称，不把读取结果作为完整配置覆盖回去。跨进程写入以 owner-local OS 锁与原子文件发布保护。

Workbench 的节点「测试集成」入口配置 API、Jira、Meego；新建任务支持共同输入和 JSON 数据矩阵，结果显示输入组。运行输入仅留发送页内存，浏览器持久化仅保存原请求引用；刷新后的未知受理只查原请求，不重发缺少输入的载荷。

Allure 报告使用持久递增的发布代次，迟到的旧构建不得覆盖新索引，不用不完整报告覆盖完整报告。下载核对固定 report_id 与 SHA。原 Scout 重新连接时按账号隔离的分页索引恢复缺源报告；封存源/HTML损坏明确报完整性错误，不伪造通过。renderer 在本地临时目录安装、固定版本回读后发布；中断不替换已有目录。

Jira/Meego 自动回写遇到429保存Retry-After，下次守护线程/节点重启仍遵守等待时间。Jira查询游标和Meego查询/评论页全部读完后才判定查重；重复游标、超过有界页预算或缺分页证据拒绝创建。未知写仍只读恢复。生产路径已接入跨节点唯一创建许可与真实issue共享；创建回执未知时许可不转交、不重放，不能把接口搜索索引暂未可见理解为“允许再创建”。

旧Allure源与报告不可变。具有明确execution_unit_id的原Scout记录重新封存source_v2_源；缺实例身份明确report_source_execution_identity_missing，不猜矩阵行、不从摘要补造通过。新源、HTML与ZIP仍与生成资产同处本地库。

Allure库报告采用allure_library.v2绑定：生成阶段关闭默认外发统计，独立iframe内的Storage仅驻留该报告页面内存，CSP只准内嵌/data/blob资源；不增加allow-same-origin，不读取Workbench凭据。旧封存HTML/ZIP不可变，新格式生成新报告。

## Web 跨源 iframe 与批量遍历

跨源 iframe（支付地址表单、第三方登录、风控挑战页）是普通 UI 组件，不因同源限制放弃用例。`app.hierarchy()` 会在每个跨源子 frame 内采集并合并节点，附带 `frame_path`、`frame_selectors`、`frame_url`、`cross_origin`、`node_ref`、`snapshot_id`；`bounds`/`center` 已平移到整页坐标。`observation` 里 `cross_origin_frames_hidden`（无布局盒）与 `cross_origin_frame_errors`（detached、选择器不唯一、`evaluate` 失败）分开计数，只有后者才置 `missing=["cross_origin_frame"]`。

三种用法：`app.tap_node(node)` / `app.fill_node(node, text)` 按观察节点操作（`<select>` 自动 `select_option`，stale 返回 `stale_node_ref` 的 blocked）；`app.frame([...选择器链])` 返回 `_FrameScope`，限定到该 frame 内 `tap/input/fill/tap_text/wait/hierarchy/text`；`app.tap/app.input/app.hierarchy(..., frame=[...])` 在既有动作上传 frame 链。选择器链用 `iframe[id|name|title|src]` 唯一者优先，否则 `iframe >> nth=N`；多级按外到内。`frame=` 只支持 Web，其他平台返回 `web_capability_platform_invalid`。真实验证码或银行 3DS 跳顶层仍按业务前置，不属于 frame 兼容。详见 `docs/web-cross-origin-frames.md`。

批量遍历不要复制脚本：用 `case_run.case_matrix` 按脚本路径列 `{id,inputs}` 行，同一 `case_id` 每行独立 execution unit，行数上限 10000。遍历任务另加 `case_wall_budget_sec`（0 保持单例默认，范围 0..86400，矩阵展开后统一裁剪，用例自带更短值优先），让卡住的单个数据行收口为 blocked 而不是拖住整批。并行度由 `MINO_WEB_PLAYWRIGHT_LANES`（节点 lane 池，默认 8，1..64）、`MINO_WEB_RUN_MAX_LANES`（单 run 预留上限，默认 8）、`MINO_WEB_LANE_WAIT_SEC`（抢 lane 排队，默认 30，0..300）共同决定，有效并行 = min(该 SN 用例数, run 上限, 空闲 lane)。lane 池按节点共享，run/debug/script/headed/headless 不另开容量；完成顺序轮转交错，进度按 `case_receipts` / `observability.active_cases` 看，不用「前几个商品」判断。需求测试与全场景遍历是两类任务：前者逐条原文断言、默认预算；后者用矩阵展开、压单例上限、并行消化总量，部分超时不等于整批通过。详见 `docs/data-sweep-runs.md`。
