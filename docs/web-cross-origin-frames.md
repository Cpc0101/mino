# 跨源 iframe 支持

2026-11-30。本文件记录 Scout 侧对跨源 iframe 的通用能力：观察、定位、点击、输入与等待。
脚本仓只调用这里列出的 API，平台不针对某个项目写特殊分支。

## 为什么要做

跨源 iframe 是普通 UI 组件（支付服务商地址表单、嵌入的第三方登录、地图、风控挑战页等）。
子 frame 与父页面不同源时，父页面不能读 `contentDocument`，旧逻辑因此拿不到子 frame 里的控件：

- 观察只返回父页面节点，子 frame 里的输入框、按钮不可见；
- 想按坐标硬点又没有任何可回读证据，只能反复重试，直到单条用例耗尽墙钟预算。

持续重试是「跑两小时没有结果」的来源之一。这里的原则是：能观察就观察，按真实节点操作，
拿不到就明确 `blocked`，不进入无限重试。

## hierarchy() 现在返回什么

`app.hierarchy()` 在 Web 渠道会把每个跨源子 frame 的 DOM 直接在这个子 frame 里采集
（Playwright `frame.evaluate`），不依赖 `contentDocument`。采集结果合并进同一份节点表：

| 字段 | 含义 |
|---|---|
| `frame_path` | 从主文档到该节点的 iframe 选择器链，`" > "` 连接 |
| `frame_selectors` | 同一链的数组形式，可直接回传给 `frame=` |
| `frame_url` | 该子 frame 的 URL |
| `cross_origin` | 该节点来自跨源子 frame 时为 `true` |
| `node_ref` | 本次快照内的元素引用，配合 `snapshot_id` 使用 |
| `snapshot_id` | 本次观察的快照标识；过期快照的 `node_ref` 会被拒绝 |

坐标（`bounds` / `center`）已平移到主文档内容区：在子 frame 采集得到的坐标加上 iframe 元素
在主文档的布局盒偏移（含 `clientLeft` / `clientTop`），换算成整页可点击坐标。

`hierarchy()` 返回的 `observation` 里补充：

- `cross_origin_frames`：成功采集的跨源子 frame 数量；
- `cross_origin_frames_hidden`：存在但当前没有布局盒的 iframe（`display:none`、尚未挂载完成），只计数，不算失败；
- `cross_origin_frame_errors`：真正的采集失败（frame 已 detached、算不出唯一选择器、`evaluate` 抛错）的 URL 列表；
- `missing`：仅当有 `cross_origin_frame_errors` 时才出现 `"cross_origin_frame"`；
- `truncated`：节点总量超过预算（主文档 + 子 frame 合计 480 个节点）时为 `true`。

隐藏 iframe 与失败 iframe 分开计数，是为了避免「页面上有隐藏的第三方 iframe」把整次观察判成缺证据，
同时让真正的采集失败仍然显式暴露。

## 三种调用方式

### 1. 先观察，再操作节点（推荐）

```python
tree = app.hierarchy()
pay_button = next(n for n in tree.data["nodes"]
                  if n.get("text") == "Pay" and n.get("cross_origin"))
app.tap_node(pay_button)

address = next(n for n in tree.data["nodes"]
               if n.get("frame_url", "").startswith("https://js.stripe.com"))
app.fill_node(address, "1 Market St", press_enter=True)
```

`tap_node` / `fill_node` 会带 `node_ref` + `snapshot_id` 和该节点的 `frame_selectors`，
先在这一帧里做可见/可用预检，再做真实点击或写入。`<select>` 自动走 `select_option`。
元素已脱离或被重新渲染时返回 `stale_node_ref` 的 `blocked`，调用方重新 `hierarchy()` 再取节点，
不会无限重试。

### 2. 把 iframe 当作用域

```python
frame = app.frame(["iframe[id='payment-iframe']"])
frame.fill("Address", "1 Market St")     # aria-label / placeholder / label 任一命中
frame.tap_text("Pay")
frame.wait("#receipt", timeout_ms=30000)
rows = frame.hierarchy().data["nodes"]
print(frame.text("#total"))
```

`app.frame(selectors)` 返回 `_FrameScope`，方法有 `tap(css)`、`input(css, text)`、
`fill(label, text)`、`tap_text(label)`、`wait(css)`、`hierarchy()`、`text(css)`。
选择器只在目标 frame 的文档里解析。多级 iframe 传选择器数组，按从外到内排列。

### 3. 在既有动作上传 frame 参数

```python
app.tap("Pay", frame=["iframe#checkout"])
app.input("Card number", "4242 4242 4242 4242", frame=["iframe#checkout"])
app.hierarchy(frame=["iframe#checkout"])
```

`app.tap` / `app.input` / `app.hierarchy` 都接受 `frame=`（字符串或数组）。
`tap` / `input` 同时支持 `index=` 与 `frame=` 组合；`index=` 仍是 Android/桌面语义，
Web 上不推荐。

## 选择器链如何生成

`frame_selector(frame)` 为每个子 frame 生成父文档里的唯一选择器：

1. 依次尝试 `iframe[id="..."]`、`iframe[name="..."]`、`iframe[title="..."]`、`iframe[src="..."]`，
   取第一个在父文档里命中数量为 1 的；
2. 都不唯一时退回 `iframe >> nth=N`（该 iframe 在父文档所有 `iframe,frame` 中的序号）。

`frame_selectors_of(frame)` 从主 frame 逐级向上拼成完整链并缓存；`resolve_frame(page, chain)`
按链在 `page.frames` 里找回 Playwright Frame。三者供观察标注、`node_ref` 解析和 `frame=` 参数共用。

## 边界

- 仅 Web。其他平台传 `frame=` 会以 `web_capability_platform_invalid` 立即 `blocked`，不会静默忽略。
- 嵌套 iframe 逐级支持；Shadow DOM 仍需 `shadow_host_css`，与 frame 链可叠加。
- iframe 内部可正常点击/输入/等待，但真实验证码或银行 3DS 挑战页若跳转到顶层页面或要求真人，
  仍按业务前置处理（测试环境支付模式、人工介入），不属于 frame 兼容范围。
- 预置账号地址只是可选降级：当业务确实无法在 iframe 内完成输入时，由人工在测试环境预置地址，
  这并不替代本能力，主路径仍是观察 + 节点操作。
- 观察节点 480 个是主文档与所有子 frame 的合计预算；大页面靠 `frame=` 缩小作用域再观察。

## 验证

Scout `tests/test_web_frame_scope.py`：选择器链归一、多级 `frame_locator`、坐标偏移、
隐藏/detached iframe 计数、`node_ref` 取回与 stale 拒绝、frame 缺失报错。本地运行：

```text
cd MinoScout && PYTHONPATH=. python3 tests/test_web_frame_scope.py
```

Nexus `tests/test_web_locator_frame.py` 覆盖 frame 链在 hit / 节点归一化中的保留与丢弃规则。
这是单元级验证，不等于某个支付服务商在真实环境端到端已通过；真实 iframe 行为仍需在目标环境执行确认。
