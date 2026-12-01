## App capabilities

[中文参考](guide-app-capabilities-zh.md). English is the maintained agent reference.

Use actual installed capabilities; unsupported calls return declined, not authorization to bypass.

| Methods | Android | iOS | Web | mac | win |
|---|---|---|---|---|---|
| launch/close/kill; tap/input/long_press/swipe; tap_xy/drag | yes | yes | yes | yes | yes |
| press/back | yes | only supported home/volume keys | yes | yes | yes |
| set_clipboard; foreground | device-dependent clipboard | yes | yes | yes | yes |
| exec | device shell | host command | page JS | zsh | PowerShell |
| install | yes | yes | no | yes | yes |
| uninstall/version | yes | yes | deployment-reader dependent | runtime-dependent | runtime-dependent |
| clear_cache | yes | declined | no | no | no |
| read_data/set_ime | yes | no | no | no | no |
| hover | no | no | yes | no | no |
| reload/open_tab/switch_tab/upload/wait_ready | no | no | yes | no | no |
| screenshot/sample/hierarchy/ocr/on_page/expect/expect_text-state-count-value/wait_for/vlm/vlm_frame | yes | yes | yes | yes | yes |

c means page_key.control_id. tap/input/long_press index is zero-based screen order and currently consumed only on Android; other channels decline it. Web hover requires one unique target, integer timeout_ms 1..60000 and deployed support; successful hover is not the resulting-state assertion. Methods return ActionResult(ok,summary,status,data), except vlm string results.

### Deterministic by default

New cases use MODEL_POLICY={mode:off}; omission is also off. Page identity uses on_page/expect(page); business checks use expect_text/state/count/value. wait_for observes to deadline then registers one assertion; no repeated model polling.

Only source-required open-text/complex visual semantics beyond deterministic methods justify [model exceptions](../references/assertions-and-models.md) with source/purpose/reason/count/time budgets. expect(prompt) needs allow_model=True and is not for fixed text. VLM positioning is declared authoring exploration only; deliver locators from real nodes or explicit OCR relationships.

Each assertion records expected/actual/source/observation. A source_ref is association, not semantic proof; visible/first/series/no-duplicates require four checks. Login/page arrival belongs in setup/action. Truncated/missing attributes/low-confidence OCR/multiple targets remain unverified/blocked, not PASS. nexus.assert_equal compares evidence-backed data; identity alone proves neither account/data nor business action.
