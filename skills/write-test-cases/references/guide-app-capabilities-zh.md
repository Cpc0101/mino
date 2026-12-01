中文翻译；[英文主版本](guide-app-capabilities.md)。按需阅读，保留原文/UI/API 字面量。

## 3. `app` 的方法与渠道支持

方法名在所有渠道相同，但**不是每个渠道都支持**。不支持的调用会失败并带 `reason_code=declined`，不要用别的写法绕：

| 方法 | android | ios | web | mac | win |
|---|---|---|---|---|---|
| `launch()` `close()` `kill()` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `tap(c)` `input(c, text)` `long_press(c)` `swipe(dir)` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `tap_xy(x, y)` `drag(x1,y1,x2,y2)` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `press(key)` `back()` | ✓ | 仅 home / volume_up / volume_down | ✓ | ✓ | ✓ |
| `set_clipboard(text)` | ✓（部分机型不支持） | ✓ | ✓ | ✓ | ✓ |
| `foreground()` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `exec(script, timeout_ms)` | 设备 shell | 本机命令 | 页面 JS | zsh | PowerShell |
| `install(path)` | ✓ | ✓ | – | ✓ | ✓ |
| `uninstall()` `version()` | ✓ | ✓ | – | – | – |
| `clear_cache()` | ✓ | declined | – | – | – |
| `read_data(key)` `set_ime(ime)` | ✓ | – | – | – | – |
| `hover(c, timeout_ms=5000)` | – | – | ✓ | – | – |
| `reload()` `open_tab(url)` `switch_tab(i)` `upload(path, c)` `wait_ready(ms, c)` | – | – | ✓ | – | – |
| `screenshot()` `sample(ms, interval)` `hierarchy()` `ocr(...)` `on_page(page)` `expect(page=, prompt=)` `expect_text/state/count/value(...)` `wait_for(...)` `vlm(...)` `vlm_frame(i, ...)` | ✓ | ✓ | ✓ | ✓ | ✓ |

`c` 表示控件，写 `page_key.control_id`。`tap` / `input` / `long_press` 可带 `index=`，取同一选择器命中的第几个（0 起，按屏幕顺序）。Web `hover` 只接受唯一目标，timeout_ms 为 1..60000 的整数；需要包含该方法的 Scout 版本，调用成功不证明悬浮后的业务状态。`index` 目前只有 Android 消费，其他渠道带它会直接 `declined`。所有方法返回 `ActionResult`（`ok`、`summary`、`status`、`data`），`vlm` 系列返回字符串。

### 普通用例默认零模型调用

新用例声明 `MODEL_POLICY={"mode":"off"}`；省略时运行时同样关闭模型。页面身份用 `on_page` 或 `expect(page=...)`，业务文字、状态、数量和值分别用 `expect_text` / `expect_state` / `expect_count` / `expect_value`。`wait_for` 有截止时间，只轮询观察，最后注册一次断言；不靠反复调用模型等待页面。

只有原文需要开放文本语义评价或复杂视觉语义，并且确定性方法不足时，才按 [断言、OCR 与模型例外](assertions-and-models-zh.md) 声明原文引用、用途、理由、次数和耗时预算。`expect(prompt=...)` 必须显式 `allow_model=True`；它仍可能调用 LLM/VLM，不能用于普通固定文案检查。VLM 找位置只允许在声明过的 authoring 探路中使用，交付定位优先真实节点，再用显式 OCR 文字/相对关系。

每次有效断言写预期、实际、原文与观察引用。`source_ref` 只是关联编号，不证明语义覆盖：原文 E1 含可见、首位、系列、无重复四个条件时，必须分别验证这四项；登录和到达页面放入前置或操作，不能占用 E1 代替业务验证。交付前逐项对照原文与实际执行的判定，缺失保持未核验。页面成立不能替代业务条件成立。观察截断、缺属性、OCR 置信度不足或多候选时保留未核验/阻塞；不得把未知改成通过。数据比较用 `case.nexus.assert_equal`，页面身份断言不证明账号、数据或业务操作成功。
