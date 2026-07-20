# GICS 授权分类导入

类型：数据契约
状态：维护中
最后核验：2026-07-19
权威范围：GICS 授权来源、文件契约、point-in-time 语义、质量门禁与运行流程

## 目标与边界

WealthQuant 只把 S&P Global 正式授权的 GICS Direct / GICS History 交付接入为
`global_gics_classifications`。公开行业数据、名称相似匹配或第三方推断不能标记为
`GICS`。GICS 是授权分类体系；使用者必须自行确保订阅、内部使用和再分发范围符合合同。

系统不长期保存原始授权 CSV。每个导入批次只保留：

- 来源包、分类版本、授权参考、交付文件名与 SHA-256；
- 数据包日期、实际收到时间、行数、证券解析数和写入/复用数；
- 最多 100 个阻断质量发现；
- 标准化的四级 `InstrumentClassification` 和不可变审计日志。

这不是供应商下载器。文件获取、SFTP/cloud delivery 落地与供应商账号仍在授权边界外完成；
系统负责接收已获授权的交付、校验、标准化和投资工作流消费。

## 首次配置

1. 打开“数据 → 数据源管理 → S&P Global GICS”。
2. 填写 `license_reference`。应使用合同号、订阅号或供应商交付单参考；不要填写账号密码。
3. 可填写 `delivery_channel`，例如 `manual_export`、`SFTP` 或 `cloud_delivery`。
4. 保存并测试。`OK` 表示本地授权配置完整、受控导入器可用，不代表系统已登录或探测
   S&P Global 网络服务。

生产使用前还应在外部 secret manager、文件落地区和访问控制中落实供应商合同要求。不要把
授权原始文件提交到 Git、对象存储公共桶、日志、issue 或聊天记录。

## CSV 契约

编码使用 UTF-8，可带 BOM；表头会去除首尾空白，重复表头整批拒绝。单文件最多 10 MiB、
5,000 行。

必填列：

| 列 | 约束 |
| --- | --- |
| `identifier_type` | `instrument_id`、`ticker`、`isin`、`cusip`、`sedol` 或 `figi` |
| `identifier_value` | 已存在的永久证券标识值 |
| `gics_code` | 8 位数字 sub-industry code |
| `sector_name` | 一级 Sector 名称 |
| `industry_group_name` | 二级 Industry Group 名称 |
| `industry_name` | 三级 Industry 名称 |
| `sub_industry_name` | 四级 Sub-Industry 名称 |
| `source_record_id` | 供应商交付内稳定、可追溯的记录 ID |

可选列：

| 列 | 约束 |
| --- | --- |
| `market_code` | `identifier_type=ticker` 时必填，防止跨市场猜测 |
| `effective_from` | ISO `YYYY-MM-DD`；GICS History 必填，Direct 缺省为批次 `as_of` |
| `effective_to` | ISO `YYYY-MM-DD`，不得早于 `effective_from` |

示例仅说明内部契约，不代表真实 GICS 分类：

```csv
identifier_type,identifier_value,market_code,gics_code,sector_name,industry_group_name,industry_name,sub_industry_name,effective_from,effective_to,source_record_id
ticker,ACME,US,10102030,示例一级,示例二级,示例三级,示例四级,2025-01-01,,example-row-001
```

证券解析不做名称匹配或模糊匹配：

- `instrument_id` 直接解析内部永久证券 ID；
- `ticker` 必须与 `market_code` 共同唯一；
- 标准标识按其有效区间和批次实际收到时间解析；零个或多个匹配均整批拒绝。

## 请求与幂等

`POST /api/v1/data/gics/imports` 请求字段：

- `source_package`：`gics_direct` 或 `gics_history`；
- `scheme_version`：`YYYY-MM`，来自交付说明，不从当前日期推断；
- `source_reference`：必须与 provider 配置完全一致；
- `source_file_name`、`as_of`、带时区的 `delivery_at`；
- `license_attested=true`；
- `csv_content`：原始 UTF-8 文本，只在请求事务内解析。

相同 `source_package + scheme_version + file_hash` 重复提交返回原批次，不重复写入。
`GET /api/v1/data/gics/imports` 只返回摘要，不返回 `csv_content`。

## point-in-time 与分类版本

每个 8 位代码展开为四条记录：

- level 1：前 2 位加六个 `0`；
- level 2：前 4 位加四个 `0`；
- level 3：前 6 位加两个 `0`；
- level 4：完整 8 位。

`valid_from/valid_to` 表示分类业务生效区间，`known_at=delivery_at` 表示系统实际获知时间，
`ingested_at` 表示写入时间。历史回测或目标组合只能选择：

```text
valid_from <= decision_date <= valid_to（或 valid_to 为空）
known_at <= decision_cutoff
```

因此，2026 年收到的 2024 年历史分类不会回填成 2024 年当时已经知道。后续文件可形成新的
知识版本；消费者按决策截止时间选择当时最新可知版本。

## 整批质量门禁

以下情况会返回 `status=rejected`，且不写入任何分类：

- 缺少/重复表头、空文件、超出行数；
- 非法标识类型、ticker 缺市场、证券无法唯一解析；
- 非 8 位代码、四级名称或来源记录 ID 缺失；
- 日期格式错误、History 缺生效日期、结束早于开始；
- 同一证券在同一交付中的有效区间重叠。

整批拒绝是质量结论，不是部分成功。修复文件或主数据后，以新文件重新导入；不要直接修改
数据库分类记录。批次、文件哈希和 finding 用于审计与供应商问题反馈。

## 日常投资工作流

- 数据管理员：收到授权交付后先核对版本、文件名、`as_of` 和收到时间，再导入。
- 研究：因子、行业中性和回测使用 `GICS` 时检查分类覆盖率与知识截止时间。
- 风控：风险预算选择 `GICS` 后，缺少目标日正式分类会失败关闭，不回退到公开近似分类。
- 交易：目标组合冻结使用过的 `industry_classification_record_id`，后续供应商修订不改变已审目标。
- 复盘：绩效/风险归因使用冻结或当时可知分类，分类版本变更应作为数据变更解释，而不是改写历史。

正式导入后，至少抽查跨市场永久标识解析、有效期边界、四级名称和目标组合行业暴露；上线首批
数据还应保留供应商交付单与本系统批次哈希的外部对应记录。

## 相关实现

- 模型：`gics_classification_imports`、`instrument_classifications`
- Provider：`sp_global_gics`
- 数据项：`global_gics_classifications`
- API：`GET/POST /api/v1/data/gics/imports`
- 前端：`/data/sources?provider=sp_global_gics` 对应的数据源工作台

分类体系结构或供应商交付可能变化。代码不得根据咨询草案硬编码尚未生效的体系调整；新版本应
以正式交付说明和实际授权文件为准。

## 外部权威依据

- [S&P Dow Jones Indices：GICS 官方入口](https://www.spglobal.com/spdji/en/landing/topic/gics/)
- [S&P Global Marketplace：GICS Dataset](https://www.marketplace.spglobal.com/en/datasets/gics-%2890%29)
- [MSCI：GICS Methodology（2025-02）](https://www.msci.com/indexes/documents/methodology/1_MSCI_Global_Industry_Classification_Standard_GICS_Methodology_20250220.pdf)
- [S&P DJI / MSCI：2026 年潜在变更咨询](https://press.spglobal.com/2026-07-17-S-P-DOW-JONES-INDICES-AND-MSCI-ANNOUNCE-CONSULTATION-ON-POTENTIAL-CHANGES-TO-THE-GLOBAL-INDUSTRY-CLASSIFICATION-STANDARD-GICS-R)

Marketplace 描述用于确认 Direct / History 的授权、历史和 point-in-time 交付能力；方法论用于
确认四级、8 位层级语义。咨询文件只用于变更监测，不作为现行生产分类代码。
