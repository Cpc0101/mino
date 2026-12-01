中文翻译；[英文主版本](guide-objects-and-script-structure.md)。按需阅读，保留原文/UI/API 字面量。

## 1. 写法

设备动作不挂在 `case` 上。先把被测应用实例化，再通过实例操作：

```python
RUN_PURPOSE = "regression"
MODEL_POLICY = {"mode": "off"}
CASE_ACTIONS = {"S2": ["launch_app", "tap_element"]}
CASE_KNOWLEDGE = {}  # 无适用的已审核规则时为空

def run(case):
    camera = case.init(case.config.camera)         # 绑定 config.yaml 里的 camera
    with case.nexus.prep("清理应用缓存", source_ref="P1"):
        camera.clear_cache()
    with case.nexus.do("启动应用并点击快拍按钮", source_ref="S2"):
        camera.launch()
        camera.tap("splash.quick_snap")             # page_key.control_id，页面在 pages/camera/
    with case.nexus.check("进入取景页面", source_ref="E1"):
        camera.version()
        camera.on_page("viewfinder")
        camera.expect_state("viewfinder.preview", "visible", True)
```

`version()` 读取本机被测包并写入 `tested_build`；指定 `expected_build` 时运行时在业务写入前核验。Web 需要已配置的真实部署标识读取，不能手填版本。界面外事实先从本次真实返回的 ActionResult 用 `case.nexus.observed(result, path="...")` 提取信号，再 `case.nexus.fact(signal, expected)`；自造 actual、过期观察或未知字段不能判通过。拿不到历史事实不能现造，也不能用 `on_page` 代替。

三类对象：

| 对象 | 需要实例化 | 方法 |
|---|---|---|
| `app`（`case.init(...)` 的返回值） | 是，一个应用一个 | 见 §3 |
| `case.scout` | 否 | `wait(ms)`、`otp(account)`、`llm(prompt, text, schema)` |
| `case.nexus` | 否 | `prep/do/check(title, source_ref="", obligation="")`（obligation 仅 check）、`assert_equal(signal, expected, message="")`、`observed(result, path="value")`、`account(requirements=None, prefer=None)`、`note(text, **fields)`、`fail(message)` |

`case` 上通过 `config`、`env`、`init`、`scout`、`nexus` 组织执行，`data` 保存本次输入和对象输出。`case.tap(...)`、`case.launch()` 这类写法不存在。写错方法名，运行时会报出相近的名字和可用列表，按提示改。

### 单文件可审性（硬约束）

“一条用例一个文件”不是“一条用例一个 wrapper”。打开 `tests/<需求ID>/<case_id>.py`，必须能直接读完这条用例的原文映射、前置、操作、业务断言和阻塞原因，不能再去集中式 `flows/<name>.py` 才能知道实际测了什么。设计目标是原文条目与本脚本一一可核对，不是减少重复代码。

`run(case)` 是该用例唯一的业务入口：

- 所有 `case.nexus.prep/do/check`、`source_ref`、`case.nexus.assert_equal(...)`、业务预期和该类用例自己的阻塞判断都必须直接写在当前文件的 `run(case)` 中；正常用例至少直接包含 `prep`、`do`、`check` 各一处。
- 真前置无法建立时，可以在本文件直接写 `prep`、说明具体缺口的 `note`，并调用 `case.nexus.fail(...)` 或抛出 `ScriptAbort`。必须指出这条用例缺什么，不能生成“加载中”“待接入”之类空跑文件凑数量。
- 禁止把整个业务用例委托给共享函数，例如 `run_articulated_case(case, "UAT-001", prep)`、`run_case(case, case_id)`、`handler_table[case_id](case)`；也禁止 `if case_id == ...`、`match case_id`、`_actual(case_id)` 等按编号分派。
- 禁止在共享文件维护 `_case_001`、`_case_002` 一类 handler，或 `BLOCKED = {"UAT-001": ...}` 一类中央用例表。一个用例现在做不到，就在该用例文件里直接写真实阻塞原因，或直接向用户报告，不要制造 47 个通用占位 wrapper。
- `run(case)` 不能只是一个 `with prep` 加一次共享 dispatch。共享 helper 可以在当前 `with` 块内执行明确动作、观察状态和复用验证方法；断言继承当前原文作用域，不替用例创建步骤报告、编排整例或决定是否阻塞，也不能知道用例编号。

共享代码复用明确业务操作、状态观察、对象绑定及验证方法；整例业务编排留在用例文件：

- `flows/<name>.py` 封装明确业务操作、阶段观察、动态对象定位、等待和验证方法。函数接收 `app`、页面对象、`case.scout` 或普通值；不接收整个 `case`，不调用 `case.nexus.*`，不按 `case_id` 改变行为。可在用例 check 作用域内用 `app.expect_*` 注册断言，或返回实际数据供本文件断言。缺数据后的自动构造和恢复策略只由 Agent 决定。
- `scripts/<name>.py` 只做不碰设备的纯计算。它不接收 `case`，不发事件，不发业务断言。

允许的复用边界：

```python
with case.nexus.do("使用邮箱验证码登录", source_ref="S1"):
    login(app, case.scout)  # flow 执行明确操作，步骤与原文归属在用例中

with case.nexus.check("登录后进入个人主页", source_ref="E1"):
    app.on_page("个人主页")
    app.expect_state("个人主页.用户资料", "visible", True)
```

上面的业务步骤、预期归属和断言都在用例文件里；`login()` 只是操作机制。若共享 helper 需要 `case_id` 才知道做什么，它就属于错误的集中式业务实现。

### Web 分辨率属于具体用例

只有 Web 兼容性/分辨率用例才在 `case.init` 上指定 `web_resolution`；它是这个用例文件的执行配置，不是跑批参数。未指定时使用默认 `1080P`：

| 传入值 | 视口 |
|---|---|
| `720P` | 1280×720 |
| `1080P` / `1K` | 1920×1080（默认） |
| `2K` | 2560×1440 |
| `3K/4K` | 3840×2160 |

```python
def run(case):
    page = case.init(case.config.hi3d_web, web_resolution="2K")
    page.launch()
```

分辨率兼容性测试必须**一个分辨率一份用例文件**；该文件按对应视口下的真实 hierarchy、控件位置、换行和显隐状态编写定位与断言。不要在同一脚本里切换分辨率，也不要把一套普通功能用例强行复用到所有分辨率。必要时在 `pages/<APP_KEY>/` 下为该分辨率单独维护页面和控件映射。
