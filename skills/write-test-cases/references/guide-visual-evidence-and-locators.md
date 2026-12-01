## Visual evidence and locators

[中文参考](guide-visual-evidence-and-locators-zh.md). English is the maintained agent reference.

vlm(prompt) captures this app's current screen and returns description, not assertion. vlm(...,verdict="pass") aborts on failed judgment with vlm_failed. sample(duration_ms,interval_ms) collects frames; vlm_frame examines an indexed frame. Web screenshot defaults full_page=True; specify False for actual viewport needs. Full images/events stay on original Scout and are forwarded on demand, not long-term Nexus storage.

Coordinates are last-resort visual operations, not reusable selectors. Prefer pages controls; VLM neither returns nodes nor supplies locator_spec. Missing native text uses actual Scout ocr text/bounds/confidence to declare ocr_text with measured relative/region relationships; no script-installed OCR or saved absolute screenshot coordinates. Scout handles coordinate transforms.

Rules:

- case.init first argument is case.config.KEY, never literal package/URL; only resolution cases add web_resolution.
- Multiple apps use sequential separate instances/pages/screenshots; no concurrency.
- Controls are page.control. No observed locator evidence means keep id/label only and no corresponding tap/input.
- Use platform-supported observed resource_id/text/content_desc or Web role/attribute/container relationships. Source wording/Chinese button nickname/label is not a selector. OCR is explicit, not native-failure fallback.
- Require unique targets: prefer unique resource_id, then content_desc, then text; distinguish clickable button from same-text noninteractive title. Anchors must be observed on that screen.
- When source wording matches an observed node, use its actual text/description. Otherwise visual evidence narrows a region, then compare real nodes and verify in the next same-session fragment. Do not save visual bounds/coordinates as selectors.
- selector plus selectors may provide verified alternatives; current resolution order is resource_id → text → content_desc → contains → class. Narrow duplicate text with actual IDs/containers.
- Content controls use runtime object identity/container relationships, not the first card by default; index only when source requires position and channel supports it.

| Avoid | Use |
|---|---|
| time.sleep | scout.wait |
| imaplib/poplib OTP | scout.otp(account) |
| direct OpenAI/Anthropic SDK | scout.llm/app.vlm within declared policy |
| subprocess/os.system/exec/eval | app.exec |
| direct device libraries | app APIs |
| threading/multiprocessing/asyncio | sequential steps |
| platform branches | page locator_spec cells |

These constructs may not be universally intercepted at runtime, but bypass evidence/timeouts/cancellation; static check and repair are required.
