# M6.18A：拆除 12 个旧 ORM 消费者

状态：`COMPLETE`
日期：2026-08-19
适用工程：WealthOS

## 结论

WealthOS 的 12 个外围量化数据消费者已经停止读取旧 DataAsset、DataContract、
Snapshot、Release、QualityIssue 与 SourceSelectionPolicy ORM，也不再调用旧
consumer query port。平台业务事实仍留在 WealthOS；L1—L4、PIT、manifest、质量状态、
来源选择和量化派生数据只由 WealthQuant 持有。

新的读取链为：

```text
业务服务 -> application QuantGateway protocol
         -> infrastructure WealthQuantGateway
         -> runtime/contracts/<asset_key>.json
         -> canonical + quality pass manifest catalog
         -> bounded partition read
```

契约文件是 WealthQuant Snapshot 的 DataContract 原文，随 WealthQuant runtime 部署，
不写入 WealthOS 数据库。契约缺失、hash 不匹配、无 canonical、质量未通过、分区不覆盖、
返回未请求证券或 Snapshot 在冻结后变化，均失败关闭。

## 12 个消费者的处置

| 消费面 | 处置 |
| --- | --- |
| market_state_data | 交易日历与停复牌改读 WealthQuant canonical Snapshot |
| performance_data | 复用 WealthQuant 风险数据引用，不再二次查询 Snapshot ORM |
| research_data | 研究日线、复权和公司行动改读 WealthQuant |
| research_data_context | 只读 WealthOS 业务质量审计，不查量化质量 ORM |
| risk_data | 日线、复权、公司行动改为 catalog + 有界分区读取 |
| trading_data | 复用 WealthQuant 风险数据引用，不再二次查询 Snapshot ORM |
| data_platform_quality | 平台业务阻断事件迁到通用 AuditLog；量化质量仍归 WealthQuant |
| data_platform_sources | 只投影 WealthQuant 唯一权威，不复制来源策略 ORM |
| factor_exposures | 派生特征改读 WealthQuant canonical Snapshot |
| fx_rates | FX 点时数据改读 WealthQuant canonical Snapshot |
| market | 新鲜度中的平台业务问题改读 AuditLog |
| orders | 质量门禁改读 AuditLog；严格 Snapshot 校验反查 WealthQuant catalog |

## 保留的安全语义

- 交易、风险、绩效、再平衡与 FX 缺数据时继续阻断，不使用默认行情或静默回退；
- Snapshot 必须是 `canonical` 且质量为 `pass`，manifest hash 必须一致；
- 有效时间、known-at 和最大行数仍在 WealthQuant 有界读取中执行；
- 日线重复证券交易日、未请求证券、过期 FX、缺失因子继续报错；
- WealthOS 的订单、组合、账本、公司行动应用和人工审批仍是平台业务事实。

## 门禁与后续

`scripts/verify_wealth_os_m6_18a_old_orm_consumers.py` 精确扫描 12 个文件，并验证
QuantGateway canonical 读取契约和 adapter 的 catalog、质量与有界读取约束。

M6.18A 只拆消费者，不删除底层旧 L1—L4 ORM、repository、migration 与历史表。
这些物理对象属于后续 M6.18B/C；在其完成前不得把 M6.18 整体标记为完成。
