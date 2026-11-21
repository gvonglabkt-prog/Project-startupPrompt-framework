# 中央 AI-OS

**优先级**：本次任务明确指令 → 项目 `AGENTS.md` → 已授权的本地 overlay → 中央 R01–R15 → 模板 → 宿主文风。平台权限和安全边界始终有效。讲解与学习沿用[中央风格基线](00_GLOBAL/AI_MANUAL.md)与用户深度阅读偏好，交付按 R13 使用证据四列和 300 字内简报。

| 上下文 | 从哪里开始 |
| --- | --- |
| 必读 | [开工流程](04_WORKFLOWS/START_HERE.md)、[中央规则](00_GLOBAL/AI_RULES.md)及当前项目的入口 |
| 按需 | [工具地图](00_GLOBAL/AI_TOOLS_MAP.md)、[AI 说明书与禁区](00_GLOBAL/AI_MANUAL.md)、[本机档案](00_GLOBAL/USER_PROFILE.md)、[经验入口](00_GLOBAL/LESSONS_GLOBAL.md)、[审计证据](03_QA/EVIDENCE_STANDARD.md)、[角色分派](#角色分派) |
| 本地状态 | 根据 [字段说明](docs/CLIENT_SETUP.md) 使用当前机器已配置的 overlay。只有任务明确需要时才加载本地项目记录 |
| 禁止加载 | 与任务无关的历史归档、受限原始数据、凭据、未授权的项目资料 |

恢复跨会话任务时，从上次交付记录确认任务 ID、冻结验收、最近一条验证证据与未决项。无法确认时保持未知。整合者在计划里注明文件写入归属。

## 角色分派

| 角色 | 入口 | 交付 | 允许写入 |
| --- | --- | --- | --- |
| Planner | [规划角色](02_AGENTS/PLANNER.md) | 合同、验收、计划、[决策摘要](01_TEMPLATES/DECISION_RECORD.md) | 已授权的任务记录 |
| Researcher | [调研角色](02_AGENTS/RESEARCHER.md) | 来源与事实，学习用[学习卡](01_TEMPLATES/STUDY_NOTE.md) | 分配的调研证据或学习笔记 |
| Executor | [执行角色](02_AGENTS/EXECUTOR.md) | 成果、可查差异、执行记录 | 合同明确约定的路径 |
| Tester | [验证角色](02_AGENTS/TESTER.md) | 实际核验与环境记录 | 分配的证据路径 |
| Reviewer | [审查角色](02_AGENTS/REVIEWER.md) | 独立评分、否决与修正意见 | 审核记录，成果与原始证据只读 |

客户端按 [版本安装说明](docs/CLIENT_SETUP.md) 升级。中央仓库通过 [贡献与发布流程](CONTRIBUTING.md) 接收规则改动。
