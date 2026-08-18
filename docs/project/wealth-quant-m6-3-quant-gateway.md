# M6.3：扩展 QuantGateway

状态：同步研究计算与只读迁移规划已接入
最后核验：2026-08-18

## 目标

M6.3 把 WealthQuant `0.1.0a1` 中适合进程内短调用的生产适配能力收敛到 WealthOS 唯一
`QuantGateway`。application 层继续只使用 WealthOS 自己的不可变 DTO；只有
`app/infrastructure/wealth_quant` 可以导入 `wealth_quant`，FastAPI、ORM 和第三方引擎对象均不进入
跨工程契约。

## 已接入能力

| 用例 | Gateway 方法 | 平台结果边界 |
| --- | --- | --- |
| 部署预检 | `compatibility` | 同时返回代码能力与 optional dependency 安装状态；二者不再混淆 |
| 组合优化 | `optimize` | 显式选择 `deterministic` 或 `cvxpy`；CVXPY 结果仍经过 WealthQuant 约束复核 |
| 因子风险 | `estimate_factor_risk` | 只返回 exposure、协方差、特异风险、R² 和版本，不暴露 NumPy 对象 |
| 快速筛选 | `screen_vectorbt` | 只返回稳定白名单指标，`promotion_eligible` 永远为 `false` |
| 旧制品盘点 | `plan_legacy_import` | 只生成确定性 identity 映射与 plan hash；结果不回传旧 locator |

`QuantGatewayDependencyError` 单独表达部署缺少可选运行时；普通输入、约束或执行失败收敛为
`QuantGatewayError`，不会把 vendor 异常文本返回到 application/API。

## 未纳入同步 Gateway 的能力

- AKShare/Tushare 拉取、fsspec/S3 写入和 manifest 发布会访问外部系统，必须由受控 Worker 执行；
- native Qlib 训练属于长任务，必须携带固定 DatasetSnapshot、运行身份、超时和制品策略进入隔离
  Worker；
- 本阶段不增加 HTTP 计算端点，不把任意收益序列、旧 locator 或 solver 参数直接暴露给浏览器；
- 不切换旧 reader/writer，不访问生产数据库或对象，不创建 dual-write，也不授权模型自动采用。

这些边界确保 QuantGateway 是应用端口，而不是绕过平台鉴权、审计、配额和任务治理的通用执行
接口。

## 验收

- 兼容 API 同时投影 `capabilities`、`schema_versions` 和 `optional_dependencies`；
- 确定性优化、CVXPY、因子风险、vectorbt 和 legacy plan 与 WealthQuant 直接调用结果等价；
- optional dependency 缺失被分类且 vendor 文本不泄漏；
- 架构测试继续保证 `wealth_quant` 导入只存在于唯一 infrastructure adapter；
- Ruff、strict mypy、定向 pytest 与 WealthOS policy 均通过。

M6.1 仍为 `BLOCKED_NO_TARGET`。M6.3 只补齐平台调用边界，不改变生产切换事实。
