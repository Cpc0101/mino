中文翻译；[英文主版本](guide-visual-evidence-and-locators.md)。按需阅读，保留原文/UI/API 字面量。

## 4. 视觉判定与坐标

- `app.vlm(prompt)` 重新采集**这个应用当前屏幕**，返回模型描述；描述本身不算断言；
- `app.vlm(prompt, verdict="pass")`：模型判定未通过会直接中止，`reason_code=vlm_failed`；
- `app.sample(duration_ms, interval_ms)` 连续截图，再用 `app.vlm_frame(i, prompt)` 看第 i 帧；
- Web 的 `app.screenshot()` 默认 `full_page=True`，截取完整文档；只有明确需要当前视口时才写 `full_page=False`；
- 原图与完整事件保存在 Scout。Workbench/Agent 按需通过 Nexus 转发读取，Nexus 不长期保存完整截图；
- `tap_xy` / `drag` 只在控件定位不了、必须依据视觉结果点位置时才用；能用 `pages` 控件就不要用坐标。`vlm` 不返回节点，也不能当成 `locator_spec`。
- 可见文字缺少原生节点时，用 Scout 的 `app.ocr()` 采集文字/边框/置信度，再将实测文字与相对关系声明成 `kind: ocr_text`。不在脚本内安装或自实现 OCR，不保存截图绝对坐标；各端的坐标转换由 Scout 负责。配置与限制见上述参考。

## 5. 规则

- `case.init(...)` 的第一个参数只能写 `case.config.<KEY>`，不写字面量包名 / 地址；Web 分辨率用例只额外写 `web_resolution="720P|1080P|2K|3K/4K"` 关键字；
- 多个应用就多个实例，各管各的页面和截图；同一用例里顺序执行，不并行；
- 控件写 `page_key.control_id`，页面里没有的控件不点；
- `locator_spec` 使用当前平台真实支持并由 Scout 观察到的属性；Android 可用 `resource_id`、`text`、`content_desc`，Web 可用实测角色、属性及容器关系等。对象数据使用本次变量，不将某平台的属性或 button 角色推广到全部应用。用例正文、按钮的中文说法、页面 `label` 都不是选择器。没有这份节点时，页面只留 `id` 和 `label`，不要写 `locator_spec`，也不要写对应的 `tap` / `input`；
  唯一补充是显式 OCR 定位：`ocr_text` 的文字必须来自本次 Scout OCR 结果，区域及相对目标经过该设备核验。OCR 是独立选择器，原生定位失败后不会自动切到它或 VLM。
- 同一屏上这个值出现多次就不能用。优先唯一的 `resource_id`，其次唯一的 `content_desc`，最后才是唯一的 `text`。不可点击的标题和可点击的按钮文案相同，只算可点击的那一个。页面锚点同样只取这一屏真实出现过的文字；
- 用例叫法能对上某个节点的 `text` 或 `content_desc`，定位就用这份文字。对不上时，用这一步截图判断目标在画面的哪一块，只在该区域的真实节点里比较 `locator_spec`。视觉给出的位置不写入 `pages`，也不写 `bounds` 或 `tap_xy`。哪一份定位匹配度最高，用同一调试会话的下一片段点一下再读界面来定，不能把视觉结果原样落成选择器；
- 一格 `selector` 之外还能加 `selectors` 列表，写多把备选（`resource_id` / `text` / `content_desc` / `class` 混着写）。解析按 `resource_id` → `text` → `content_desc` → 包含匹配 → `class` 逐级试，谁先命中用谁。同名节点多时，先用 `resource_id` 收窄，再退回文字；
- 内容型控件用实际容器、组件关系和对象特征收窄；原文指定对象时按运行时引用定位，不默认选首个卡片。只有原文需要某一位置且当前渠道支持 index 时才按序号操作；
- **不要自己再造 Scout 已有的能力**：

| 不要写 | 改用 |
|---|---|
| `time.sleep(...)` | `case.scout.wait(ms)` |
| `imaplib` / `poplib` 取验证码 | `case.scout.otp(account)`（账号自带码 / Nexus 登录策略 / 否则问人） |
| `openai` / `anthropic` 调模型 | `case.scout.llm()` / `app.vlm()` |
| `subprocess`、`os.system`、`exec`、`eval` | `app.exec()` |
| `adbutils`、`playwright`、`appium` 等设备库 | `app.*` |
| `threading`、`multiprocessing`、`asyncio` | 顺序写，不并发（线程挂住会拖垮整个节点） |
| `if platform == ...` | 差异放进 `pages` 的 `locator_spec` |

执行时**不会**拦截这些写法，但它们会让脚本绕开取证、超时和取消，所以写完一定用 `check-test-cases` 自检并按提示改掉。

## 深层 UI 路径验证

深层页面/陌生图标建立 ui_path：source_ref 和有序 steps，每步含 screen、container、control、expected_transition、status（candidate/verified/unresolved）。verified 必须有 unique=true、来自 Scout 的 observation_ref 和 transition_ref。设计节点表示意图/父级/流程，不是运行定位。仅取相关锁定 Figma 子树与局部渲染，跨子树边是缺口而非产品入口缺失。

点击前先证实当前页面/角色/对象和父容器。组合原生可访问属性/DOM 关系与必要的 Scout 局部截图/VLM；一次探一个有证据的候选，同会话核验状态转移。模型不认识图标不代表组件不存在；唯一控件和实际转移可确认功能。相同语义事实重复两次就停止该路径，不继续全屏找。

先验证动作后置条件，再做业务断言：编辑器打开、输入值实际保留、对象正确。重复值被回退时先记录拒绝，不把之后保存合法数据当作重名保存失败。找不到区分页面/角色/夹具错误、观察不足、定位歧义和有证据的产品差异。锁定预期不能随 UI 改写。候选修复先本地验证，再选择性 commit/push 和正式执行。
