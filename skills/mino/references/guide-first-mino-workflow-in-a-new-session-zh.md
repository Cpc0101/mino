中文翻译；[英文主版本](guide-first-mino-workflow-in-a-new-session.md)。按需阅读，保留原文/UI/API 字面量。

## 每个新会话首次开始 Mino 工作流

1. **先运行只读更新预检，再做业务操作**：

```bash
python3 "<mino-skill-dir>/scripts/check_updates.py" --json
```

`<mino-skill-dir>` 是已安装的 `mino` 技能目录。预检会比较本地 Skill 的 `VERSION` 与本机 `mino-scout update-check`，并报告 `routing_policy` 与 `codex_guard`。读取顶层 `overall_state`；网络不可用时它是 `unknown` 且 `check_complete=false`，不把它说成“已是最新”，也不要因此编造版本。同一会话只做一次，避免每个业务请求重复联网。

2. **需要安装或更新时，先询问，再由 Agent 执行**：
   - `consent_required=true` 时，逐项读取 `consent_actions`，使用其中的 `question` 询问用户并说明 `impact`。不要要求用户手工复制命令、运行脚本或编辑 `AGENTS.md`；这是本机持久状态变更，必须由 Agent 在用户明确同意后执行。
   - 用户可以一次同意全部动作，也可以逐项同意。未同意的动作保留现状，不得报告为已安装或已更新；客户端弹出的系统权限确认与这里的业务确认是两道独立门禁。
   - Skill 有更新：同意后执行该动作的 `command`，安装器会从 GitHub 复制真实目录，并校验目标版本与禁止软链。当前客户端通常不能热加载，更新完成后停止业务并请用户新开会话再继续。
   - Scout 有更新：同意后只使用预检返回的固定 `build_id` / `release_tag`，由 Agent 执行更新；先说明会停止或替换本机 Scout、可能中断执行。不要使用 `latest`，不要丢失运行中任务或重放结果未知的写操作。
   - Scout 未安装：使用 `kind=install_scout` 的动作先询问用户。同意后按 `onboarding` 调用 MCP `scout_install_token`，只在本机执行匹配系统的安装请求；一次性凭证不要写入对话、日志或提交。未同意时不得申请凭证或安装。
   - 旧版 `mino-scout` 不支持 `update-check` 或本地 manifest 不可用时，可在 MCP 可用后调用 `scout_release_meta` 获取最新版本信息，再用 `mino-scout status` 比较；仍无法确认就保持 `unknown`。

3. **检查持久路由策略**（预检输出中的 `routing_policy` 也可直接使用）：

```bash
python3 "<mino-skill-dir>/scripts/install_routing_policy.py" --check
```

`state` 不是 `current` 时，向用户说明：Skill 与 MCP `initialize.instructions` 是软引导，平台仍可能优先选择 Computer Use；写入 `$CODEX_HOME/AGENTS.md`（未设置时为 `~/.codex/AGENTS.md`）的托管块才会成为跨会话持久规则。**取得用户确认后**再执行 `--apply`，由 Agent 完成写入，不得静默修改用户主目录，也不要让用户自己复制路径或命令。目标客户端若使用其他 `AGENTS.md` 路径，显式传 `--path`；遇到 `conflict` 就停下，不覆盖原文件。规则变更后通常需要新开会话才生效。

4. **检查 Codex UI guard**（预检输出中的 `codex_guard`）：本机若仍暴露 `cua_repl`、屏幕捕获或可执行浏览器自动化的 `node_repl`，必须把“提示优先 Mino”与“工具已被阻断”分开陈述。`state` 不是 `current` 时，说明它仅在 Agent 显式启用的测试会话中阻断 Computer Use、屏幕捕获和 `node_repl` 中的 Playwright/Puppeteer 等浏览器自动化，普通任务默认不阻断；取得用户确认后执行 `install_codex_guard.py --apply`。它是可撤销的 `PreToolUse` guardrail，不是完整 sandbox，也不能替代管理员 `requirements.toml`；hook 失败或特殊/hosted tool 路径仍可能绕过。变更后需新开 Codex 会话，并在 `/hooks` 中审查、信任该用户级 hook；未信任时 Codex 会跳过。

5. **调用 MCP `agent_guide`**，读取当前路由契约和工具列表（默认 brief；需要完整规则、边界条目和测试扩展时传 `detail="full"`，不要每次都读全量）；不要凭记忆猜工具。若 MCP 尚未配置，先转 `onboarding` 门禁完成接入，接入后再调用；不要因此改用其他工具。
6. 预检结果为 `current`、`unknown` 或本机未安装时，按实际结果继续判断当前任务需要 MCP、CLI 还是首次安装；`unknown` 必须如实说明。

> `0.1.15` 及更早版本还没有这个统一入口，无法由本技能自动完成首次预检。先按 `update-skills` 引导安装一次 `0.1.16+`，安装同样由 Agent 在用户确认后执行，不要求用户复制命令；再新开会话，之后才由启动门禁自动检查。


新明确 QA 且 hooks 当前/已信任时，预检前显式 `install_codex_guard.py --activate-startup-session <真实session-id> --profile testing|execute-only`；仅保护启动空窗，不声明工作流、派单或恢复旧任务。真实预检阻塞用 `--checkpoint-startup-session` 带 reason/next-action/evidence 记录精确非最终检查点；可选更新和无关旧候选 not_found 不是阻塞。核验当前工作流后再 --activate-session 显式提升；阶段、绑定、实际接受的推进均到位后移交原长任务续接保护。

## 必需依赖与可选维护

发现更新不等于运行环境不可用。用户拒绝/禁止技能、Scout、hooks 可选更新时保留安装版本，如实报告 unknown，核验实际必需 MCP/Scout 依赖正常即可继续。已批准替换技能且需要新会话时才形成真实检查点，不是完成。必需 OAuth/MCP/Scout 故障记录实际错误并走 onboarding，不绕过认证/目标自动化。

已知任务用 agent_task_get，不扫描无关旧看板；agent_task_list 用实际 schema 支持的 detail=summary、小 limit 和 next_offset/has_more。response_too_large 缩小查询，不重复相同大请求。可选旧候选 not_found 不影响成功登记的当前任务；当前必需绑定缺失要恢复，不能猜 ID。429 遵循服务端退避；写结果省略保留原 ID 回读，不重放。

云端登记前真实必需依赖/同意阻塞，只能在活动启动轮次用 `install_codex_guard.py --checkpoint-startup-session <真实session-id> --reason <实际错误> --next-action <解阻条件> --evidence <真实工具或文件引用>` 记录，并发送 Stop 要求的精确非最终检查点。不建/关云端任务。exec runner 使用 --require-startup 而无云端登记时仍返回非零：明确启动检查点，不是业务完成。
