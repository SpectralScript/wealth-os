# WealthOS 产品边界冲突清单

类型：产品边界审计
状态：维护中
最后核验：2026-08-11
权威范围：P00-G02-T01 对当前产品、架构与运维文档中自动交易、券商写入、人工确认、只读导入、模拟和对账口径的逐份审计

本文是 `P00-G02-T01` 的审计制品，只记录当前文档事实、冲突和后续处置，不替代[产品边界](../overview/product-boundaries.md)，也不构成删除历史代码、关闭入口或修改数据库的授权。审计发现的文档冲突由 `P00-G02-T02` 修正，`P00-G02-T03` 已在[遗留外部执行清单](wealth-os-legacy-execution-inventory.md)证明历史运行时可达性；T04 建立扩张门禁，T05 关闭生产装配，T06 以[最终处置清单](wealth-os-legacy-execution-disposition.md)完成数据分类。

## 最终边界判定规则

| 规则 ID | 判定 | 允许/禁止 | 权威证据 |
| --- | --- | --- | --- |
| BND-RULE-001 | WealthOS 不处理券商登录、二次验证或验证码 | 禁止 | [产品边界](../overview/product-boundaries.md#永久非目标) |
| BND-RULE-002 | WealthOS 不调用券商写接口提交、修改或撤销订单 | 禁止 | [产品边界](../overview/product-boundaries.md#永久非目标) |
| BND-RULE-003 | WealthOS 不自动下单、无人值守执行或按 AI 输出交易 | 禁止 | [产品边界](../overview/product-boundaries.md#永久非目标) |
| BND-RULE-004 | 建议、决定和行动清单必须经过人工判断，不能自动转成外部订单 | 禁止绕过人工确认 | [产品边界](../overview/product-boundaries.md#决策与确认) |
| BND-RULE-005 | 系统可以生成并导出供用户在外部手工执行的行动清单 | 允许 | [产品边界](../overview/product-boundaries.md#决策与确认) |
| BND-RULE-006 | 已发生的外部事实可以只读导入、候选匹配、人工确认和对账 | 允许 | [产品边界](../overview/product-boundaries.md#事实和记录边界) |
| BND-RULE-007 | 研究、回测和模拟可以在隔离环境运行，但不能获得券商凭证或外部写能力 | 允许但必须隔离 | [系统架构](../overview/system-architecture.md#研究与量化隔离) |
| BND-RULE-008 | 历史 broker/order/live admission 能力在迁移前只能不可达、不可配置、不可调度 | 受控历史例外 | [系统架构](../overview/system-architecture.md#外部连接) |

“模拟”只表示研究或量化计算，不表示 paper broker 连接；“实时”可以描述行情或数据获取，不表示实时账户连接；`paper`、`live` 等外部来源标签只能作为历史证据字段，不得成为当前执行能力。

## 审计方法与快照

审计范围固定为五份产品/架构权威文档和 `docs/operations/` 当前全部八份 Markdown，共 13 份、1,662 行。逐份通读后，再扫描自动交易、真实交易、券商、broker、order、submission、cancel、live admission、credential、QMT、PTrade、IBKR、Futu、手工、人工、只读、离线、导入、模拟、事实和对账等语义；每个命中按上下文归类，不能仅凭关键词判定冲突。

SHA-256 用于证明本次逐份审计对应的精确文本。任一文件内容变化或 `docs/operations/` 增删 Markdown 后，必须重新审计、更新结论和快照；`scripts/verify_wealth_os_product_boundaries.py` 负责失败关闭。

| 来源 ID | 范围 | 文件 | SHA-256 | 行数 | 结论 | 关联项 |
| --- | --- | --- | --- | ---: | --- | --- |
| BND-SRC-001 | 产品边界 | `docs/overview/product-boundaries.md` | `8066dd954aacd25291c8874838fcf09b9980cbf196ce97ab55aa0c3d371c0b73` | 94 | PASS | 无；明确永久非目标、人工确认、手工导出、只读外部事实和 AI 边界；本次仅把计划引用更新为 2.0 删除与迁移规则，边界语义未变化 |
| BND-SRC-002 | 平台总览 | `docs/overview/wealth-os-platform.md` | `e25a0f78a4bb9fdb004b9fe881a645521151a0f9d3f2928747567a2b74d00cfd` | 64 | PASS | 无；明确不是券商交易终端，账单仅只读导入和人工核验 |
| BND-SRC-003 | 功能架构 | `docs/overview/system-function-architecture.md` | `465525deef0a542090491baca3aa2c32b05397ba07eb9d7d8440bdd111eec5a0` | 98 | PASS | 无；量化不拥有订单，决策不拥有外部订单，生产代码禁止写接口和自动下单 |
| BND-SRC-004 | 系统架构 | `docs/overview/system-architecture.md` | `f3b80124e30a80eb0004fddbe5ccd9e0b6d61a8f068b79b9b4e3254d49e3e44a` | 126 | PASS_WITH_CONTROL | BND-004；正确声明历史代码只能隔离，T03 已证明 IBKR FX 写链条件可达 |
| BND-SRC-005 | 领域模型 | `docs/overview/domain-model.md` | `0ed5475b590addf10daf537b9086b33d17a3bc0737817abfa39c91d79e41ec56` | 120 | PASS | 无；Decision 不生成券商写请求，外部事实仅候选匹配、确认和对账 |
| BND-SRC-006 | 运维导航 | `docs/operations/README.md` | `5bd92d0387dffd57da08e790b4f7544422fb682f057577908ceefda71a925f16` | 43 | PASS | 无；运维范围明确排除券商登录、凭证、写接口和自动下单；旧档案引用已删除 |
| BND-SRC-007 | 备份恢复 | `docs/operations/backup-recovery.md` | `151bbfd43ccdf3fb13971381011f32936c46f501d2d14fbf0520c1fb7af54050` | 116 | PASS | PostgreSQL 不可变 manifest、保护性隔离恢复及对象存储/配置边界保持不变；旧时间点基线引用已删除 |
| BND-SRC-008 | 公司行动 | `docs/operations/corporate-actions.md` | `8dd2ebfd828dc92a350e4f39aee188b485ed543f7816daa8f7169cc11e1e2ba0` | 103 | PASS | 无；只允许手工结果和离线账单，明确禁止实时连接、登录、回报订阅和写接口 |
| BND-SRC-009 | 数据平台 | `docs/operations/data-platform.md` | `a805ecb132f825aab901ae1e565837fb03f810a3e748aaedfa62025ab7c96e35` | 270 | PASS | BND-001、BND-002；永久边界保持不变，旧迁移计划引用已删除 |
| BND-SRC-010 | 部署 | `docs/operations/deployment.md` | `350393c090ccbdc2ab0e48b8516b8dd9f72d38f960789aab3505f1338263e906` | 239 | PASS_WITH_CONTROL | BND-003 已解决；BND-004 已完成运行时审计；旧 Compose 档案引用已删除，当前文件和配置测试成为依据 |
| BND-SRC-011 | 富途离线导入 | `docs/operations/futu-opend-cash-dividends.md` | `925575c97d2a1976e86790ab5cc07c7656d75efb2a012080232159daf785cb23` | 111 | PASS_WITH_CONTROL | BND-007 已解决；BND-008 为受控外部手工导出 |
| BND-SRC-012 | IBKR 离线导入 | `docs/operations/ibkr-flex-corporate-actions.md` | `86eef01e17c37b1210eaadb9ae0315c4f4a327b938ad4a14b1d1d8b6783f2f54` | 175 | PASS_WITH_CONTROL | BND-005、BND-006 已解决；字段运行时行为仍待 T03 证明 |
| BND-SRC-013 | 发布验收 | `docs/operations/release-validation.md` | `51865dcde21a522cc0f82c1ac02e176bfe3c33efdd9710db654048a54024c9f4` | 132 | PASS_WITH_CONTROL | BND-009、BND-010 |

结论代码：`PASS` 表示当前表述一致；`PASS_WITH_CONTROL` 表示表述符合边界但提到仍待代码证明的历史能力；`ACTION_REQUIRED` 表示至少一项当前文档口径需要后续修正。后两类都必须在下表有逐项记录。

## 冲突与处置清单

| 冲突 ID | 来源 ID | 定位 | 分类 | 当前判断 | 处置 | 后续任务 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| BND-001 | BND-SRC-009 | `docs/operations/data-platform.md:40`、`:41` | DIRECT_CONFLICT | T01 发现条件式“真实交易授权”违反永久边界；T02 已改为永久不提供券商写接口或自动下单，并限定 production 数据用途 | 保留当前永久边界表述；若后续出现可授权启用真实交易的文字，边界校验必须失败 | P00-G02-T02 | RESOLVED |
| BND-002 | BND-SRC-009 | `docs/operations/data-platform.md:227`、`:229`、`:259`、`:260` | AMBIGUOUS_CURRENT_TERM | T02 已把“交易使用 production Release/交易阻断”改为人工决策、组合/风险计算和外部事实核验的数据质量准入，并明确不授予外部执行能力 | 后续数据平台文档统一使用“生产级数据准入”，不得恢复自动交易消费者语义 | P00-G02-T02 | RESOLVED |
| BND-003 | BND-SRC-010 | `docs/operations/deployment.md:53`、`:62` | AMBIGUOUS_CURRENT_TERM | T02 已把策略健康 `blocked` 定义为暂停研究采用和人工决策输入资格；历史 live admission 仅标为待审计迁移数据 | T03/T05 核验并关闭仍可能写入历史 live admission 的代码路径，文档不再把它描述为产品能力 | P00-G02-T02、P00-G02-T03、P00-G02-T05 | RESOLVED |
| BND-004 | BND-SRC-004、BND-SRC-010 | `docs/overview/system-architecture.md:89`、`docs/operations/deployment.md:34`、`:39`、`:68` | HISTORICAL_RUNTIME_EXPOSURE | T05 已移除 brokers/真实 FX/转单公开 route、broker Celery registry、Compose 服务、IBKR target、公开配置和 Web 写入口；T06 已将 26 张遗留表归入最终四类处置 | T04 门禁持续阻止重装配；后续只可按最终处置清单迁移，物理销毁必须单独授权 | P00-G02-T04、P00-G02-T05、P00-G02-T06 | RESOLVED |
| BND-005 | BND-SRC-012 | `docs/operations/ibkr-flex-corporate-actions.md:73`、`:76` | AMBIGUOUS_CURRENT_TERM | T02 已明确“设置 → 交易接入”只是当前遗留页面，不代表券商连接，并登记数据导入/组合外部事实的目标去向 | P01/P02 迁移真实页面前保留“当前遗留路径 + 最终去向”双重说明，不伪造已上线入口 | P00-G02-T02、P01-G01-T02、P02-G02 | RESOLVED |
| BND-006 | BND-SRC-012 | `docs/operations/ibkr-flex-corporate-actions.md:80`、`:82`、`:99`、`:110` | AMBIGUOUS_SOURCE_LABEL | T02 已明确 `historical_import/paper/live` 只描述离线文件来源证据，不能选择 connector、凭证、路由、调度或下单模式 | T03 继续证明字段实际调用图符合文档；若不符合则按运行时代码问题处置，不重新放宽文档边界 | P00-G02-T02、P00-G02-T03、P02-G02 | RESOLVED |
| BND-007 | BND-SRC-011 | `docs/operations/futu-opend-cash-dividends.md:67`、`:76` | AMBIGUOUS_CURRENT_TERM | T02 已把“设置 → 交易接入 → 导入券商账单”标为遗留页面，明确只接收离线文件且不配置 OpenD、凭证、账户同步或订单动作 | P01/P02 完成入口迁移前保留遗留说明，之后按 URL 迁移清单退役旧入口 | P00-G02-T02、P01-G01-T02、P02-G02 | RESOLVED |
| BND-008 | BND-SRC-011 | `docs/operations/futu-opend-cash-dividends.md:37`、`:40` | ALLOWED_EXTERNAL_MANUAL | 示例在 WealthOS 外部由用户手工连接 OpenD 并导出 CSV；上下文已明确不构成系统实时接入或写入支持，符合 BND-RULE-006 | 保留外部手工导出边界；T03 证明该 SDK、地址和凭证不会进入 WealthOS 运行时 | P00-G02-T03 | CONTROLLED |
| BND-009 | BND-SRC-013 | `docs/operations/release-validation.md:44` | HISTORICAL_EVIDENCE | 迁移测试列出订单、成交、券商事件、凭证和实盘准入字段，是历史 schema 恢复证据，不是当前产品能力承诺 | 保留迁移证据，但 T03/T06 必须把运行入口与只读历史数据分开，并为最终退役提供数据处置清单 | P00-G02-T03、P00-G02-T06 | CONTROLLED |
| BND-010 | BND-SRC-013 | `docs/operations/release-validation.md:19`、`:20`、`:25` | CONSISTENT_GUARD | 发布检查明确要求无 broker connector、写接口、live admission、自动调度，且决定不能创建 order/submission/cancel；T04 已固化为代码架构门禁 | 保留发布阻断和执行边界门禁；T05 只允许当前代码中的冻结 surface 减少，不得扩张 | P00-G02-T04、P00-G02-T05 | CONTROLLED |

分类含义：

- `DIRECT_CONFLICT`：当前权威文本直接允许永久非目标，必须由 T02 修正。
- `AMBIGUOUS_CURRENT_TERM`：文本可能准确描述遗留实现，但未区分当前产品边界和迁移目标。
- `AMBIGUOUS_SOURCE_LABEL`：字段只应保存外部历史证据，却复用了执行环境名称。
- `HISTORICAL_RUNTIME_EXPOSURE`：历史能力仍存在于当前运行资产，必须用代码和部署证据证明不可达。
- `HISTORICAL_EVIDENCE`：仅用于迁移、恢复或审计的历史事实，不得指导新运行拓扑。
- `ALLOWED_EXTERNAL_MANUAL`：由用户在 WealthOS 外部手工完成的导出，系统只接收离线文件。
- `CONSISTENT_GUARD`：与最终边界一致的发布或架构阻断。

清单累计记录 1 项直接冲突、5 项歧义口径、1 项历史运行暴露和 3 项受控例外/门禁。P00-G02 完成后，BND-001..007 均为 `RESOLVED`，不存在仍为 `OPEN` 的直接冲突、文档歧义或生产运行暴露；BND-008..010 为持续有效的 `CONTROLLED` 外部手工/历史证据/发布门禁。

## T01 验收与交接

- 已逐份覆盖要求的产品边界、平台总览、功能架构、系统架构、领域模型和全部当前运维 Markdown，没有以关键词扫描替代通读。
- 每项冲突均有来源文件、行号、分类、边界判断、处置、稳定任务 ID 和状态；合法的模拟、手工导出、只读导入、人工确认与对账没有被误判为自动交易。
- 本切片未修改上述 13 份被审计文档，避免把 T01 审计与 T02 口径修正混成同一证据；也未删除、关闭或重构任何历史运行代码。
- 旧检查点曾把 T02 视为已完成，但本次审计发现 BND-001..003、005..007 后重新打开；本段保留该审计决策历史，实际处置结果见下节。

## T02 修正验收与交接

- BND-001..003、005..007 已逐项修正并标记 `RESOLVED`；数据平台、部署、IBKR 和富途手册不再把真实交易、交易准入、遗留页面或来源标签表述为当前产品能力。
- 13 份审计来源已重新逐份复核并刷新 SHA-256/行数。最终边界仍允许隔离模拟、外部手工导出、只读历史事实导入、人工确认和对账。
- BND-004 的历史结论是 Broker Worker/Scheduler 与完整 IBKR FX 写链曾条件可达；T04 门禁、T05 默认关闭和 T06 最终分类现已全部完成，因此当前状态为 `RESOLVED`。
- T01/T02 未修改业务代码、Compose、路由或数据库；T03 建立审计清单，T04 建立失败关闭门禁，T05 关闭默认运行入口，T06 完成数据分类且未删除历史数据。

## T03 代码审计验收与交接

- [遗留外部执行清单](wealth-os-legacy-execution-inventory.md)以 25 条调用路径区分真实 IBKR FX 写、默认未装配的股票 adapter、QMT/PTrade unavailable 壳、模拟路径和离线 IBKR/Futu 文件解析。
- BND-004 的问题已从“待判断是否可达”收敛为“已证明条件可达、待禁止和关闭”；它仍为 `OPEN`，因为 T03 没有越界修改生产装配。
- 当前工作区未发现已配置 endpoint/token，但 Docker daemon 不可用，目标环境容器、secret 和 active/unknown FX submission 必须在 T05 前只读核验。

## T04 架构门禁验收与交接

- [执行边界 allowlist](wealth-os-execution-boundary-allowlist.json)将 12 类 138 个当前 surface 精确归为冻结遗留、离线事实、模拟、只读和内部决策；冻结项只能减少，新增或重新启用会失败。
- `scripts/verify_wealth_os_execution_boundaries.py` 已进入统一 verify；17 项定向测试覆盖受控未登记注入及 route、HTTP write、Celery registry、Compose profile 和 Web mutation 语义扫描。
- BND-004 仍为 `OPEN`，因为既有 UI/API/Worker/Scheduler/Compose/config 尚未关闭；T05 必须先只读核验运行容器、endpoint/token 和 active/unknown submission，再执行默认关闭。

校验命令：

```bash
python3 scripts/verify_wealth_os_product_boundaries.py
./scripts/wealth-os test verify
```
