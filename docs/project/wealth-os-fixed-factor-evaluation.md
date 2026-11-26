# OS-P03-S02 固定因子评估

WealthOS 开发环境使用相邻 `wealth-quant` 的 editable 源码。实施前校验了 S01 的 14 项证据、P02 的 38 项证据及 404 个真实更正归档文件。WealthOS 开始于 `feat/wealth-quant-integration` 的 `79efe801a41ed778827ab2c166af87fbd868676e`，已有 492 项工作树变更。

| 开发身份 | 实际值 |
| --- | --- |
| WealthQuant 版本 | `0.2.0` |
| 源码 commit | `5bb0d25a77b575b91a6316d698c1b6b94fd97293` |
| 源码内容摘要 | `d7c6d2268087248d9a74420c8ee04d8d52c4adc1682052837debac0131748f05` |
| 开发依赖锁摘要 | `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868` |
| 执行环境 | `sha256:c727b28448feb7f6cc2472f05298c46fe6f8362e54abe232ff4b960ea8a6e440` |

## 提交与回读

在「量化分析 → 因子目录 → 因子详情」选择本人已保存的冻结配置，再选复权收益周期及因子方向。证券和样本区间在配置中固定。当前准入 explicit 二证券、单月内至多 31 天、单次一个周期（1 或 5 个交易日）、两组及正向或反向。固定 Dataset 需包含所选因子及对应收益标签，且按原冻结策略通过公共就绪门禁。范围内有不可用特征或未成熟标签时，公共固定表读取会阻断。可用样本缺少有效 IC 截面时，Worker 返回 `factor_no_samples`。

`POST /api/v1/data/input-configurations/{configuration_id}/factor-evaluations` 接收因子、周期和方向，以及 `Idempotency-Key`。服务从本人冻结配置及已登记绑定取得 Dataset 和来源身份，沿用 ProgramRun 的快照、环境、幂等与平台队列。同键同请求复用原运行，同键异请求拒绝。提交、执行、接收及结果回读沿用来源授权与版本校验。

沙箱只读挂载所选 Dataset。Gateway 校验公共快照、完整标准版本集合、样本范围和历史口径，以及已保存和当前公共因子定义、标签定义。评估输入直接取 `Dataset.table(label=…)`，调用实际源码公开的 `wealth_quant.features.diagnostics.factors.get(…).evaluate(…)`。固定 Dataset 入口完成了 S02 的 `INPUT-G03`。`Workspace.factors` 自动评估继续作为独立契约，若后续接入需单独验收源版本绑定。

已保存结果使用公共 `LocalArtifactStore` 的 `DIAGNOSTICS` 制品。授权回读 `GET /api/v1/program-runs/{run_id}/result` 返回内容和清单摘要，以及 32 KiB 内的 `wealth-os.factor-evaluation-result/v1`。其中 `input` 固定配置、Dataset、快照、实际标准版本与宿主计划、因子及标签定义、冻结策略、证券、区间和参数。`library_input_hash`、`summary`、`ic_series`、`group_series` 和 `excluded_sections` 来自 WealthQuant 公共评估。空值保留。摘要或序列中的分组收益是毛收益，使用所选样本的原声明口径。

## 黄金入口与验收边界

真实验收使用已归档的 TuShare `000001.SZ`、`000697.SZ`。准备范围为 `[2026-09-14, 2026-09-18)`，固定评估范围为 `[2026-09-15, 2026-09-17)`。数据准备、Dataset 构建和就绪均由既有 Worker 执行。公开 `book_to_price` 配合 `forward_adjusted_return_1d` 得到 4 个有效配对和 2 个有效 IC 截面。[机器记录](wealth-os-fixed-factor-evaluation-evidence.json)

无头 Google Chrome 实测 1440 × 900 与 390 × 844。键盘可切换配置和周期，缺标签及非法周期被拒绝，未成熟样本返回明确原因。验证了重复提交复用、同键异请求冲突、只读账号拒绝、32 KiB 有界回读和一次读取失败后的恢复。桌面正向与移动反向的公共摘要、序列及输入摘要均与独立 Python 直接计算一致，原制品可经公共 reader 恢复。[Chrome 记录](evidence/os-p03-s02/browser-report.json) [真实归档索引](evidence/os-p03-s02/verified-archive.json)

API 相关回归 189 项通过，两条旧黄金断言改按实际源码环境核验并单独复验。全量 API 初跑在旧断言修复后停止。Web 259 项测试、构建、静态检查、OpenAPI 与 CI 门禁均通过。

5 日周期使用合成固定表覆盖公共评估和回读。真实 5 日离线归档的扩展尝试触及 P02 的受管准备目录预算。完整历史 PIT、多证券扩大样本、在线采集、非开发制品及发布未验收。WealthQuant 指南中旧的 `wealth_quant.features.factors` 路径与当前源码公开模块路径不同，文档修正归 WealthQuant，当前评估以源码及库契约测试为依据。

本地归档位置由 `verified-archive.json` 的 `archive` 给出。使用相邻源码打开归档内 `quant/datasets/{dataset_workspace_key}` 并按 `dataset_id` 载入，调用公共 `Dataset.verify()` 后可读取所选特征与就绪事实。两个方向的技术结果引用和同一运行的接收回执也在该归档内。[黄金归档索引](evidence/os-p03-s02/verified-archive.json)

下一轮为 **OS-P03-S03 因子值与覆盖展示**。沿用真实 Dataset、公共因子定义、固定日期及证券范围、保存制品和 P02 公共就绪结果。`FACTOR-G01` 仍归 WealthQuant，S03 对实际展示字段核对单位和适用范围，缺项按公共契约显示。`ic_series`、`group_series` 分别供后续 S04、S05 核对。
