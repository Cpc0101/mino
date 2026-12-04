---
name: quality-standards
description: Apply the user's versioned case/defect field, quality and lifecycle profiles during explicitly requested QA asset creation or changes. Do not rewrite locked execute-only originals.
---

# Versioned user standards

Read `quality_standard_list` once for the current project/user. Presets are tailored references, not standards-conformance certification. The user can copy/edit fields, enums, quality checks, canonical mappings and lifecycle rules through Workbench or `quality_standard_save`. Changes produce a new revision; select an exact revision with `quality_standard_select`.

- New workflows freeze both profiles through `agent_workflow_init.standards`. Use the returned frozen rules, not a later default. Existing execute-only work keeps original source/expectations/profile.
- Before generating a case or defect, use its required fields, instructions and mapping. Ask for missing business facts immediately through `agent_task_question`, scoped to affected units. Do not invent environment, test data, expected behavior or actual observations.
- Validate with `quality_standard_validate`. Structural success does not establish correct business rules or execution PASS.
- Cases use `quality_case_save`; updates need the original timestamp and reason. `quality_case_lifecycle` archives/restores without deleting scripts/history. Source-bound originals remain read-only.
- Defects use `quality_defect_save`; preserve evidence, original source and actual results. Update/archive/restore/close/reopen obey the frozen operation rules and optimistic revision. Closure requires the profile's evidence. Read `quality_defect_history` after conflicts, never overwrite an unseen revision.
- External defect submission is separate: use the native provider skill and submit its original write/readback through `source_write_receipt`. An internal draft or saved receipt is not external submission or a Scout verdict.

Personal defaults may apply across projects; project-specific user defaults override them. Explicit task selection wins and is frozen. Historical artifacts do not change when a default is edited.
