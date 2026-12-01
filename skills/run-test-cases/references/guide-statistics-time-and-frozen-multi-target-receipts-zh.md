中文翻译；[英文主版本](guide-statistics-time-and-frozen-multi-target-receipts.md)。按需阅读，保留原文/UI/API 字面量。

## 统计与报告一致性

`statistics.formal/authoring/preparation/unclassified` 分列，正式通过率只取 formal.pass_rate；无有效判定为 null，不写 0% 或 100%。拒绝、阻塞、跳过、取消、未核验分别列出；completed 是已结束，executed 才是有事实证明的脚本执行。execution_started=no 只说明未确认设备写动作，不能因此称整条脚本未执行。

用例执行次数、statistics.expectations 原文预期数、statistics.assertions 全部断言数、auxiliary_assertions 辅助断言数不能互相替换。检查 cases_reported/cases_missing，摘要不完整时说明缺失范围。申请范围 requested_total、已选执行 total 和原文用例总数单独表述。

每个结论绑定同一 task/session/attempt、revision、source_hash 和记录时间。准备与续跑分别列任务，不合并成原任务通过；历史局部预期单列 task/账号/版本，不能写进“本次已通过”。为过程描述明确指定任务，禁止把较早生成过程称作最新探针过程。

时间使用 statistics.timing 中的带时区记录，缺失写未提供。submitted_at 是提交时间，执行时间来自实际记录，状态同步时间不能当开始/结束。报告生成时间与执行时间分列；“最新”依据实际记录时间和任务身份，不从任务 ID、文件更新时间或当前 HEAD 推测。使用 result_status 判断正式结果，纯准备或探针 done 只表示该任务结束。

## 冻结回执与多目标核验

派单时冻结同一批完整 SHA，不逐例解析漂移分支。原文实际变动通过当前服务支持的 impact/修订代次登记并重新锁定，保留原 workflow 和历史；仅明确迁移新验收契约时另建工作流；输入/环境/目标变动需要新准入。首次派单可为整个全集确定默认目标；跨应用/多环境/多构建必须在初始化传完整 target_matrix。每例仅从同 owner/project/workflow/source_read/hash、登记 admission、目标、提交与输入的最新回执归约，不借历史其他任务的 PASS 补本次缺口。新准入立即重开旧通过；同例不同目标须全部有证据。

核对 `case_body_started`、`execution_evidence.admission`、原文 atom_counts、关键知识 required_refs/used_refs、contract_hash/source_text_hash 和实测构建。分别报告 implemented、executed、fully_judged、formal_verified；worker 启动、debug、准备、accepted 或截图出现都不证明正式用例已执行/通过。旧脚本报告缺新契约不升级为新门禁已验收。引用已使用的知识只证明结构化绑定，不证明自然语言语义已全部正确理解。
