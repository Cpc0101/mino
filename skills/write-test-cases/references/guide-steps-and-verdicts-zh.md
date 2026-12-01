中文翻译；[英文主版本](guide-steps-and-verdicts.md)。按需阅读，保留原文/UI/API 字面量。

## 2. 业务步骤与测试结论

`case.nexus` 是保留的脚本 API 名。`prep/do/check/note` 写入 Scout 本地记录；账号租用仍请求 Nexus。Workbench 根据记录展示原文、步骤和证据：

- `prep/do/check` 只描述原文对应的业务行为；定位比较、截图采集、模型调用、等待和调试说明属于执行诊断。`note` 补事实，不计作问题或有效断言。
- 编写探路进入 `debug_case`，片段不要求原文覆盖和业务断言，结果只作调试记录。正式 `case_run` 使用 `verification` / `regression`，完整性门禁保持有效；只改 `RUN_PURPOSE` 不会把正式任务变成调试会话。修复后的正式 attempt 独立保留，不能覆盖先前失败。
- 报告先给本次范围、预期通过/未通过/未核验/未执行及具体差异，再给证据。`fail` 不是产品缺陷；定位、脚本、OCR、模型策略问题归自动化，资源不足归阻塞，业务差异有证据后仍需说明归因依据。报告消费结构化 `test_report` 与 `assertion/result`，不把日志中的“失败/重试”字样当成问题数。

- `title` 写**这一步具体做什么 / 验证什么**的一句话，取用例原文的意思，例如 `do("输入手机号并点击获取验证码")`、`check("提示验证码已发送")`；
- 不要写 `do("步骤1")`、`do("操作")`，报告里会看不出哪一步坏了；
- 前置、操作、预期都要落进脚本，并且**至少**覆盖原文的每一条：每条前置至少一个 `prep`，每条操作至少一个 `do`，每条预期至少一个 `check`。一条原文可以拆成相邻的几步，标题用原文序号加子号，例如第 2 条操作写成 `do("2-1 打开登录页")`、`do("2-2 输入手机号")`，预期和前置同样用 `1-1`、`2-1`。顺序跟原文一致，先写完前置再写操作；
- 拆步是把一条原文分成几次动作，不是另编原文里没有的步骤。原文缺步骤、对不上或不可判定就停下，并写下差异，不猜；
- 前置写在同文件的 `run`（或同文件的 `pretest`）里，放在所有 `do` 之前。`precondition` 为空、并且确实不用清缓存、登录、安装或授权时，仍然写一条 `prep`，块里可以没有动作，标题写清为什么不做，例如 `prep("不依赖缓存或登录态，安装后直接开始")`。这条标题会写入 Nexus。不要写 `prep("无")`；
- 前置里的「清理缓存 / 清除缓存 / 清除应用数据」，Android 用 `app.clear_cache()`。iOS 上这个方法会 `declined`，不要换别的命令绕过去，做不到就停下问；
- 一个 `with` 块里只放这一步的动作；失败时 Workbench 定位到这个 title；
- 新转换用例的每个原文条目用 `source_ref` 关联执行前从 `CASE_SOURCE` 读取的原文快照，helper 内动作继承当前作用域的 source_ref。静态映射不证明运行覆盖，运行覆盖也不等于业务断言通过；
- 设备动作失败默认中止，保留实际 status/reason_code，不捕获失败后继续冒充成功。`check` 中必须执行 `expect_text/state/count/value`、业务 `expect(prompt=...)`、`vlm(verdict="pass")` 或 `case.nexus.assert_equal(...)` 等真实业务断言；单独 `on_page` / `expect(page=...)` 只证明页面身份，不能覆盖原文业务预期。空 check、仅 screenshot/note 或成功的原生 Python `assert` 都不构成有效断言证据；
- 补充证据用 `case.nexus.note("文字", 键=值)`，不要 `print`；
- 账号用 `case.nexus.account()` 租用，默认使用服务端项目账号约束（旧 YAML 的 `account_requirements` 保留兼容）；需要时显式传 `requirements={"all": [...], "prefer": [...]}` 或 `prefer=[...]`。业务标签辅助排序，缺省或未命中不阻塞选号；实际使用数据时验证原文业务条件，不做全量库存确认。数据需求用 data_need 字符串留存。仓库不写账号密码、登录方式或验证码策略。

- **禁止硬编码账号字面量**：脚本任何位置都不要写邮箱、手机号、`password=` 之类的凭据字面量，也不要为了让流程跑通临时拼一个“测试账号”再当真实账号用。Nexus 静态检查和 Scout 运行时会以 `hardcoded_account_literal` / `hardcoded_account` 拦截，debug 也一样。确有必须固定的公开演示标识时，只能在那一行写 `# account-literal-ok: 原因`，并在代码评审里说明；不要把它扩展到账号/邮箱/密码。
- **新老数据分开建脚本结论**：新账号 0→1 用例只证明注册后从零到目标状态的变化，起始业务数据按注册生命周期确认；老账号历史验证必须在同一 `account_id` 和既有对象上比较变更前基线，不能拿刚造的数据冒充历史。缺历史样本时按执行纪律求助，不重置老账号来规避。验证码沿单一发码边界取码（见 [会话、认证与验证码闭环](session-authentication-zh.md)），基础入口为 `case.scout.otp(account)`：账号自带码 → Nexus 项目环境配置的 fixed/Gmail/hitl 策略 → 旧仓库兼容码 → 否则 `otp_requires_human`，不猜码。号池为空或没有匹配账号时，仅项目已配置 login.mode=auto 才自动补号。
