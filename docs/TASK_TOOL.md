# 本地任务工具

在当前 OS 根目录运行。需 Python 3.10+，仅标准库。以下流程冻结、封装和核对记录，实际运行、身份核验与人工批准各由相应角色完成。

```powershell
python -X utf8 scripts/task.py new example
python -X utf8 scripts/task.py lock local/tasks/example
python -X utf8 scripts/task.py review-pack local/tasks/example
python -X utf8 scripts/task.py check local/tasks/example
```

`new` 生成 schema 2、合同、验收及 `RUBRIC.md` 评分表快照。填真实 `executor` 对象（`agent_id`、`model_id`、`session_id`），把验收表所有强制 ID 写到 `mandatory_ids`。每个强制项填 `expected_replays`，如 `{"A1":{"exit_code":0,"independent_exit_code":0}}`，负向验证可预期非零退出。锁固定合同、验收、评分表哈希、身份、强制 ID、两种预期退出码、分数门槛和轮次上限。宿主没有披露身份时留空，`lock` 仍可成功并冻结验收。缺执行者身份的有效锁下，`review-pack` 返回 `BLOCKED`（退出码 1），不生成盲审包。`check` 返回 `NEEDS_REVISION_OR_REVIEW`（退出码 2），记待独立审核。若之后拿到真实身份，关联旧验收另建任务版本并重新锁定。schema 1 的保留与续办见[迁移步骤](CLIENT_SETUP.md#schema-2-迁移)。

Tester 把脱敏的交付快照填入 `deliverables`（每项含 `file`、`sha256`）。证据包含 `id`、`kind`、相对任务目录的 `file` 和 `sha256`、含时区的 `recorded_at` 与 `environment`。将完整命令、实际 `cwd`、`exit_code` 与事先记录的 `expected_exit_code` 写入每条 `command/ui/calculation` 证据。每条的 `independent_check` 使用另一文件，含同样的路径、哈希、命令、目录和退出码。环境含实际解释器绝对路径和版本，保存在本机。记录来自实际运行和独立复核。

| 证据种类 | 可复跑测试的附加字段 |
| --- | --- |
| `command` | 上述命令及独立复核字段齐全。 |
| `ui` | 截图文件、网址 `url`、实际步骤 `steps`、`error_log` 的相对文件与哈希。命令记录可用浏览器测试或可复跑的操作记录。 |
| `calculation` | 加 `formula`、`input_version`，独立复核采用独立计算或数据抽样复算。 |
| `research`、`inspection` | 可作为补充证据。调研加 `source_url`、`source_version`；纯文档也可用明确的链接、结构或内容检查命令复跑。 |

`review-pack` 输出包对象和 `package_sha256`。由整合者在**新的执行上下文**向 Reviewer 发送这份输出和其中引用的已检查附件，使 Reviewer 看不到执行身份、自评分、结论、任务 JSON 或完整原会话。工具拦截结构字段及已知身份文本。Tester 仍需检查原始日志、命令与截图是否透露身份，清除附件中的身份标签可保留只供本机验证的原件。用只读或隔离环境复跑预先授权的命令。

Reviewer 独立返回 `review.json`。以下展示其形状，所有示例都是占位，实际字段对应本轮真实审核。`REVIEW.md` 补充人读说明。只有 Reviewer 可以出具评分和结论，整合者原样写入审核文件，再镜像到 `task.json`，保留 Reviewer 会话来源。在 `REVIEW.md` 的交接栏记录宿主、Reviewer 的实际会话 ID、收到回执的时间与可回查出处（会话链接或宿主事件记录）。会话材料只留本机受控位置。无法回查来源时记录「未知」并标待独立审核。此栏供人工核对，`check` 不读取该栏或验证宿主会话。

```json
{
  "schema_version": 2,
  "task_id": "example",
  "revision_round": 0,
  "rubric_version": "1.1",
  "package_sha256": "<review-pack 返回的摘要>",
  "reviewer": {"agent_id":"<实际值>", "model_id":"<实际值>", "session_id":"<实际值>"},
  "review_status": "approved",
  "order": ["requirements", "correctness", "evidence", "stability", "maintainability", "documentation"],
  "decisions": {"A1":{"status":"pass", "evidence_ids":["E1"]}},
  "scores": {"requirements":25, "correctness":25, "evidence":20, "stability":15, "maintainability":10, "documentation":5},
  "rationale": {"requirements":"依据", "correctness":"依据", "evidence":"依据", "stability":"依据", "maintainability":"依据", "documentation":"依据"},
  "veto": {"safety":false, "data_integrity":false, "mandatory_acceptance":false}
}
```

`check` 重新计算包摘要，核对审核文件中的轮次、rubric、顺序、身份、决策、六维分数及否决，并与任务记录交叉检查。每个强制项至少关联一条实际与锁定预期相符、独立复核也相符的 `command/ui/calculation`，其当前所有可复跑引用均须符合预期。冲突或被取代证据保留为历史，阻止失败证据混在当前通过项。不同测试需不同预期时拆成独立验收 ID。与执行者同 Agent、同会话、同模型族，或未知模型族都不能满足审核。工具按受支持的模型 ID 前缀保守归类，OpenAI GPT 与 o 系列按同一组处理，Claude、Gemini 等另列。宿主未报告真实值就保持待审。这个分类和哈希**仅核验记录一致性**。同样能写两份记录的人可伪造内容，真实身份、真实运行与人工批准仍须独立复核。相关实验和抽样约定见[评分表](../03_QA/SCORING_RUBRIC.md)。

`check` 退出码 0 表示 `READY_FOR_HUMAN`。任务 JSON 里的人工字段只作备注，无法触发最终通过。退出码 2 表示待审核或待修正，第三轮失败转人工。`check` 退出码 1 表示记录不匹配或结构异常（包括审核记录的身份异常）。遇到蒸馏、微调、混合或无法归属的标识时保持待审。`check` 将结论完整的轮次按顺序写入本机 `review_history/`，重复原记录可复查，跳轮、回退和同轮替换会拦下。成果、证据或独立审查发生变化时保留旧记录，按顺序重出盲审包。只验证可见的历史一致性，担任同一文件写入权限的主体仍可篡改历史。

原件只留在被忽略的 `local/tasks/`。截图、数据、业务日志和身份元数据应由本机权限管理。`python -X utf8 scripts/test_task.py` 用隔离合成数据验证这些关卡，结果留在 `local/.tmp/runtime_test_results.json`，合成样例不代表真实跨模型族审核。
