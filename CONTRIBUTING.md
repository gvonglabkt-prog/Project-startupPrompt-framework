# 中央 AI-OS 贡献与发布

客户端固定在已审核的 tag。日常使用更新本机 `local/lessons.md`。需要共享的教训脱敏后，从维护者分支发 PR。保留触发条件、复现或证据来源、修正、适用范围和独立审核结果。客户端不直接修改或推送中央分支。

维护者完成审核后先跑[本地验证](docs/CLIENT_SETUP.md#验证)。改动发布文件时重复生成 `MANIFEST.sha256`，复核其文件范围。版本改变时同步更新 VERSION 和[迁移说明](00_GLOBAL/CHANGELOG.md)。新标签经用户批准发布。要求 PR、独立复核和 CI 状态检查，关闭强推，核验私有可见性。GitHub 私有仓库的保护能力取决于账户方案。[分支保护](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) · [CODEOWNERS](.github/CODEOWNERS)

共享经验的新增、合并和退役从[通用经验入口](00_GLOBAL/LESSONS_GLOBAL.md)登记，并附受影响 ID 和独立复核。
