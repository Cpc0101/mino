# Case-first execution and human information

Default new tasks use `execution_strategy=case_first`, `lookahead_cases=5`, `preparation_scope=current_case` and `blocked_policy=ask_and_continue_independent`. `startup_think` retains its separate local boolean meaning.

Lock the WHOLE original source/manifest first; do not deeply analyze every case or prepare every dataset before the first Scout action. Use the workflow's source order, attention window and work package. Focus on the first case even when difficult. Prepare only its required data/resources; debug and record evidence before expanding attention.

Read the task's frozen standards and applicable scoped history. Reuse verified navigation, locators, fixtures and cleanup methods only after checking current app/build/environment/role/data. Historical PASS is not reusable. Candidate exploration is not an approved business rule.

For missing business requirements, expectations, UI, resources, environment, configuration or data, post `agent_task_question` immediately. Include category, exact missing fact, checked evidence, affected_units and linked workflow_id, needed_answer and independent_actions. Set blocks_task=false when independent cases can proceed. The same gap/conditions must not be retried or asked under new IDs without new information.

Read `agent_task_inbox` at batch boundaries and inspect `answer_inbox` attached to MCP returns. Acknowledge answers, then `agent_task_verify_answer` with actual verification evidence. Acceptance releases only the corresponding business gap; it never supplies PASS, changes frozen expectations, clears unknown writes or cancels an original task. Rejected answers reopen the question with preserved history. External clients are not magically awakened by a saved answer.

Only affected cases wait. Strict-wait tasks preserve strict order. Blocked/deferred/skipped cases remain in the complete scope and do not increase verified coverage. Frozen multi-case formal plans still require their declared full-run closeout; early single-case debugging is preparation, not a substitute for formal coverage.

Report evidence-backed progress, not hidden reasoning or heartbeat. The board shows current case/action, implemented versus fully judged counts, blocked units, pending answers and last evidence advancement. User pause blocks subsequent Agent calls; it does not claim in-flight Scout cancellation.

After current-case authoring/debug/static checks, `agent_workflow_script_binding` binds its exact repository path and immutable commit with source identity, evidence and optimistic revision. It enables that case's formal admission without inventing full-suite script/data readiness. Later cases receive their own bindings. Existing frozen multi-case formal plans are not silently split or rewritten.
