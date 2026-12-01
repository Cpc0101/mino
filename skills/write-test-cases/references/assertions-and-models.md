# Deterministic assertions, OCR, and model exceptions

[中文翻译](assertions-and-models-zh.md). Verify actual deployed public Scout APIs. Normal cases use RUN_PURPOSE=regression and MODEL_POLICY={mode:off}; authoring and verification remain separate, not coverage/assertion exemptions.

## Deterministic checks

```python
with case.nexus.check("显示保存成功提示", source_ref="E1"):
    app.expect_text("保存成功", timeout_ms=5000)
with case.nexus.check("提交按钮可用", source_ref="E2"):
    app.expect_state("edit.submit", "enabled", True)
with case.nexus.check("列表包含三条记录", source_ref="E3"):
    app.expect_count("list.item", 3)
with case.nexus.check("输入内容已显示", source_ref="E4"):
    app.expect_value("edit.name", "Alice")
```

expect_text(text,control="",present=True,timeout_ms=0,ocr=False,region=None) compares exact text, not substring/semantic rewriting. expect_state supports visible/enabled/checked/selected/focused; unavailable state cannot be guessed from words. expect_count requires complete structure; truncated trees prove neither total nor absence. expect_value reads public values, never secret readback.

wait_for(control="",text="",state="",expected=True,timeout_ms=5000,ocr=False,region=None) polls read-only and registers one assertion on success/deadline. Model judgment cannot override explicit failure; registered failure stops further writes.

## OCR and relative locators

OCR runs on Scout host: macOS Vision needs Swift, initial compile cost/cache; other hosts use Tesseract/local language packs. Target platform differs from host engine. Missing engine/language is blocked, not model fallback.

```python
app.ocr(region=[0.0, 0.0, 1.0, 0.5])
app.expect_text("保存成功", ocr=True, region=[0.0, 0.0, 1.0, 0.5])
```

Use the actual platform cell (uiautomator/xcuitest/playwright/ax/uia):

```yaml
locator_spec:
  playwright:
    selector:
      kind: ocr_text
      value: 账户名称
      confidence: 0.8
      region: [0, 0, 1, 0.5]
      relative:
        text: 编辑
        relation: right
        max_distance: 0.3
        alignment: 0.08
```

Without relative, target OCR text itself. Relative text must be observed; relation left/right/above/below, normalized screen distances/alignment. Duplicate anchors/multiple candidates/low confidence/changed frame blocks. OCR cannot guess textless icons; use native nodes when possible. Web is current viewport, iOS WDA point conversion, desktop bound screenshot coordinates; Scout handles transforms, not platform branches.

## Explicit model exception

```python
RUN_PURPOSE = "regression"
MODEL_POLICY = {
    "mode": "allow",
    "max_calls": 1,
    "timeout_ms": 15000,
    "total_timeout_ms": 15000,
    "allow": [{
        "kind": "vlm", "source_ref": "E1", "purpose": "visual_assertion",
        "reason": "原文要求验证三维预览内容，当前界面没有可直接核验的状态或基准图",
        "max_calls": 1,
    }],
}
```

After actual app initialization/source setup/actions in this file, E1 may call app.vlm with verdict="pass" for the declared original visual requirement. This declaration is not a complete case by itself.

kind=llm uses text_assertion; vlm uses visual_assertion. Description-only vlm is exploration, allowed only in declared authoring scope. Policy matches current prep/do/check source_ref. Failed calls count; all helpers/hooks share the case budget. expect(prompt,allow_model=True) may use LLM then VLM, requiring both policies and total budget.

Ordinary text/position/state/count/waiting does not justify models. Missing evidence/overbudget/unavailable service is blocked, never generated PASS. Model logs contain request kind/purpose/time/returned tokens; absent usage stays unreported.

Legacy migration preserves identity expect(page), replaces fixed-text prompts with expect_text and state/count/value APIs, adding explicit semantic policy only when necessary. Zero-model migration must not delete business assertions into page-only checks.
