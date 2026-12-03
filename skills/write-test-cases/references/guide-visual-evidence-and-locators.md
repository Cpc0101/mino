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
- During authoring only, compare Scout-observed role/name, bounded regex and centralized aliases to establish one unique business component. Freeze a single verified selector in the delivered page control; formal execution must not iterate aliases/selectors, scan candidates, choose the first match or fall back to coordinates. Missing/ambiguous frozen controls block execution. Narrow duplicate text with actual IDs/containers.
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

## Exploration is not formal execution

Authoring may try evidence-grounded candidate components and provisional expectations to discover the correct path. Record candidate tag/role/name/class/bounds, current URL and Scout screenshot artifact; no candidate means no click. Only a runtime-confirmed debug/authoring lane grants exploration, never a script-declared purpose alone. Freeze the successful unique locator and source-linked expectation before formal admission.

With a Scout runtime exposing `case.authoring` and `nexus.inconclusive`, unresolved non-assertion authoring steps can record and continue independent probes. Never use that branch during formal execution or around business checks. Unknown writes, cancellation and budget boundaries always stop. If the deployed runtime lacks this API, preserve its concrete blocked receipt instead of emulating the gate. Any unresolved step prevents business PASS and path validation; debug completion proves observation only.

## Deep UI path verification

For nested/unknown-icon UI, record a ui_path with source_ref and ordered steps: screen, container, control, expected_transition, status (candidate/verified/unresolved). A verified step requires unique=true, observation_ref and transition_ref from Scout. Design nodes identify intent/parent/flow, not runtime selectors. Read only relevant pinned Figma subtrees and local renders; external edges are gaps, not missing functionality.

Before clicking, establish the current page/role/object and observed parent container. Combine native accessibility/DOM relationships with a Scout local screenshot/VLM only when needed. Probe one evidence-grounded candidate and verify its state transition in the same session. Unknown icon appearance is not failure if the unique observed control and transition identify its function. Two identical semantic observations mean stop that path, not search all controls again.

Assert the action's postcondition before the business expectation: input editor opened, requested value actually retained, target object correct. If duplicate input is reverted, record rejection before testing save on valid data. Missing UI distinguishes wrong page/role/fixture, insufficient observation, ambiguous locator, and observed product discrepancy. Never rewrite locked expectations to match actual UI. Validate candidate repairs locally before selective commit/push and formal execution.
