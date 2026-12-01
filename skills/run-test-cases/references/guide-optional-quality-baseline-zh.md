中文翻译；[英文主版本](guide-optional-quality-baseline.md)。按需阅读，保留原文/UI/API 字面量。

## 可选业务基线绑定

已发布业务基线时先 `quality_baseline_get`，分页核对 case revision、target 和 script_commit。`case_run` 额外传 quality_baseline_id，可传同一基线的 quality_context_id；它们不替代 workflow_id、原文全集锁定或真实断言。服务端核对应用/平台/环境/渠道、完整脚本 SHA 和当前用例内容；变更后须发布新基线，不能沿用旧 ID 伪造一致性。

build_verification=not_verified 表示被测构建只记录了预期值，尚未核验实际安装版本；基线哈希、文档完整和规则关联均不证明实际业务通过。旧项目不传这两个字段继续走现有执行路径。
