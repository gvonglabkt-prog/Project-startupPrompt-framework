# AI-OS 客户端设置

## 第一次安装

要求 Git 和 Python 3.10+。使用你有权限的私有 GitHub 仓库。下面的初始标签在实际发布并通过远端验收后可用。仓库地址为 `https://github.com/gvonglabkt-prog/AI-OS-PENGs.git`。

Windows PowerShell：

```powershell
$env:AI_OS_ROOT = Join-Path ([Environment]::GetFolderPath('UserProfile')) 'AI-OS'
git clone --no-checkout https://github.com/gvonglabkt-prog/AI-OS-PENGs.git $env:AI_OS_ROOT
Set-Location -LiteralPath $env:AI_OS_ROOT
git switch --detach v2.0.0
python -X utf8 scripts/portable.py verify
```

macOS 与 Linux：

```sh
export AI_OS_ROOT="$HOME/AI-OS"
git clone --no-checkout https://github.com/gvonglabkt-prog/AI-OS-PENGs.git "$AI_OS_ROOT"
cd "$AI_OS_ROOT"
git switch --detach v2.0.0
python3 -X utf8 scripts/portable.py verify
```

首次安装到新的或空的目录。多人维护时以私有远端的授权决定可见性和写入权限。复制[机器配置示例](../local/machine.example.yaml)为 `local/machine.yaml`，填写宿主版本、实际解释器路径、项目根、权威资料来源及授权状态。模板中的 Python 字段与实际执行证据保持一致。`local/profile.md` 保存最小档案，`local/lessons.md` 保存经验，`local/tasks/` 保存任务和证据。已有任务升级前先备份，并参考 [schema 2 迁移](#schema-2-迁移)。

## 技能

Codex 在仓库中发现 `.agents/skills`。其他工作区使用时可显式运行 `python scripts/install_skills.py --host codex` 预览，然后加 `--apply` 建目录链接。默认使用 `~/.agents/skills`。若装机验证明确使用旧 `$CODEX_HOME/skills`，可用 `--destination` 指向已确认目录。Claude 用 `--host claude`，通过仓库 `CLAUDE.md` 导入 AGENTS。Windows 试符号链接，失败时使用目录联接。已有同名技能先手动确认和备份，安装器会拒绝覆盖。宿主不支持技能时使用 [开工流程](../04_WORKFLOWS/START_HERE.md) 中的文字入口。

## 升级

客户端固定在 detached tag。确认 `AI_OS_ROOT` 对应当前 checkout，显式运行 `python -X utf8 scripts/sync.py --to v2.0.0`，把示例 tag 换成远端实际存在的批准版本。同步先 fetch，核对远端标签，再在隔离目录验证目标清单、链接和回归，最后以 fast-forward 更新已固定版本。客户端保留 `local/`。升级阻断时查退出原因，不强制重置。重新拉取前先确认远端、新标签与本地记录。

### Schema 2 迁移

从旧版本升级前备份 `local/tasks/`。升级客户端会保留 `local/`。旧 schema 1 任务及 `acceptance_lock.json` 保持原样保留，证据继续使用原任务目录内的相对路径。

要继续旧任务时，用 [任务工具](TASK_TOOL.md) 的 `new` 创建不同 ID 的 schema 2 任务，在新合同引用原任务 ID 和验收记录。重填强制项、两种预期退出码和宿主提供的真实身份，再运行 `lock`。未披露的身份留空，审核保持待审。既有评分与证据保留原始归属，新任务的执行和审核按新锁取证。

## 验证

```sh
python -X utf8 scripts/validate_os.py
python -X utf8 scripts/test_task.py
python -X utf8 scripts/test_portable.py
python -X utf8 scripts/portable.py verify
```

本机项目副本审计使用忽略的 `local/overrides.json`。对象含 `projects` 数组，每项有 `root` 与 `exceptions`。例外以相对文件名为键，记录 `central_sha256`、`overlay_sha256` 和具体 `reason`。校验器逐项检查。没有本机项目配置的干净克隆使用隔离覆盖样本回归。未发布的本机内容不会被 CI 读取。清单以 Git 的 LF 文本规则保证跨平台字节一致，版本可信度仍依赖经批准的远端与标签治理。

自动敏感信息扫描覆盖典型路径、内部资料域名及凭据格式。维护者在批准发布前还需核对文件清单和上下文。
