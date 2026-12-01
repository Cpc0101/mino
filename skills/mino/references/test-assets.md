# Test assets and active preparation

[中文翻译](test-assets-zh.md).

## Resource gaps versus internal tool errors

Repair plugin/command/session/attempt/workflow/node/parameter positions using actual schema/bindings/mappings; internal defaults are not user targets. Ask only about multiple real matching targets or missing business facts; read/acknowledge existing answers. No current image/model/split output is a preparation gap, not automatically final blockage.

## Three distinct file locations

Nexus stores indexes/permissions/owning nodes/preparation state, not asset contents. Git excludes data files; Scout repository checks reject files larger than 500 KiB.

1. Generation task writes case.output_dir under ~/.mino/scout/accounts/<profile>/workspaces/execution/<task_id>/attempts/<attempt>/output. publish accepts files inside it, copies to local library, returns asset_id/version/role=generated. The generator continues using its output, not fetching the library copy back.
2. Later reuse obtains refs through resource_asset_list or prepare.reuse, not old-task output access/regeneration. Dispatch to source.node_id; another node returns asset_not_on_this_scout.
3. Formal case receives case_inputs refs; fetch checks ~/.mino/scout/assets/<account>/library/<sha256> and copies to this case's output_dir/.assets/<asset_id>/v<version>. Changes affect only that copy, not library/original output.

```python
generated = case.output_dir / "doll-150.3mf"
ref = case.assets.publish(
    generated, asset_id="doll-height-150mm", version=1,
    kind="doll", attributes={"height_mm": 150, "joint_mode": "A"},
    source={"generation_task_id": real_generation_id},
)
case.data.bind("doll_input", ref)
```

This is a generation fragment, not a complete business case; actions/assertions/source_ref remain in run. Attributes need actual observation/independent measurement, not fabrication. File assets are not account historical objects; account-memory records still verify environment/ownership/current state. Generated files are not automatically correctness baselines.

```python
ref = case.data.require("doll_input")
path = case.assets.fetch(ref["asset_id"], version=ref["version"])
```

For any matching material use assets.require(name,kind,attributes). Formal reruns inject fixed previous refs. Account/app-scoped pending registration survives workspace cleanup; assets.flush retries known old registrations in a new admitted task without regenerating. Refs contain no paths/transport URLs and are not report payloads.

## Preparation sequence

1. Extract source dependencies before running; merge shared demands by environment/kind/attributes.
2. resource_asset_list(state=ready), account-object memory, existing recipes/source/Scout facts establish applicability.
3. If absent, choose explicit recipe and resource_asset_prepare(task_id,demand={app_id,environment,kind,attributes},recipe_ref) within current owner/project.
4. Only claimed=true/action=prepare executes local debug/fixed case_run. Unknown generation checks original task, not timeout-driven new recipe/demand/task/spend.
5. wait preserves association/continues independent cases; reuse supplies fixed ref; inspect reads failed result and retries only known failure plus new retry_evidence. Owner-configured budget applies; zero is no automatic preparation authorization, not per-asset redundant consent or budget bypass.
6. Recipe verifies file/attributes/publishes/binds. Agent checks data_outputs and resource_asset_prepared(state=ready,asset_ref,evidence); real failure is failed.
7. Preparation is not business PASS. Resume same account/object/fixed asset version with formal Scout evidence.

Ask with provenance/attempts/affected IDs/independent progress only after search/exploration/authorized preparation cannot establish conditions, permissions/history are unavailable, or budget expires. Current algorithms cannot fabricate historical samples. No task recreation to bypass cost limits. Nexus neither chooses recipes nor generates data/next UI actions for the agent.
