中文翻译；[英文主版本](delivery-and-git.md) 是 Agent 默认入口。用户回复使用用户语言，原文/UI/标识/API 字面量保留。

# 交付和脚本发布闭环

## 当前动作不是最终结果

压缩、续接或本地长操作后，先回读原 `agent_task_get`、workflow coverage 和关联任务。复用原 task/workflow/workspace；探针路径必须在调试会话绑定的实际工作区内。不要从聊天 cwd、另一个同名仓、当前 HEAD 或文件数量推测执行版本。

- commentary 写已核实动作和当前阻塞；超过约 60 秒持续执行时按真实字段输出心跳。
- 没有新证据，不重复读取全量源码/全量事件；按游标、小范围读必要内容。相同脚本准入错误先修脚本，不新建 session 或换 request 重跑。
- 上下文压缩不是结束任务的理由。仍能推进就继续；确实需要结束本轮时，先保存并回读 `agent_workflow_report(final=false)`，然后交付真实阶段结果。不能用“我会先检查…然后验证…”作为 final。
- 必须明确：本次范围与环境；实际完成事项；逐条已验证/未验证 ID；最后 task/session/request 与阻塞原因；报告 ID/链接；提交和远端核验。正式执行 0 条就写“正式验证 0/N，尚无业务结论”。
- 调试会话存活、当前命令执行、片段终态、正式断言、资源释放是五个不同事实。ready 且 active_command=null 不是一直 RUNNING；最近命令 blocked/failed 要按 request_id 输出，不归为产品缺陷。会话未关闭仍占资源，不自动取消、释放或重放未知写。
- 工具返回、报告保存或本地日志不是可见回执。将结果真正发到当前对话，再记录发送声明。服务端门禁不能阻止客户端自己用未来计划结束聊天；不要声称已安装最终回复拦截器。

## 每批编辑后提交并推送

这不是可选的收尾建议。每批 pages/flows/tests/config 编辑结束，必须检查、选择性提交、推送、读取远端完整 SHA；修复一条后也是一个批次。不能等到数十个文件积压或全部测试结束才发布。

1. 编辑前保存实际仓库绝对路径、分支、HEAD、origin 和已存在 dirty/staged 清单。只发布本次拥有的改动；同文件已有他人修改时先分离，不能用全仓 `git add .` 或覆盖来省事。
2. 清点本批新增依赖，保留完整源码。凭据、运行截图、原始网络载荷与一次性探针放仓外取证目录；可复用素材需核对来源及内容。不要删用户已有产物。
3. 在该仓运行 `mino-scout check --require-cases .`；静态失败不进入正式执行。检查通过仍不等于业务通过。
4. 逐文件审阅 diff，生成仓库相对路径 JSON 清单，使用安装技能中的 `scripts/publish_repo.py`。它在仓外构造 HEAD 加本批文件的候选树做静态检查（不受其他 dirty 文件影响），拒绝已有暂存、HEAD 漂移、非法路径、明显密钥字面量、检查失败和选择文件在检查期间改变；提交后核对文件哈希与提交范围，非 force push 后以 `ls-remote` 核验远端 SHA。`static_ready` 仅说明本批静态准入，`formal_ready` 始终为 false，正式业务结论仍从 Scout 回执取得。
5. 推送失败仍保留本地 commit，输出“已提交、未发布”及 SHA/原因；只读核对远端后重试推送，不重建执行、不报告已同步。工具回执的 `published=true` 才证明远端核验成功。
6. 只在 config apps 真正改动且 push 成功后用 MCP `repo_apps_sync` 同步相同 SHA，再回读；正式 `case_run` 固定这个完整 SHA。

```bash
python3 "<installed-mino>/scripts/publish_repo.py" \
  --repo "<actual-script-workspace>" \
  --paths-json "<outside-repo>/reviewed-paths.json" \
  --expected-head "<full-pre-edit-HEAD>" \
  --message "fix: repair observed case assertions" \
  --receipt "<outside-repo>/publish-receipt.json"
```

这是 Agent 必须主动调用的发布工具，不是自动 Git hook；不会接管其他客户端的编辑。敏感扫描只拦常见模式，不代替人工审阅。

## 积压恢复，不冒充可执行版本

用户明确要求保全历史积压时，可在 `codex/recovery-*` 独立分支上使用 `--recovery-reason`。即使静态失败也允许安全恢复源码到远端，提交标题固定 `WIP recovery (NOT VERIFIED)`，回执 `formal_ready=false`。报告必须保留真实检查错误数量与未测范围；不得使用该恢复发布作为正式执行准入。其他 dirty/staged 默认保留，临时产物先仓外备份并核对 hash 后再移出。不得为清洁工作区静默丢弃或修改历史证据。

## 交付检查表

结束当前轮之前核对：

- [ ] 原 task/workflow/环境/冻结来源和实际 workspace 已回读。
- [ ] 已将真实逐条终态及最后阻塞发送到可见对话，未执行项明确列出。
- [ ] 未完整只保存阶段报告，不标 completed/testing_closed。
- [ ] 当前命令与会话/租约分别交代，未擅自停止或释放。
- [ ] 本批拥有的源码已 commit、push，远端 SHA 已核对；失败明确写未发布。
- [ ] 最终回复是结果、原因、证据、未完成项，不是未来计划。
