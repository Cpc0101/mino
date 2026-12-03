
## 来源与执行路径校准

[英文主版本](source-runtime-calibration.md)。按需阅读，保留原文/UI/API 字面量。

- 业务验收与操作映射分开：角色、权限、入口、文案、布局是否为验收项必须来自锁定原文。换入口只允许非验收路径，不能用管理员、API或其他对象替代原触发。
- 实际UI是运行事实，不是修改预期的授权；“找不到”必须区分负向预期成立、完整观察下的产品差异和观察不足。
- 新工作流调查时间默认 hard，只拒绝新 start；旧工作流保持 advisory。读原命令、等待、核对未知写与 finish 不能被调查预算拦截。
- 公共调查用 investigation_scope 固定 path_id、uncertainty、app_id/platform/environment/surface/build、role/tenant/locale、feature_flags_hash/inputs_hash。所有条件须有证据，未知不要填猜测值或通配符；条件不全使用独立调查。缺失条件不能靠换动作名、新请求或新用例重置预算。
- 同范围无新证据复用诊断；changed screenshot、时间/光标/动画和新请求ID不是业务进展。只传播依赖已确认且条件一致的诊断，不自动跳过关联用例，不改完整expected_units。
- agent_workflow_calibration 保存原工作流内CAS记录（calibration_id/request_id/expected_revision）。kind 区分 path_mapping、business_mismatch、source_conflict、environment、automation、approved_exception；expected 必须等于source_ref原文条款。candidate 不算路径验证或业务PASS。
- verified 必须绑定同目标/输入/脚本的正式Scout回执、触发控件与角色等条件的实际readback；constraints 明确原验收边界。映射冻结后失效用 invalidated，建立新候选和新脚本复跑，原报告不可改。
- approved_exception 保存批准reference和expires_at，只供新批准基线使用；不能修改当前锁定原文。环境、角色、租户、开关、输入、构建、流程或定位依赖变化必须重新核验。
- 编写非业务检查可返回 accepted 候选；所有assertion/report/counts仍为未核验，candidate_matches单独展示。正式执行保留唯一实测定位，不换相似控件/备用路线。
- Scout case.flow.progress(name, observation, max_no_progress=2) 仅编写阶段，消耗本次已注册的完整语义事实观察（page/role/controls/transition等），不能传截图字节/任意模型结论；相同事实连续无进展熔断。unknown-write优先，不能重复写或清隔离。部署未支持时报告能力缺口，不模拟API。
- PASS、路径完成率、完整判定率分别统计；试点同时比较重复探针、诊断耗时、误阻塞、漏报、产品差异被错误适配率。不得仅按“跑完率”验收。

## 已接入的闭环

- Scout `case.flow` 必须声明 investigation_progress / automatic_fragment_progress / calibration_context；旧节点未声明时报告能力缺口，不假设已升级。debug worker 已自动检测片段事实重复，显式 progress 只是提前熔断；正常有界轮询、正式断言FAIL和未知写仍保持原语义。
- 条件与业务值分离：`case.flow.calibration_context` 绑定同应用身份的原生 role/tenant/locale/feature_flags 观察，目标/实际构建/输入须匹配正式契约；随后仍用原 value 作原文断言，不改 expected。
- `agent_workflow_calibration_candidates` 查本人同项目历史映射，空页仍按 next_offset 继续；截断读来源分页。`agent_workflow_calibration_reuse` 只创建带 reuse_origin 的当前候选，不能继承原 PASS、receipt_id 或跳过用例；当前目标仍必须正式验证。
- dependencies 记录设计/产品/代码/定位的 reference 和实际 SHA256。已登记 document:<document_id> 新修订自动提示重验；workflow_script:<environment> 比较已声明封存commit（UTF-8 SHA256）；Scout dependency_hashes 比较本地脚本/定位文件。未重新读取的外部Figma/文档不声称已自动监听。其他变更用 agent_workflow_calibration_change 携实际读取证据登记；失效传播到本人同项目关联记录，回退不复活旧映射。
- Workbench 提供完整分页、历史候选复用、变更登记和审计评审。批准仅普通交互登录会话，Agent/MCP token不能自批准；外部批准引用不会变成内部批准。approve_exception仍只供新基线，不改变当前原文或PASS。
- 比较样本用稳定reference去重，误阻塞/漏报分别使用已评审阻塞/缺陷样本分母；无样本为null，不按候选/运行成功次数生成“质量改善率”。
