# 七项测试能力实施记录

2026-11-29。本文件记录四仓未发布源码与实际运行过的开发验证。当前交付范围按用户确认：先完成能力源码，不等待本机不存在的Android/iOS应用源码；不宣称真实手机、真实缺陷租户或线上部署已验收。

## 已接线

- Scout `case.api`：真实 HTTP、冻结响应、状态/字段/头/时延/Schema 断言，指定字段取证、凭据脱敏、写失败不重发。Nexus → Scout 的矩阵与运行身份已透传。
- Allure 3.33.0：封存记录产生标准结果，跨 Scout 分块汇聚，本地资产库渲染自包含 HTML 与 ZIP；Nexus 保存有界索引，不落报告字节。缺实例为 broken/skipped。Workbench 主报告按钮、隔离 iframe 与 SHA 下载验证。
- 数据矩阵：共同输入与行输入合并，独立 unit/session/attempt，源 ID 不变；按精准 unit 更新，重复行/目标歧义/超大矩阵拒绝。封存报告索引与缓存一致性已修复。
- Jira/Meego：正式业务失败自动入本地 outbox，认证 Scout 守护线程周期恢复与发送；指纹查重、复现评论、证据 ZIP 上传后回读，未知创建/评论/附件只读核验。新增 Nexus HTTP/MCP 和 Workbench 回执界面；本地凭据跨账号拒绝。
- 页面资产：完整 Scout 结构生成唯一原生选择器，逐个读回数量后发布；复用校验目标与构建及实时定位，失败恢复页面配置，重复采集文件幂等。源码 skills 与 agent_guide 已补接口说明，未更新已安装技能。

## 本轮跑过的验证

Scout：

- `scripts/check_agent_capabilities.py --renderer /opt/homebrew/bin/node /tmp/mino-capability-deps/node_modules/allure/cli.js`：真 HTTP、真 Allure HTML（约1.46MB）、5个断言（4通过/1预期失败）、缺实例、导入幂等、不可变报告、正文脱敏、脚本仓无报告。
- `scripts/check_defect_writeback.py`：本地 HTTP Jira/Meego fixture，2个建单、6份附件；创建/评论/附件已提交但响应500后的只读恢复、不重复写入、准备/编写排除、owner 隔离、凭据脱敏。
- `scripts/check_page_assets.py`：离线合成结构契约；唯一选择器、无坐标、幂等、定位回读、失败回滚与构建失效。
- `scripts/check_execution_hardening.py`：现有隔离守门通过，未改此用户原有文件。

Nexus：

- `tools/check_agent_capabilities.py`：临时数据库，2个矩阵实例独立判定、歧义拒绝、封存任务报告索引、热缓存/重载一致、只存索引、跨账号拒绝、协议往返。
- `tools/check_execution_hardening.py`：现有隔离守门通过，未改此用户原有文件。
- `tools/arch_report.py --check`：零分层违规；两份 protocol.py 与协议文档 `cmp` 一致。

Workbench：`typecheck`、`verify`、`build`、`lint` 返回0；全量 lint 有5条现有 Hook warnings，新 Allure/Defect 组件无 lint 错误。

这些不是线上或真机业务验收；没有真实 Jira/Meego 建单、部署、全局安装或改真实 mino.db。

## 先前遗留事项（历史检查点，最新状态见文件末尾）

1. **移动端原生文件交换与真实 App 接入仍需真机验收。** Android/iOS SDK、只读断言、失败附件、弱网租约及 Web CDP 已实现并通过真实主机SDK/HTTP和Chromium验证，详见下节；不能把主机fixture说成adb run-as / devicectl真机成功。需要实际应用源码和测试构建完成Agent接入、安装及真实业务操作验收。不是任意未接入二进制HTTPS或全设备无线电模拟。
2. API 独立平台、节点公告/准入/环境URL冻结、静态准入与真实独立worker已经补齐。已验证ScriptRecords.submit→spawn→固定Git checkout→真实HTTP→落盘和Nexus record.sync/实例投影；完整Nexus正式入口到派单、真实Scout worker与生产record.sync整链已在后续check_api_dispatch验证。
3. Allure并发代次、完整性错误和renderer原子安装已收口；重连恢复已接线并有分页/账号契约验证，仍需多节点真实恢复整链。旧源缓存没有executionUnitId会拒绝，需要明确迁移策略。历史趋势不是本次七项必需功能，不作为额外无限扩展的完成门槛。
4. 缺陷守护线程/真实子进程重启恢复、分页与429等待已验证；跨节点创建许可、共享真实issue回执及未知创建不转移已补齐，生产daemon与显式sync固定通过认证Nexus callback。八进程竞争及两个独立Scout outbox→真实Jira HTTP fixture→Nexus callback已跑通。真实Jira/Meego租户字段/附件语义仍不能由fixture替代。
5. 页面资产真实Chromium结构、选择器回读、发布失败回滚、字段预算和新的编写片段重新采集已验证。移动真机、Agent自动失效重探索与准备依赖到正式运行的整链仍需联调；不把测试内重建编写片段当成Agent正式闭环已通过。
6. Workbench节点API/缺陷配置与矩阵输入/实例展示已接线并通过typecheck、lint、build和可执行JS契约检查。页面实际交互仍需端到端UI验证；运行输入不存浏览器，刷新未知请求只读恢复。
7. 各仓完整集成验证、发布版本/CHANGELOG与交付文档已统一收口，版本 0.1.37 / 0.1.180 / 0.1.155 / 0.0.86 提交并推送 main，运行时由 tag 触发部署；线上验收证据见发布记录。

## 工作区保留事项

四仓分别为 mino、MinoScout、MinoNexus、MinoWorkbench。本轮源码改动已提交并推送 main；Scout/Nexus 有用户原有 hardening/check 文件，不得删除或覆盖。禁止 pytest 或新增 tests/test_*.py。开发数据库须在临时 MINO_NEXUS_DATA_DIR；Scout 是 MINO_SCOUT_DEV_HOME。已安装 skill/Scout/AGENTS 路由不更新。

本轮新增 Scout postrun_errors.py 和 check_defect_writeback/check_page_assets；新增 Nexus loop/defect_writeback.py、task.defects.status/sync YAML、tools/check_agent_capabilities.py；Workbench DefectWriteback.tsx。完整差异以四仓 git status 为准。


## 移动网络与弱网实际进展（本轮）

- Android `templates/mobile_network/android/MinoNetwork.java` 为真实 OkHttp application interceptor；沿原客户端保留TLS/pinning/auth/retry，逐块上传/下载节流，离线在请求发送前阻断。iOS `ios/MinoNetwork.swift` 沿应用原URLSession及原认证delegate接入，SDK不创建转发session；真实InputStream上传与接收回调背压。均为测试构建组件，不伪装透明MITM或全设备无线电。
- Android `run-as` 与 iOS CoreDevice appDataContainer 原生文件交换adapter已接线；iOS用JSON文件回执并限制本地复制文件上限，不吞真实IO失败。尚未在真实手机验收。
- `runtime/mobile_network.py`：动作前固定request窗口、严格session/challenge/application/build/generation、完整有界JSON字段、冻结响应；控制与每次续租必须读回新ACK，断线停止续租，SDK最长10秒自恢复，旧进程控制文件不重放。应用重启的generation变化拒绝复用旧窗口；丢控制写ACK仍保留尝试身份，必须恢复读回或隔离。
- SDK导出CLI `mobile-network-sdk export --platform android|ios --destination ...` 与打包资源已加入。Agent读应用源码后按原网络客户端接入、构建和Scout安装；不要求人工点UI、维护页面资产或手工造日志。导出幂等，拒绝覆盖应用已有修改。
- Web `network_conditions_set/close` 用当前唯一Playwright executor在原Chromium page target配置；单独grant `network_conditions`，默认Web执行授权已补。offline读回navigator.onLine，限速断言读取真实request字节和时长，不把CDP send成功当PASS；finally恢复，取消/崩溃沿已有worker进程树/context退役核验，不套用移动10秒租约。
- 移动失败网络日志自动入RecordStore artifact，真实生成的Allure source ZIP附件已经核验。网络status/json/failure/latency/conditions断言共享冻结观察；与工作区新verification_plan门禁对齐，网络对象从封存method/host/path/field生成。显式host过滤可区分跨域请求。Nexus只保存索引，报告和日志不进脚本仓。

### 本轮实际运行

- Scout `scripts/check_mobile_network.py --jdk /tmp/mino-mobile-deps/jdk-17.0.21.1+2/Contents/Home --jars /tmp/mino-mobile-deps`：真实JVM/OkHttp/HTTP，非Android真机。
- Scout `scripts/check_mobile_network.py --swift`：Swift6真实URLSession/HTTP，保留原session配置，非iOS真机。
- 两种SDK均验证status/JSON/冻结响应、真实上下行节流和时延、离线服务端零请求、finally恢复、网络失败artifact及Allure附件、旧在途响应拒绝、多响应歧义拒绝、非法/秘密/缺日志证据拒绝、SDK导出幂等不覆盖、停续租后SDK到期恢复、重启不重放旧控制文件。丢控制ACK身份/清理检查的最新运行结果在工具记录核验后更新，不能预写通过。
- `xcrun --sdk iphoneos swiftc -swift-version 6 -target arm64-apple-ios15.0 ...`：实际iPhoneOS SDK交叉编译通过，未连接设备或签名安装。
- `PYTHONPATH=/tmp/mino-web-deps PLAYWRIGHT_BROWSERS_PATH=/tmp/mino-web-deps/browsers python3 scripts/check_web_network.py`：真实固定Playwright1.49.1/Chromium131.0.6778.33/HTTP；原executor、注册响应、状态/字段、实测上传下载及延迟、offline在线状态读回/零发送/finally恢复、脱敏事件通过。
- `scripts/check_web_observation_contracts.py`、`check_web_interaction_contracts.py`、`check_execution_hardening.py`通过；`check_worker_stop.py --browser`真Chromium取消/超时停止进程树、UNKNOWN不被覆盖与下次claim验证通过。未改这些用户已有守门脚本。
- Allure真实renderer、Jira/Meego本地HTTP fixture、页面结构契约全部重跑通过。Scout/Nexus用户新增`check_code_completion.py`也实际运行通过：源对象/触发动作/关键记忆绑定、真实HTTP准备配方丢回执恢复、原job/config保持、prepare/resume/cleanup各一次；Nexus为临时数据库HTTP/SQL/分页/导出/隔离/单次派发契约，不是实际App业务验收。
- Nexus两项capabilities/hardening检查本轮曾因并行改动中的workflow_reports模型未登记失败；模型更新到位后已重跑返回0。architecture检查通过，协议实现/文档cmp一致。Nexus全仓diff-check另发现用户文件`tools/check_agent_quality_contracts.py:34`尾随空白，未擅自覆盖该文件。
- Scout wheel真实构建并核对SDK Java/Swift/INTEGRATION资源包含与源码字节一致；没有全局安装。Workbench verify/lint/build重跑返回0，5条既有Hook warnings；新修改去掉“缺陷未提交”的固定误导文案，改为看执行任务回写回执，该文案修改后的verify/lint/build也已实际重跑通过。

临时依赖均在/tmp：JDK17、OkHttp4.12/Okio3.6及校验清单、固定Playwright/浏览器、Allure。未更新安装Scout、skills或AGENTS路由，未部署本轮能力。工作区新增preparation/verification_plan/模型/工作流代码来自用户并行工作，保留其改动，未把它们当作本轮独占修改。


## 本轮补齐（2026-11-29，未发布）

- Scout TestingSettings改为profile级合并/删除、显式清认证、留空秘密保留；owner-local OS锁保护跨进程更新，0600原子文件。public只返回非秘密值与已保存字段名。Workbench新增节点「测试集成」配置API/Jira/Meego；表单秘密不进Query mutation缓存，不写浏览器持久化或Nexus。
- Workbench新建任务支持共同输入/JSON矩阵/导入/生成组骨架，校验输入预算与凭据禁入。实例计数取服务端total；独立unit结果显示matrix_variant_id。浏览器仅保存请求引用，输入只留内存；刷新后不重发缺少输入的原载荷。
- Allure有持久递增发布代次和事务CAS，迟到构建不覆盖新索引、不以缺证据报告覆盖完整报告；下载绑定report_id。Scout重连按账号隔离分页索引恢复缺源任务。封存源/HTML损坏明确完整性错误。renderer真实npm安装到临时目录并读回固定版本后发布，中断保留旧目录；报告ZIP原子发布。
- 页面资产capture回滚边界扩展到文件写入/发布；节点字段类型/大小预算与敏感/可编辑输入排除。真实Chromium验证发现并修正原Web observe_control的role/value与name反转，生成控件使用精确可访问名称而非输入当前值。不生成坐标降级。
- Jira查询nextPageToken与Meego查询/评论分页；不完整/重复游标拒绝判定查无缺陷。429的Retry-After持久化，重新实例化outbox/守护进程仍遵守等待。Meego field_value保留JSON原生类型，按回显page_size判定结束，避免服务端缩小页大小后漏读。固定官方SDK源码commit f35d9ad3ad7b362722a54b16ea2697bf733ae8ee作为接口核对依据；本轮下载只在/tmp，TLS验证未关闭。

### 本轮实际跑过

- Scout `scripts/check_testing_settings.py`：12个独立子进程合并、不丢profile、留空保密、显式清除/删除、无效更新不落盘、owner隔离、0600，返回0。
- Scout `scripts/check_allure_installation.py`：真实固定npm安装/version回读、已有运行时幂等、注入安装中断保留旧目录、临时目录清理；仅临时安装，返回0。
- Scout `scripts/check_agent_capabilities.py --renderer /opt/homebrew/bin/node /tmp/mino-capability-deps/node_modules/allure/cli.js`：真实HTTP/Allure及新增封存HTML/源完整性，返回0。
- Scout `scripts/check_defect_writeback.py`：真实本地HTTP fixture的自动入队/丢写回执；429持久等待；两次真正启动新进程运行ScriptRecords._postrun_loop，恢复同一落盘outbox且没有重复建单/评论/附件；Meego数字/数组字段保持原类型，返回0。
- Scout `scripts/check_defect_pagination.py`：21次真实fixture HTTP，Jira游标、双方评论页、Meego过滤页、重复与不完整拒绝、服务端缩小回显页大小仍读后续页，返回0。
- Scout `scripts/check_web_page_assets.py`（隔离Playwright1.49.1/Chromium131）：原Scout DOM采集、精确role selector真实回读、复用、发布失败回滚、失效拒绝、新编写片段重采集、敏感/输入内容不落资产、无坐标/仓内资产，返回0。不是移动真机，不是正式Agent准备/恢复链成功。
- Scout page_assets/execution_hardening/code_completion/web_observation_contracts/web_interaction_contracts全重跑返回0；没有pytest、没有修改tests/test_*.py。
- Nexus `tools/check_report_generations.py`：8个真正独立进程事务分配连续代次、旧发布/覆盖降级拒绝、封存错误不覆盖、下载代次核对、缓存重载、owner分页，返回0。capabilities/hardening/code_completion/arch_report全部重跑返回0，协议两份cmp一致。
- Workbench `node scripts/check-testing-capabilities.mjs`：实际执行转译后的TS矩阵/请求恢复/节点路由逻辑，返回0。最新verify/lint/build返回0，lint仍有5条既有Hook warnings。未把typecheck/契约脚本当作浏览器交互验收。

本轮仍未做API独立平台、跨节点缺陷创建仲裁、移动真机接入或多节点/Agent正式链最终验收；目标保持active。没有提交、推送、部署或安装更新现有Scout/技能。


## 独立API目标与跨节点缺陷创建协调（后续补齐，2026-11-29）

- Scout新增ApiExecutor，通过真实httpx/jsonschema readiness公告唯一api{node_id}目标及api.testing合同；API不提供UI能力，core/Case在任何设备调用前拒绝API UI。纯API脚本使用case.api，不借Web/桌面执行目标。
- Nexus新增API平台、application channel/base_url、owner-scoped节点选择及api:{node_id}独立资源，派单重核能力与渠道。API环境URL冻结，owner-local profile禁止越过该环境origin。Workbench新增API配置、渠道与节点展示，源码skills同步。
- 所有已完成HTTP方法均登记api.request业务动作；preparation inspect的GET不算写入动作。丢POST回执只发送一次并保留unknown/isolation。Nexus修复真实Scout摘要投影缺record_source导致完整证据被拒绝的问题，没有降低原文/执行合同/观察门禁。
- 缺陷创建许可表只存owner、destination哈希、失败指纹、node/job、真实issue及时间；不存draft/凭据/正文/附件。BEGIN IMMEDIATE永久唯一claim，断线或老化不自动转交，未知创建必须只读查回。生产ScriptRecords全部flush路径固定传入认证defect.coordinate，未拿ACK不创建。
- 发布兼容：先Nexus、后Scout，api是显式平台词表扩展；旧节点未公告合同不准入。旧Nexus未提供缺陷协调时outbox留本地pending，不能降级重复建单。未升级任何安装节点。

### 实际运行，不是线上验收

- Scout scripts/check_api_target.py：真实独立worker、固定Git提交、合成来源CLI子进程、HTTP/两矩阵实例断言、owner bearer profile脱敏、重复attempt不重发、丢写回执不重放、导入/UI/跨origin/错环境守门，返回0。
- Nexus tools/check_api_target.py：实际启动上述Scout子进程，API注册/ready/选择/冻结URL/独立资源、真实封存worker summary的register/receive/project、独立实例PASS与完整证据门禁、owner隔离，返回0。不是完整case_runner正式入口传输整链。
- Nexus tools/check_defect_coordination.py：八个独立进程竞争只发一个持久创建许可；真callback路径；两个Scout本地outbox经私有进程管道送入Nexus callback，真实loopback Jira HTTP搜索索引滞后只建一次、丢create ACK只读恢复，返回0。临时来源失败索引为合成fixture，不是实际Jira租户。
- Scout check_defect_coordination/writeback/pagination/testing_settings/execution_hardening/code_completion均实际返回0；后者曾抓到inspect GET计入写动作，修复后重跑全部通过。
- Nexus check_api_target/defect_coordination/agent_capabilities/execution_hardening/architecture实际返回0；Workbench最新verify/lint/build返回0，五条既有Hook warnings。

以上后续补齐取代前文“API独立平台和跨节点协调未实现”的历史状态。完整目标仍active；禁止把开发fixture结果改写为移动真机或真实缺陷平台业务验收。


## 当前源码交付状态（2026-11-29，以本节为准）

用户明确本机没有被测App源码，本次按“先把功能写完”交付；应用接入与移动真机验收不作为这次源码交付阻塞。不安装、不提交、不推送、不部署。

| 能力 | 已交付的执行路径 | 自动验证范围 |
| --- | --- | --- |
| Allure本地资产报告 | 封存记录→源ZIP→跨Scout分块→本地渲染/ZIP→Nexus有界索引→Workbench读取下载 | 真实Allure3.33.0、两个独立Scout进程、离线broken实例、重连补齐、旧源不可变、新源真实记录重建、错误回执/SHA拒绝、完整报告不降级、真实Allure iframe展示 |
| API测试 | 独立API executor/节点/渠道→workflow→正式任务→持久派单→submit/spawn/Git→真实HTTP→record.sync→矩阵实例证据 | Nexus check_api_dispatch实际跑完整正式入口；两输入实例PASS，原client_request_id不重复发送 |
| Jira/Meego自动回写 | 正式封存业务失败→本地outbox→Nexus唯一创建许可→外部issue/评论/证据→本地回执 | 本地真实HTTP两个provider、守护进程重启、分页/429、八进程仲裁、跨Scout未知创建只读恢复；不是真实租户 |
| 移动网络只读断言/失败证据 | 测试构建SDK→原生文件通道→冻结窗口/响应→绑定观察断言→失败artifact→Allure/缺陷ZIP | 真实OkHttp/JVM与URLSession/Swift/HTTP、丢控制ACK、SDK租约恢复、日志脱敏/完整性；非Android/iOS真机 |
| 数据矩阵 | 共同输入与行输入→独立unit/session/attempt→输入哈希/原文保持→独立投影 | 正式API两实例、服务端歧义拒绝、Workbench真实表单与刷新未知请求不重放 |
| Agent页面资产/数据准备 | 真实Scout结构→唯一选择器逐个回读→本地资产库→固定版本复用；prepare/resume/cleanup协议与技能闭环 | 真实Chromium结构、旧定位拒绝/重新采集/回滚；真实HTTP准备配方inspect/创建/未知回执只读恢复/原job保持/清理；不要求人工UI或造资产 |
| 弱网/离线/限速 | 同一应用原HTTP客户端/Chromium target→作用域控制→实测网络断言→finally恢复/租约到期恢复 | 真实上下行字节与时延、离线服务端零请求、恢复与worker丢失；范围为接入客户端/页面，不冒充全设备无线电 |

### 本轮补齐与真实发现

- check_api_dispatch从真实Nexus run_cases入口触发API准入、资源与workflow、持久派单，通过私有进程管道运行真正ScoutCore/ScriptRecords与独立worker；summary发送使用生产NodeTransport._sync_records，不替代成合成PASS。它实际抓到并修复workflow target_matrix遗漏api的问题。来源CSV快照和来源CLI为隔离合成fixture，HTTP和Git/worker实际运行。
- check_allure_multinode启动两个真实Scout进程，源含超过256KiB附件，实际经过原记录RPC、分块SHA与本地stage/render/read。新source_v2_只从原Scout记录重新封存，旧源/报告保留；原记录缺实例身份明确拒绝，不能猜矩阵行。封存完整性错误不吞成普通离线。
- Allure真实浏览器验收发现原独立sandbox阻断renderer的localStorage，且renderer默认外发统计。allure_library.v2在封存前移除统计脚本、注入只驻留该页面内存的Storage适配和内嵌/data/blob CSP；保持allow-scripts allow-downloads，不加allow-same-origin。适配后的HTML与ZIP才计算SHA，旧封存报告不修改。
- Workbench check-testing-ui在实际build产物中验证API/Jira配置、密码留空保留、不写浏览器持久化、API目标/共同输入/重复矩阵拒绝/实例数、请求ACK丢失后只保存引用、刷新不重发、真实Allure页面在独立iframe显示、SHA固定下载、损坏内容拒绝。新增配置表单可访问名称，避免Agent猜标签。
- 源码skills清除“禁止外部回写”和“跨节点仲裁未实现”的过时冲突；编辑中的Agent草稿仍不是外部建单证据，自动回写只由Scout对启用配置与正式封存失败处理。未更新安装版技能或AGENTS。

### 统一验证入口

`/Users/changpengcheng/code/mino/scripts/verify-testing-capabilities.py`串行执行全部30项检查，使用隔离数据库/配置与外部临时日志目录；同时核对四仓diff空白与两份协议实现/文档。报告、媒体、配置秘密不进Nexus或脚本仓。

最终最新源码统一验证于2026-11-29 18:37:46（Asia/Shanghai）完成，30项全部返回0，`ok=true`。结果：`/private/tmp/mino-seven-capabilities-delivery/verification.json`，逐项日志位于同目录。该轮包含真正的双Scout Allure汇聚、正式API派单整链、JVM/Swift网络SDK宿主验证，以及实际Workbench构建产物中真实Allure HTML的显示/下载/损坏拒绝。Workbench lint有5条既有Hook warnings、0 errors。

七项能力按本次源码交付范围完成；没有被测App源码，因此未做Android/iOS应用接入或真机验收，也未向真实Jira/Meego租户写入。临时依赖只用于验证，没有全局安装/升级、提交、推送或部署。报告与附件保存在Scout本地资产目录，不存Nexus或脚本仓；Nexus只保留有界索引/元数据。发布仍需按协议先Nexus、后Scout/Workbench/源码技能，不擅自修改并行功能的版本号。
