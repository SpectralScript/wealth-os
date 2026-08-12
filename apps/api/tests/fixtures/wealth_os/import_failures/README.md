# 导入失败与恢复样本

本目录是 `fixture-import-failures-v1` 的合成测试契约，复用
`../representative_portfolio/anomalies/` 中由 `fixture-representative-portfolio-v1` 冻结的异常源文件，
并补充逐场景预检期望、行级结果和可验证的恢复证据。全部内容均为合成数据，
不含真实账户、个人信息或登录凭据，按 `CC0-1.0` 使用。

## 处理语义

导入先完成表头、逐行引用、业务语义、外部证据和守恒预检，再决定批次状态。
表头级解析错误在创建批次前拒绝；其余任一 `blocking` 发现都会令整个批次进入
`blocked`。即使部分行能够解析，它们也只标记为 `accepted_for_review`，不得部分应用，
也不得物化到账本、持仓、成交、现金或估值事实。

失败证据不可原地修补。系统应保留原源文件 hash、幂等键、发现和逐行结果；修复 CSV
或补齐冻结汇率证据后，使用新的幂等键发起新导入。新批次通过预检后只进入 `review`，
仍需人工显式应用，不会自动物化。

## 文件

- `scenarios.json`：八种失败的稳定 ID、阶段、期望发现、行级判定与恢复动作。
- `recovery/*.csv`：修复后的整批重导文件，不覆盖异常源文件；缺失汇率场景的新 CSV
  还会记录冻结证据引用，以生成可重导的新源文件 hash。
- `recovery/missing-fx-rate-evidence.json`：缺失汇率场景的两日冻结证据。
- `fixture-manifest.json`：本目录文件及外部异常源的 SHA-256 冻结清单。

校验命令：

```bash
python scripts/verify_wealth_os_import_failure_fixtures.py
```
