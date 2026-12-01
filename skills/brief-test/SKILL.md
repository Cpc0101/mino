---
name: brief-test
description: 把需求提示词整理成开工简报：环境、测试端、本次范围、覆盖矩阵、运营前置和结果回写。用户丢来提示词、说可以测了、要梳理测试端或数据、用例还是空的、或只测新增/某个环境时使用。简报写完立刻继续下一步，不等待批准。不把简报当成测试通过。
---

任务包含遍历、环境差异或全量验收时，先读[分项计划与单次全量交付](../mino/references/testing-plan.md)。新计划模式的范围、续接和回执展示按该契约；旧服务不冒充已支持。

# 开工简报

测试任务先读[测试质量、缺口求助与逐条回执](../mino/references/execution-discipline.md)。不编环境、包名、模型 ID 或预期。

这段技能用来替掉人工梳理。简报是当次事实的记录，不是审批单。写到对话里之后立刻做用户已经要求的下一步：空用例表直接写入、该配置的直接配置、该分析的直接分析、该跑的直接跑。未知格子跳过并记下来，其余继续。

只有继续就会写错对象时才问：多个项目对不上提示词，或飞书没有可用的写入命令。已经能从提示词、需求文档、表格或 Nexus 确定的事，不再要一次确认。

已经锁定全文用例、用户只要改一条脚本或看一条回执时，直接用 `analyze-test-case`、`write-test-cases` 或 `run-test-cases`，不重出简报。

## 先读来源

1. `project_list`。唯一项目直接用。多个项目里有名称或链接对得上的，用那一个。都对不上才问。
2. `requirement_list`。用标题和链接对齐已有需求，没有就在下一步登记。
3. `resource_env_get`。环境名以这里和脚本仓 `config.yaml` 的 `envs` 为准。
4. `repo_apps_get`。测试端对齐已同步的应用 key、平台和各环境身份。
5. 飞书正文走 MCP `cli_query` 的 `feishu` CLI：
   - 需求文档：`docs +fetch`，`doc` 为链接，`doc-format` 为 `markdown`；
   - 用例表和数据表：`wiki +node-get` → `sheets +sheet-list` → `sheets +cells-get`。
   记下 spreadsheet token、sheet_id、range、revision。options 以当前 CLI help 为准。
6. 提示词要求在运营后台配置时，读已安装的 `zhw-ops-shared`，查完相关记录后在同一次任务里写 test / qa。

权限拒绝、范围截断或 CLI 失败时保存原始失败，并继续不依赖这份正文的工作。读取失败不是空表。

## 多份资料和功能期次

同一功能的不同应用文档绑定同一 requirement_id；不同期次共用 feature_id。先 `quality_requirement_documents` 查已绑定的需求、技术、数据和引用资料，逐份机器读取并用 `quality_document_save` 保留 provenance/completeness，再绑定具体修订。多份文档不能只选一个 source_url 当作全部来源。

用 `quality_context_build` 固定本次 app/platform/environment/build；读完 rules/documents/cases/memories/issues 的分页和文档正文/表格。不完整或冲突资料列入简报缺口。旧基线使用原 target，不用当前需求标题或当前代码覆盖旧规则。工具未部署时如实说明，现有原文转换路径可继续，不声称使用了团队记忆。

空用例或要求设计/增量维护时交给 [design-test-cases](../design-test-cases/SKILL.md)，已有原文的范围分析仍由 analyze-test-case 完成。

## 简报写到对话里，然后继续

查完来源后把简报发到可见对话。发完不等回复，按文末交接继续。

```text
需求：
长期功能 / 期次 / 基线：
上下文包 ID / hash：
文档：（逐份列类型、适用端、revision 和完整性）
用例表：
数据表：
revision / sheet_id / range：

环境：
  名称：
  依据：（提示词原句，或 resource_env / 应用身份）

测试端：
  - 端 / 应用 key / 平台 / 这次要证明的事 / 证据通道

本次范围：
  要测：
  跳过：
  回归：
  阻塞：
  顺序：（本次全部 | 只测新增 | 先新增再回归核心）

矩阵：（没有组合数据时写「无」）
  - 格子 ID / 轴值 / 预期出处 / 证据通道 / 前置 / 处置

前置：
  - 做什么 / 在哪个系统 / 解除哪些格子

回写：
  结果写到哪张表：

仍未知、已跳过：
  - 缺什么 / 已经查过哪里 / 不影响哪些工作
```

证据通道只使用这三个值：

| 通道 | 用来证明 |
|---|---|
| `scout_ui` | 被测应用界面上的事实，经 Scout 取证 |
| `ops_readback` | 运营后台查询或写入后的回读 |
| `external_measure` | 导出文件、切片软件或其他界面外的测量 |

尺寸、文件内容和后台字段留在各自的通道里。界面证据不拿来充当切片尺寸或后台字段。

登记和锁定：

- 项目、标题和链接已经确定时，立刻 `requirement_save`，写入 `source_url`、`cases_url` 和 `app_ids`。
- 测试工作流已有 `agent_task_id` 时，`agent_workflow_draft` 记下当前动作。`note` 放简报摘要，不超过 2000 字。
- 用例表为空：`agent_workflow_bootstrap` → draft 记下正在写入 → 直接把用例写入飞书 → 回读 → `agent_workflow_init` 锁定读到的全集。空表在回读成功之前不锁定。

## 环境和测试端

提示词点名的环境直接用。「测试环境 / test」「pre」「线上 / prod」对到 `resource_env_get` 或应用 `envs` 里的现有名字。提示词写了 test 未部署、去 pre，就打开 pre。

该环境没有包名或 URL 时，这个端转到 `repo-config` 补已有事实能补上的配置；补不上的身份记入未知，其他端继续。不新建环境名，不编 URL 或包名。

提示词里的每个表面都占一行测试端。对得上 `repo_apps_get` 的写下应用 key。对不上的界面端记入未知并跳过该端。切片软件和导出文件使用 `external_measure`：简报写明要量的量和文件从哪来，测量和界面用例并行推进，互不等待。

## 覆盖矩阵

提示词、需求文档或数据表给出了轴（模型 ID、方案、模型类型、尺寸规则等）时才建矩阵。轴值只来自表格单元格或需求原句。缺的轴值不补，那一格记未知并跳过。

每一格包含：

- 格子 ID：能对应用例 ID 时用用例 ID，否则用稳定轴值拼出
- 预期：引用需求原句或表格单元格。原句没有预期时，该格记未知并跳过，其他格继续
- 证据通道
- 前置：`none`、`ops_config` 或 `data_missing`
- 处置：`in_scope`、`skip`、`regression`、`blocked`

用户点名跳过的项，和需求正文写明未就绪的项，处置为 `skip`。用户说截图里先别测、但没有可读清单时，这一句记未知，不据此停掉其余用例。

## 增量

用本次读到的 revision 和用例行做清单。已有工作流时先 `agent_workflow_get`，对照上次来源。

- 用户要求只测新增：`in_scope` 是相对上次 revision 的新增和改过的行；未改的核心行放进回归，本次不跑。
- 用户要求先测新增再回归核心：顺序写 `先新增再回归核心`。新增有终态后接着跑回归行。
- 没有上次 revision：整张可读表是库存。提示词里的「大约 N 条」只是线索，条数以读到的行数为准。

原文全集由 `analyze-test-case` 锁成 `expected_units`。本次执行用 `in_scope`。子集跑完时写明跑的是哪一批。

## 运营前置

`prep=ops_config` 的格子先做配置，再测对应界面。提示词已经要求配置时，按 `zhw-ops-shared` 在 test 或 qa 直接查、直接写、写完回读。生产沿 ops-cli 既有边界，不在本技能另加一道确认。

回读成功只表示前置完成。用例是否通过仍看后续界面或测量证据。配置失败的格子保持 `blocked`，不依赖它的格子继续。

## 写入用例表

用例表为空，或矩阵在需求里有预期、表里还没有对应行时，直接用 MCP `cli_execute` 写入飞书。预期文字来自需求原句或数据表，不另写一套判断。

写入前用 `cli_query` 的 help 或 schema 确认当前表格写入命令。用户这次要求已经包含设计并写入用例；CLI 需要确认旗标时直接带上，不再向用户要一次批准。写完对同一 range 回读，用回读结果进入 `analyze-test-case`。

执行结果写回用户指定的那张表，一格一行，不改预期原文。找不到写入命令时，把失败原因写进简报，并继续不依赖写表的分析；不改用浏览器填表。

## 交接

简报发出后按用户原话继续，不追加「是否开始」一类问题。

| 现状 | 立刻做 |
|---|---|
| 用户只要梳理、不要往下测 | 简报和写表到此为止 |
| 应用身份缺失 | 能补的走 `repo-config`，该端跳过 |
| 用例已在表中或刚刚写完并回读 | `analyze-test-case`，后续沿用本次 `in_scope` |
| 前置还堵着部分格子 | 做前置并回读；没堵住的格子同时往下 |
| 用户要求写脚本或开始测试 | `write-test-cases`，需要执行时接 `run-test-cases`，只跑 `in_scope`；回归按简报顺序接着跑 |
