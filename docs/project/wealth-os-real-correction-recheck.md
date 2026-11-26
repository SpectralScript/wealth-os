# OS-P02-S06 真实更正补验

2026-11-23 复查了 `000001.SZ` 在 `[2026-09-01, 2026-10-01)` 的固定日行情。TuShare 的第三次真实观察 C 与前两次的 21 行原始记录一致。更早的逐日归档也覆盖全部 21 个交易日，已查报价和成交字段一致。S06 与 P02 仍部分完成，阻断项为一份可从公共契约重放的真实数值更正。[补验机器记录](wealth-os-real-correction-recheck-evidence.json)

## 本次实证

| 验证项 | 结果 |
| --- | --- |
| 相邻 editable 源码与前置证据 | WealthQuant 0.2.0，commit `5bb0d25a77b575b91a6316d698c1b6b94fd97293`，源码摘要、依赖锁和环境身份与上次一致。复核 27 项证据和 229 个归档文件。历史 wheel 仅核对哈希。[本地核对](evidence/os-p02-s06-correction-recheck/local-check.json) |
| 公共库存量固定版本 | 在 WealthOS 验收区、WealthQuant 数据仓库和上次刷新副本内核对重叠标准日行情。28 个候选位置经公共 Query 成功回读，均未发现重合行字段变化。精确的同样本 RawReadPlan 仅找到 A 和 B。[版本检查](evidence/os-p02-s06-correction-recheck/local-check.json) |
| 更早的逐日 TuShare 原始归档 | 校验 WealthQuant 档案中逐日采集清单、分页、原始版本和快照。22 条观测覆盖 21 个交易日，其中 9 月 30 日有两次早期捕获。对照 A 的 11 个原始字段，差异为 0。 [逐日对照](evidence/os-p02-s06-correction-recheck/intake-check.json) |
| 同请求刷新 C | 通过现有凭据单次调用公开 `Workspace.raw.prepare/publish`，取得新计划 `sha256:da1bab2bb4d6…` 和新标准版本 `sha256:701c059eefa2…`。A/B/C 的原表逐键比较相等，A/B 原归档的 229 个文件哈希保持一致。C 存入本机验收归档，并复验 54 个文件及公共回读。[刷新回执](evidence/os-p02-s06-correction-recheck/real-observation.json) [归档回读](evidence/os-p02-s06-correction-recheck/verified-refresh.json) |

TuShare 的未复权日行情与复权数据有各自口径。WealthQuant 研究记录中的复权因子精度变化涉及其他日期与数据类型，无法作为此次日行情更正的输入。[TuShare 日行情字段](https://tushare.pro/document/2?doc_id=27) [TuShare 复权口径](https://tushare.pro/document/2?doc_id=146)

使用同一源码运行现有的固定 A 与后续 B 版本隔离回归，1 项通过。该用例使用合成差异，覆盖公共 Query 和 Dataset 请求、A 回读与恢复选择。旧 A/B 无头 Chrome、Worker 保存、就绪和故障恢复的证据仍可从原验收页查看。C 保留在采集验收归档，真实更版的 Worker 与 Chrome 路径需等样本具备后执行。[定向回归](evidence/os-p02-s06-correction-recheck/contract.xml) [原 A/B 闭环](wealth-os-real-data-closure.md)

## 恢复条件

由来源或资料提供方交付同一已授权小范围、同口径的早晚真实观察，至少一项日行情字段可通过公共 RawReadPlan、DataVersion 和 Query 重放出实际差异。如果原范围内无法取得更正，可以由用户明确授权改用另一个已有实际更正证据的小样本。取得后复用唯一 Gateway、原 Worker 和无头 Chrome，验证显式选中更正版、创建并验证固定 Dataset、保留原引用及终态、缺档失败和原样恢复。通过后关闭 S06 与 P02，进入 OS-P03-S01。
