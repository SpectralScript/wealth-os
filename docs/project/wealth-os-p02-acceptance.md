# OS-P02 数据与研究输入工作台验收

**OS-P02 的 S01 至 S06 均通过现有范围的开发验收。** 真实修订闭环使用同源的复权因子前后版本。下一轮为 **OS-P03-S01 因子目录与详情**。

开发验收使用相邻 `wealth-quant` 的 editable 源码，版本 `0.2.0`，commit `5bb0d25a77b575b91a6316d698c1b6b94fd97293`。源码摘要为 `d7c6d2268087248d9a74420c8ee04d8d52c4adc1682052837debac0131748f05`。API、唯一 QuantGateway 和平台 Worker 复用同一源码环境。生产发布依赖按发布轮次验收。

## 六轮验收证据

| 轮次 | 验收结果 |
| --- | --- |
| S01 来源与能力目录 | 真实来源能力、配置、依赖、执行准入及健康状态分别显示，按权限提供动作。[来源目录证据](wealth-os-source-capability-catalog-evidence.json) |
| S02 固定数据浏览 | 使用授权 DataVersion 浏览精确版本、血缘和有界结果，覆盖越权及资源预算拒绝。[固定浏览证据](wealth-os-fixed-data-browser-evidence.json) |
| S03 数据准备任务 | 用现有 Worker 重放有限归档，发布精确版本及授权引用，保留失败和恢复入口。[准备任务证据](wealth-os-data-preparation-evidence.json) |
| S04 输入配置与冻结 | 从公共股票池、特征和标签定义选择后冻结，在原 Worker 构建、保存、读取和恢复同一 Dataset。[固定输入证据](wealth-os-fixed-dataset-completion-evidence.json) |
| S05 就绪、质量与血缘 | 冻结公共质量策略，展示逐项质量和精确血缘，调用真实 `dataset.check`，历史策略不满足时按规则阻断。[就绪证据](wealth-os-input-readiness-completion-evidence.json) |
| S06 真实数据闭环 | 原日行情 A/B 已验证正常和失败恢复链路。本次使用真实复权因子修订覆盖精确绑定、Dataset、就绪和恢复。[原日行情闭环](wealth-os-real-data-closure.md) [本次机器证据](wealth-os-p02-acceptance-evidence.json) |

开工时复核了前序七份机器记录的 405 项制品，全部匹配。前序 000001.SZ 的日行情三次同值观察保留其原验收用途。[前序核对](evidence/os-p02-exit/prerequisites.json) [日行情补验](wealth-os-real-correction-recheck.md)

## 真实修订样本

同一 TuShare `adj_factor` 接口对 `000697.SZ` 的 2026-09-14 至 09-17 四个交易日先后返回复权因子 `3.8576` 与 `3.8896`。早晚捕获分别保存于 2026-09-19 与 2026-09-25（北京时间）。本次选择已经准入的复权因子作为修订对象。日行情、每日指标和交易日历使用同一组固定依赖。每日原始值、捕获身份、获取时间和标准计划均可追溯。[真实观测](evidence/os-p02-exit/real-observation.json)

使用 WealthQuant 公共读取校验原采集清单、分页尾页、原始版本和快照，只提取该证券四日的记录。通过公开归档 writer 保存范围子集，在配方中保留原始版本及观测时间，以公开 RawReadPlan 和 Query 重放。此次使用已有 TuShare 档案，准备和 Dataset Worker 均按既有离线执行规则运行。

| 固定身份 | A | B |
| --- | --- | --- |
| 日行情版本 | `sha256:b35278cb0b52…` | `sha256:b35278cb0b52…` |
| 标准复权版本 | `sha256:53e1701dec56…` | `sha256:029a8dd430d9…` |
| 研究输入 | explicit 股票池、同一三日选择、`book_to_price` 和 `total_return_1d` | 同范围、同定义，显式选择后期复权版 |

主行情相同、依赖修订时，输入下拉把短授权引用与主行情版本同时显示，用户可区分 A/B。公共版本和完整哈希见[运行及归档记录](evidence/os-p02-exit/verified-chain.json)。

## 真实运行与页面核验

- 公共 Query 与唯一 Gateway 回读的四日复权值和查询身份一致，两个授权引用的日行情 Query 与 HTTP 结果一致。实际 Worker 使用 A、B 的精确复权版本构建两个配置及 Dataset。各 Dataset 的三行输入、公共就绪检查和 HTTP 逐项投影一致。固定 Linux arm64 镜像内用 Python 3.12.13 直接调用公开 `datasets.create/select`，两个 Dataset ID 均与对应 Worker 一致。宿主 Python 3.12.11 回放的三行数值一致，Dataset 身份包含 Python 版本。[公共调用与 Worker 对照](evidence/os-p02-exit/verified-chain.json) [同镜像对照](evidence/os-p02-exit/same-environment-direct.json)
- 按已授权方式用 Playwright 驱动本机无头 Chrome 157.0.8103.79。在标准数据页 `/data/assets?item=cn_a_daily_bars&feature=inputs` 回读旧 A，显式选择 B，冻结新配置并构建 Dataset，用 Enter 提交 B 的输入验证。页面显示各自准确的复权依赖。1440×900 与 390×844 均能完整读取并选中两个授权引用。移动页没有页面级横向溢出，表格可局部滚动。[桌面选择](evidence/os-p02-exit/desktop-choice.png) [移动选择](evidence/os-p02-exit/mobile-choice.png) [旧依赖](evidence/os-p02-exit/dependency-a.png) [新依赖](evidence/os-p02-exit/dependency-b.png)
- 将 A 的准备归档临时移出隔离环境后，页面以 HTTP 409 撤销就绪结论。原 Worker 的新准备任务报告 `data_archive_missing`，未产生结果引用，B 继续可用。恢复原归档后重新检查成功，旧 A 的配置、Dataset、技术文件字节和既有终态保持原身份。另一账号访问两条私有配置均被拒绝。浏览器无意外错误。[恢复断言](evidence/os-p02-exit/recovery.json) [浏览器记录](evidence/os-p02-exit/browser-report.json)
- 本轮跑通 28 项定向 API 测试、256 项 Web 测试、Web lint 和类型检查。消费清单、实现清单、差异检查通过。404 份受管数据和 Dataset 文件已校验归档到本机忽略目录。独立验收服务和凭据已回收。[API 定向测试](evidence/os-p02-exit/api-tests.xml) [Web 全量测试](evidence/os-p02-exit/web-full.log.txt) [验收回收](evidence/os-p02-exit/headless-cleanup.json)

## 阶段边界

验收范围为源码开发环境、TuShare 有限离线准备和 explicit 固定输入。完整 PIT、全市场、research/deployable 的额外依赖、在线平台采集及非开发发布保留独立准入。因子评估消费固定输入的桥接 `INPUT-G03` 归 OS-P03-S02。
