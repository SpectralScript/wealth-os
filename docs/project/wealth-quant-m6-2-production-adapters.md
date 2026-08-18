# M6.2：WealthQuant 生产适配能力

状态：代码、独立 wheel 与本地 optional runtime 已完成；production/staging 证据待目标与凭据
最后核验：2026-08-15

## 已接入版本

- WealthQuant：`0.1.0a1`
- 公共 API：`wealth-quant.public/v1`
- wheel：`apps/api/vendor/wealth_quant-0.1.0a1-py3-none-any.whl`
- SHA-256：`6ec7d15262fe3ec37c4c6b00367b41577db5fa799c3eca88f64bc7d4ea629244`

WealthOS 仍只通过唯一 `app/infrastructure/wealth_quant/gateway.py` 导入 WealthQuant。M6.2 没有把
AKShare、Tushare、fsspec、Qlib、vectorbt、CVXPY 或旧制品类型泄漏到 application/API DTO。

## 新增能力

| 域 | WealthQuant 能力 | WealthOS 当前处理 |
| --- | --- | --- |
| 来源 | AKShare/Tushare 延迟加载、有限重试/限速、Schema/secret 门禁 | 旧来源 writer 保持唯一；待批准 endpoint shadow read |
| 对象 | fsspec 内容寻址、S3 条件 manifest、本地多进程锁 | 旧对象前缀不复制、不清理；待 staging 故障注入 |
| 研究/回测 | native Qlib 安全结果、vectorbt 白名单指标 | 旧 Qlib/vectorbt 流程不切换；待逐引擎 diff |
| 风险/组合 | NumPy 线性因子风险、CVXPY 最小方差 | 现有 Gateway 继续使用确定性基线；待旧实现容差报告后逐用例切换 |
| 兼容 | 旧 Run/Backtest/Artifact identity 只读迁移 plan | 等 M6.1 实存盘点后生成 production plan；当前不访问旧库、不复制对象 |

`doctor --json` 的 `capabilities` 表示当前 wheel 含该代码能力；`optional_dependencies` 表示部署环境
是否安装相应第三方运行时。两者必须分别判断，不能因 capability 存在就假定生产依赖、权限或数据
已经可用。

## 仍然阻断

- M6.1 production 盘点仍为 `BLOCKED_NO_TARGET`；没有真实表/对象/identity 分布。
- 尚未验证 production AKShare/Tushare 权限、限流配额、许可范围和 Schema。
- 尚未使用真实 S3 workload identity 做并发、超时、部分失败和恢复演练。
- 尚未完成旧 reader 与 WQ adapter 的业务窗口 shadow diff。
- 尚未停任何旧 writer、复制/删除任何生产对象，亦未改变数据库 owner。

所以 M6.2 解除的是“缺少生产 adapter 代码”的阻断，不解除任何生产 cutover 或清理授权。
