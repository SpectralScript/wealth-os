# M6.5：旧内部实现与数据清理

状态：development-only 绿地清理完成，0 阻断
最后核验：2026-08-18

## 结论

项目所有者已确认 WealthOS 从未部署 staging/production，当前只有 development。因此不存在需要盘点、
迁移、停写、备份或删除的生产数据库与对象；M6.1 以内容寻址的
`WQM-DEC-GREENFIELD-001` 记录为 `NOT_APPLICABLE_GREENFIELD`。该结论只适用于首次非开发部署之前。

M6.5 对原十组目标重新做了所有权审计。原清单把活跃的 Web 平台 API/ORM/业务编排、审计投影、
Alembic 历史、开发数据库和数据资产前缀误列为删除候选，这与 WealthOS/WealthQuant 边界冲突。修正后：

- 旧 `apps/api/wealth_os` 与 `packages/wealth_quant_data` 公共 Python 表面保持 `retired`；
- 其余九组均为 WealthOS 平台能力、开发事实或恢复历史，明确 `KEEP`；
- 没有 production 数据清理动作，没有数据库/对象写入，也没有待授权删除目标；
- 退役计划为 `COMPLETE`，汇总为 1 retired、9 retained、0 blocked、0 ready。

## 保留边界

| 目标组 | 处置 | 边界理由 |
| --- | --- | --- |
| 旧可导入 WealthOS/数据 client | `retired` | 已由独立 WealthQuant 包和唯一 QuantGateway 取代 |
| 组合优化与风险模块 | `KEEP` | 当前是平台契约映射、业务风险语义、兼容基线与回滚锚点；不能按目录视为纯量化内核 |
| Backtest/Research 平台事实 | `KEEP` | 历史运行、人工采用、API 投影和平台持久化继续保留；旧计算目录、Sandbox 与 writer 已由 M6.11 退役 |
| data domain/application/infrastructure | `KEEP` | 属于 Web 数据目录、权限、编排、审计、Worker 和存储 adapter；L1—L4 算法核心仍由 WealthQuant 提供 |
| Backtest/Research/Strategy/Optimization ORM | `KEEP` | 是 WealthOS 平台运行、人工决策和审计投影，不是 WealthQuant 本地计算状态 |
| Alembic migration history | `KEEP` | 永久恢复历史，不因表或能力演进而删除 |
| `data_platform.*` 与量化技术表 | `KEEP` | 当前仅有 development 数据；表是平台投影，不能按名称推断为废弃数据 |
| 数据/研究对象前缀 | `KEEP` | 是内容寻址数据资产和制品位置，不是孤儿清单 |
| `apps/api/wealth_quant.db` | `KEEP` | development 数据库，未收到精确删除授权 |

`KEEP` 不允许 WealthOS 重新实现通用量化库。独立数据获取、L1—L4、模型、回测、组合和风险计算继续归
WealthQuant；WealthOS 只保留 Web 用例编排、权限、持久化投影、任务、审计和 QuantGateway 映射。
M6.5 是所有权重审时点记录；旧 Python 研究与回测执行链的最终处置以
[M6.11 收口记录](wealth-quant-m6-11-python-research-backtest-retirement.md)为准。

## 已实施门禁

- [机器清单](wealth-quant-m6-5-retirement-manifest.json)与
  [JSON Schema](schemas/wealth-quant-retirement-manifest-v1.schema.json)冻结十组处置；
- `quant_retirement.py` 同时支持真实 production `COMPLETE` 与受限的
  `NOT_APPLICABLE_GREENFIELD`，后者必须绑定绿地决策 SHA-256；
- `python -m app.cli.wealth_quant_retirement plan --json` 当前退出码为 0、状态为 `COMPLETE`，但仍不提供
  `apply/delete`；
- CI 固定 1/9/0/0 分布，禁止重新出现宽泛 `delete_after_cutover`，禁止将迁移历史、开发数据库或对象
  前缀变为隐式删除目标；
- `NOT_APPLICABLE_GREENFIELD` 只能用于 development；staging/production 配置会 fail closed。

## 首次非开发部署

一旦准备 staging 或 production，绿地豁免立即失效。必须重新执行 M6.1、把状态改为
`BLOCKED_NO_TARGET` 或真实报告的 `COMPLETE`，并为任何新产生的精确孤儿目标建立独立清单、备份回读、
保留期和删除授权。不得沿用本轮“没有生产数据”的结论。
