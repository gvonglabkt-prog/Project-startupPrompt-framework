# AI 与工具地图

| 工作 | 能力 | 记录 |
| --- | --- | --- |
| 本地工程执行 | Git、Python 3.10+、文本检索和宿主终端 | 启动目录、实际命令、退出码、结果 |
| 页面验证 | 浏览器控制或项目测试工具 | 点击路径、截图、报错核对 |
| 数据与 SQL | 隔离环境、可复现的查询或脚本 | 输入版本、结果和独立复核 |
| 调研 | 官方文档与原始论文 | 来源版本、访问日期、适用范围 |
| 同步升级 | Git、Python 和已批准的私有远端访问 | 验证 tag、清单哈希、输出与状态 |
| 独立审核 | 独立 Agent 或人类审核上下文 | 实际身份和审查证据 |

录入 Python 环境时使用运行该命令的解释器。执行 `python -c "import sys; print(sys.executable); print(sys.version)"`，将绝对路径与该解释器报告的版本一同写入本机 `local/machine.yaml` 或私有证据。不同终端的 PATH 可能不同。[证据规范](../03_QA/EVIDENCE_STANDARD.md)

Codex 从项目 `.agents/skills` 加载仓库技能。Claude Code 使用 `CLAUDE.md` 中的 `@AGENTS.md` 导入统一入口，技能使用宿主目录链接。[Codex 技能位置](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) · [Claude 规则导入](https://code.claude.com/docs/en/memory#share-one-file-with-other-coding-tools) · [Claude 技能位置](https://code.claude.com/docs/en/skills)

`ai-os-kickoff` 由用户主动启用。按[开工表](../开工prompt.txt)，Agent 先给带推荐值的四格与整份可改验收清单。只有清单里标 ❓ 且会改变结果的分歧，才用 `$grill-me` 按依赖顺序一次一问，每题带推荐答案。WorkBuddy 或其他宿主没有可用技能时，按同一协议用文字执行。用户明确确认后，写回开工单并冻结验收，将相关决策摘要落到当前任务。只配置 [已知宿主](../docs/CLIENT_SETUP.md)，其他宿主的自动加载状态需单独验证。

来源核对日期为 2026-11-19。当前客户端的版本及加载结果以本机 `local/machine.yaml` 和验证记录为准。
