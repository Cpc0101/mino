## Objects and script structure

[中文参考](guide-objects-and-script-structure-zh.md). English is the maintained agent reference.

Device actions belong on app, not case:

```python
RUN_PURPOSE = "regression"
MODEL_POLICY = {"mode": "off"}
CASE_ACTIONS = {"S2": ["launch_app", "tap_element"]}
CASE_KNOWLEDGE = {}

def run(case):
    camera = case.init(case.config.camera)
    with case.nexus.prep("清理应用缓存", source_ref="P1"):
        camera.clear_cache()
    with case.nexus.do("启动应用并点击快拍按钮", source_ref="S2"):
        camera.launch()
        camera.tap("splash.quick_snap")
    with case.nexus.check("进入取景页面", source_ref="E1"):
        camera.version()
        camera.on_page("viewfinder")
        camera.expect_state("viewfinder.preview", "visible", True)
```

CASE_SOURCE must also be declared from the actual original case, not invented for this example. version reads installed/deployed actual build into tested_build; expected_build is verified before business writes when supported. Web needs configured real deployment identification, not a manually asserted version. Non-UI facts use nexus.observed(actual ActionResult,path=...) then nexus.fact(signal,expected). Stale/fabricated/missing values cannot pass; absent history cannot be manufactured or replaced by on_page.

- app = case.init(case.config.KEY), one per app.
- case.scout: wait(ms), otp(account), llm(prompt,text,schema).
- case.nexus: prep/do/check(title,source_ref,obligation for check only), assert_equal(signal,expected,message), observed(result,path), account(requirements,prefer), note, fail.
- case config/env/init/scout/nexus organize execution; data carries inputs/outputs. case.tap/launch do not exist. Follow runtime suggestions for invalid methods.

### One file owns one business case

Opening tests/requirement_id/case_id.py must reveal its source mapping/setup/actions/assertions/blocker without a centralized flow dispatcher. run(case) directly owns nexus prep/do/check, source_ref, business assert_equal/expectations and blockers. Normal cases directly contain all three scopes. Real unavailable prerequisites may use local prep/note/fail/ScriptAbort with concrete evidence; these are gap records, not complete artifacts.

No whole-case run_case/run_articulated_case/handler_table dispatch, case-ID branches, numbered shared handlers, central BLOCKED tables, generic placeholders, or prep-plus-dispatch wrappers. Shared helpers may perform explicit actions/observations/verification inside the current source scope, not own step reports/whole-case sequencing/business blockers or know the case ID.

Flows accept app/page/scout/plain values, not case; no nexus events/case-ID branches. app.expect_* within the case's check scope may register assertions or helpers may return observed data for local assertions. Agent chooses missing-data preparation/recovery policy. Scripts are pure calculations: no case/device/events/business assertions.

```python
with case.nexus.do("使用邮箱验证码登录", source_ref="S1"):
    login(app, case.scout)

with case.nexus.check("登录后进入个人主页", source_ref="E1"):
    app.on_page("个人主页")
    app.expect_state("个人主页.用户资料", "visible", True)
```

### Web resolutions

Only resolution/compatibility cases set case.init web_resolution; not a batch parameter. Default 1080P/1K = 1920×1080; 720P = 1280×720; 2K = 2560×1440; 3K/4K = 3840×2160.

```python
def run(case):
    page = case.init(case.config.hi3d_web, web_resolution="2K")
    page.launch()
```

One resolution per file, with real hierarchy/positions/wrapping/visibility assertions for that viewport. Do not switch resolutions within one case or blindly reuse normal functional cases for all viewports; maintain resolution-specific page mappings when necessary.
