# 量化项目代表性样本

本目录是 `fixture-quant-project-v1` 的完全合成量化 fixture，按 `CC0-1.0` 使用，
不包含真实行情、策略秘密、个人信息或投资建议。

样本固定一套 PIT 数据快照、一个隔离执行环境和两个策略版本，并覆盖五种运行证据：

- 基线运行成功并产生完整指标、权益曲线、成交和日志制品。
- 非法参数在输入校验阶段失败，保留错误分类、影响和修正动作，不产生结果。
- 用户取消运行只保留日志和取消检查点，明确没有已提交结果。
- 恢复运行的 attempt 1 因 Worker 心跳丢失失败；attempt 2 复用完全相同的冻结输入成功，
  与基线运行具有相同 input fingerprint 和 result hash。
- challenger 使用同一数据、环境、区间、标的、基准、成本、滑点、日历和随机种子，
  只改变策略版本与观察窗口，因此允许比较。

比较契约同时覆盖三种状态：恢复运行与基线 `reproduction_match`，两个成功策略运行
`comparable`，失败/取消运行因没有完整结果而 `not_comparable`。challenger 虽然收益更高，
但波动、回撤、换手和费用也更高，不能只按收益自动排名；样本禁止自动排名、自动采用策略或自动创建订单。

本制品只冻结 `REFERENCE_OS_P02` 参考契约。当前 `ResearchRun`/`JobRun`、
`StrategyVersion` 和回测引擎可作为后续映射基础，但本目录不会触发真实回测、调度或组合写入。

校验命令：

```bash
python3 scripts/verify_wealth_os_quant_project_fixture.py
```
