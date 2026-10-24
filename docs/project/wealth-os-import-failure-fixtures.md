# WealthOS 导入失败与恢复样本

类型：产品证据与测试 fixture
状态：当前参考 fixture
最后核验：2026-08-11
计划引用更新：2026-09-12
权威范围：离线账单预检、整批阻断、逐行判定、失败证据保留和修复重导

## 交付结论

[样本目录](../../apps/api/tests/fixtures/wealth_os/import_failures/README.md)把代表性组合样本的
八个异常源冻结为可机读的失败与恢复旅程：

- 缺列在创建批次前以稳定解析错误拒绝；源文件 hash、幂等键和错误信息仍属于导入尝试证据。
- 重复行、未知证券、错误时区、汇率证据缺失、现金不守恒和持仓数量不守恒均产生稳定的
  `blocking` finding，整批状态为 `blocked`。
- 部分失败样本固定三条解析结果：两条 `accepted_for_review`、一条 `rejected`；它只用于
  行级解释，整批仍禁止物化，不能把可解析行部分应用。
- 八份修复 CSV 和一份两日 HKD/CNY 冻结汇率证据证明所有场景可恢复。恢复不修改失败批次，
  必须以新的幂等键重新导入；通过预检后也只进入 `review`，仍需人工显式应用。

`scenarios.json` 固定场景 ID、预检阶段、源文件 SHA-256、finding code/severity/row、行级结果和
恢复动作；`fixture-manifest.json` 同时冻结本目录文件和外部异常源，防止修复证据与失败源
静默漂移。全部样本均为合成数据、无个人信息，许可为 `CC0-1.0`。

## 当前实现边界

本制品验证现有 `wealthquant-broker-history-csv-v1` parser 的失败关闭行为，没有新增生产 route、
数据库迁移或真实外部连接。当前服务在解析成功后才创建批次，因此缺列表头错误属于
`rejected_before_batch`；其它异常创建 `blocked` 批次。只有无阻断的新批次可以进入 `review`，
且 `apply` 仍要求人工理由和审查版本。服务还会按账户和源文件 SHA 去重，因此汇率恢复文件
显式记录冻结证据引用并产生新 hash，避免新幂等键被旧 `blocked` 批次的源文件去重短路。

完整的用户界面“预检—映射—预览—幂等写入—回滚”旅程按[开发计划](wealth-os-development-plan.md)的可信组合与外部事实轮次实施；本样本作为其
稳定验收输入，不把 fixture 误写为已上线能力。

## 验证

```bash
python3 scripts/verify_wealth_os_import_failure_fixtures.py
uv run --project apps/api pytest -q --noconftest \
  apps/api/tests/test_import_failure_fixtures.py
```

校验器检查八类精确覆盖、内外部 hash、脱敏与许可、原子阻断策略、逐行部分失败、恢复文件和
双日汇率证据。定向测试隔离加载真实 parser，逐项证明失败源按冻结 finding 关闭、修复证据无
`blocking` finding、重复校验不改写 fixture，且外部异常源漂移会失败。
