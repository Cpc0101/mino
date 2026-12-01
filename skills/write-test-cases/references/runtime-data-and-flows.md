# Explicit inputs, runtime object binding, and business flows

[中文翻译](runtime-data-and-flows-zh.md). Agent alone chooses missing-data search/preparation/substitute/retry. Scripts execute explicit inputs, not get_or_create/automatic replenishment/account switching/error swallowing. Missing inputs return concrete gap/current observation; authorized preparation resumes with a new attempt.

Record data requirements/producers/consumers/object relations before authoring. nexus.account(data_need=...) records demand; labels rank, not block by default. MCP resource_account_data_list supplies leads; data_save stores observed/created stable data_id/object_ref/kind/app/few attributes, not full inventory proof.

Source-required generation is an explicit tested action; input-only models may be reused/prepared by agent decision. Preparation uses Scout/MCP without embedding autonomous policy. Never substitute manual model selection for failed automatic current-model propagation.

Flows accept app/scout/page/plain data and implement explicit actions/stages/deadline waits/object locators/verification. They may app.expect_* within current source scope or return data for the case's nexus.assert_equal; never accept whole case/create business steps/dispatch IDs/decide whole-case blockers.

Bind ordinary dict/dataclass/return values, preferring actual business ID then distinctive observed name/type/creation markers. Reobserve after redraw/page/app changes; carry object refs/cross-app actual mappings, not old nodes/coordinates/handles. Multiple matches do not default first. Actual phase checks use relevant page/component/object, not global Download text. Roles/attributes/native/OCR contracts come from actual app evidence, not universal button assumptions.

Each investigation fixes one uncertainty/deadline. No repeated account/full-case retries without new observations. Unknown writes reconcile original task/object before creating. Independent cases continue; separate analysis/implementation/preparation/formal status. Authoring failures are diagnostics, not formal pass/fail statistics.

## Public SDK observations and binding

Use public mino_scout.runtime.business_state, not private runtime. A bundled explicit generation template is available via importlib.resources.files("mino_scout.templates.script_repo.flows").joinpath("generation.py"); inspect/copy into flows and fill REAL controls/phase rules, without hidden replenishment/account switches. Agent investigation ledger is [Nexus workflow](../../mino/references/workflow-ledger.md), not local skill execution/progress databases.

app.observe(control,field=visible|enabled|checked|selected|focused|value|text|count) returns value/known/detail/observation_id. Exact presence uses text_present/text. Observation records facts, not business assertions. known=false/duplicate matches stays uncertain; formal checks use expect_*/nexus.assert_equal.

observe_phase requires all known matching signals; multiple/competing/insufficient stages remain conflict/unknown. wait_phase polls only reads and returns reached/reason/last observation/time; business_failed/timeout is not a source assertion by itself. Intermediate polls do not inflate auxiliary assertion counts.

Example rule structure, NOT actual app locators:

```python
from mino_scout.runtime.business_state import Phase, Signal, ObjectField, wait_phase, read_object, expect_object

def wait_generated_model(app, scout, model):
    phases = (
        Phase("generating", (Signal("generation.progress", "visible", True),)),
        Phase("ready", (
            Signal("generation.progress", "visible", False),
            Signal("generation.current_name", "text", model["name"]),
            Signal("generation.ready_marker", "visible", True),
            Signal("generation.purchase", "enabled", True),
        )),
        Phase("failed", (Signal("generation.error", "visible", True),)),
    )
    return wait_phase(app, scout, phases, target="ready", failures=("failed",),
                      values={"model": model}, timeout_ms=60000, stable_polls=2)

def read_generated_model(app, requested_name):
    return read_object(app, {"id": ObjectField("generation.current_id"),
                             "url": ObjectField("generation.current_url")},
                       values={"request": {"name": requested_name}})

def expect_preview_model(app, model):
    expect_object(app, {"id": model["id"], "url": model["url"]},
                  {"id": ObjectField("details.preview_id"), "url": ObjectField("details.preview_url")})
```

The case calls flow, asserts wait result, and verifies actual automatically propagated preview, not another same-name card. read_object missing/evidence remains visible; data.bind outputs do not prove PASS. Cross-app mappings are supplied/verified by the case, never guessed by flow.

inputs is a copy; data.get prefers this execution's outputs then inputs; require(name,description,kind,attributes) returns structured missing/aborts, never generates; bind stores serializable outputs up to 16KiB without secrets/handles/old nodes. account(data_need,data_requirements) records demand/ranks memory; explicit input account_id fixes identity under leases/environment constraints.

```python
with case.nexus.prep("读取商详预览所需模型", source_ref="P1"):
    model = case.data.require("model", description="商详预览需要已生成模型", kind="model")
    account = case.nexus.account(data_need="商详预览需要已生成模型")
```

An explicit preparation script may call generate_model(app,case.scout,requested_name) and bind model/account_id; the helper does not decide whether to create missing data or accept case.

YAML templates use CSS selector value '[data-model-id="{{model.id}}"]' or observed role/name/value '{{model.name}}'. app.bind("workshop.model",model=model) gives app-local temporary control key accepted by tap/expect_*. Values are safely escaped; each action/observation relocates; multiple candidates yield locator_ambiguous, no index/first fallback. Native uses supported actual text/ID.

Same page binds current name/ID; redraw rebinds against new structure; cross-page checks same ID/URL, not navigation only; cross-app transfers ordinary IDs/mappings, never A's control key into B. Ambiguous identifying features remain gaps.

## Isolated inputs and outputs

- Formal case_inputs explicitly supplies account_id/objects/parameters/resource refs by case/path. No shared /tmp params/environment residue/“latest output” input. Credentials still come from leased resources, not inputs.
- Debug uses only actual schema-supported input fields. If no structured input, nonsecret code literals are captured by code_hash and resources are immutable workspace files/hash. No invented debug inputs/case_inputs fields/mutable external shared files. Unfreezable necessary input is a reproducibility gap.
- script_path may refresh case.data; persistent code variables are not formal input inheritance. New session/run/attempt needs explicit input; verified preparation outputs transfer deliberately, not automatically merged.
- Generated files go to current output_dir. Formal attempts are isolated; debug fragments may share an attempt, so use actual request reference/explicit nonsecret parameter for unique subdirectory/name. No guessed case.request_id or overwriting repeated q_tag files.
- Output references include task/run/session/attempt/request/account/environment/input-source-output hashes/object ownership/artifacts. Large files stay in isolated output/read evidence interfaces; bind holds bounded data only. Existence/mtime is not sealed evidence/PASS.
- Account-memory/report exports are indexes. Cross-run reuse requires explicit object ref/ownership proof, not current shared files as old frozen inputs/results.
