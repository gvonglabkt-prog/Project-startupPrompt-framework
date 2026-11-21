# 构建与发布证据

原有构建审计在客户端 `local/archive/pre-portable/` 保存完整字节副本。本轮锁定验收、机器环境、回归日志和独立评审保存在 `local/audit/`。GitHub 发布状态以实际远端标签和工作流为准。如需验证本地候选，照 [客户端设置](CLIENT_SETUP.md) 执行校验。

中央仓库还没有提交时，可生成 `MANIFEST.sha256` 作为候选文件集的 SHA-256 清单，注明无提交号并附清单的 SHA-256。清单不含自身和本机资料。正式版使用受控远端 tag 与清单共同核对版本。[证据规则](../03_QA/EVIDENCE_STANDARD.md)
