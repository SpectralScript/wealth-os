# 风险 DTO 持久黄金样本

此目录由 S07 真实 HTTP → 平台 Worker → 受限 I/O 容器 → WealthQuant 公共 LocalArtifactStore 生成。
`golden-entry.json` 是入口，关联真实成功运行、固定输入/环境和公共引用摘要；运行 UUID 子目录的
`receipt.json` 为 OS 接收凭据，`store/` 下文件为库公共 writer 原样生成。不要手改技术对象或 manifest。

宿主 DTO 契约为 `wealth-os.risk-dto/v1`；`risk_report` 是公共制品用途标签，不宣称完整领域 RiskReport codec。
样本不包含登录 token 或原始租约。机器证据记录所有固定文件摘要。通过仓库根目录执行：

```bash
apps/api/.venv/bin/python scripts/probe_program_run_saved_result.py /tmp/wealth-os-s07-reopen.json
```

脚本用新的只读候选容器回读原样本，在临时副本注入篡改/缺失并确认拒绝。失败须核对固定镜像、
代码/环境身份和公共 reader；不允许重写对象来掩盖 hash 不符。S08 可用该入口验证重新关联，不能
仅凭 OS 凭据绕过库完整性校验、当前权限或 ProgramRun 终态规则。
