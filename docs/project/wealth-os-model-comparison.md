# OS-P05-S04 模型实验比较

从「实验与回测 → 试验比较」选择本人两条已保存的开发验证，也可从任一成功的开发验证点击「用作比较基线」。当前样本使用同一固定 Dataset 和同一 Ridge 实现，以不同 `alpha` 训练并验证一个候选。每条验证关联原模型实验、训练运行、模型及预测制品。

## 对照口径

| 核对项 | 固定证据 |
| --- | --- |
| 输入与标签 | Dataset、快照、可知时点、历史口径、特征及标签定义摘要 |
| 环境与模型 | 源码环境、实现、种子和验证结果契约。候选须有独立的模型规格 |
| 时间窗 | 交易日历、切分计划、隔离协议及训练和开发验证的时间与计数 |
| 锁定测试 | 锁定范围、成员摘要及区间计数 |
| 会话与覆盖 | 开发验证的特征、标签 Dataset 及逐会话配对数 |

口径一致时按原会话并列呈现 Rank IC。口径不同或规格重复时，列出差异并展示各自统计。缺少单会话统计时保留原有原因。交易成本和完整可靠度分别呈现证据不足。锁定测试屏幕和接口仅有范围、计数及摘要。保存记录保留一次有序对照及其比较摘要，试验预算、最终锁定测试和研究结论仍由各自契约承接。

## 接口和职责

- `GET /api/v1/model-comparisons/runs` 有界列出本人成功的开发验证。
- `POST /api/v1/model-comparisons/preview` 逐条复核归属与原 Dataset 授权，用同一 `ManagedResults` 和 QuantGateway 回读公开验证制品，返回两侧固定技术证据和比较口径。
- `POST /api/v1/model-comparisons` 用预览摘要确认并幂等保存。0143 迁移只记录原 ProgramRun 引用、有序比较摘要和宿主审计。比较中的训练和验证均沿用既有平台 Worker。
- `GET /api/v1/model-comparisons` 分页返回本人历史。详情回读时复核原引用、权限和比较摘要，遇到缺失制品明确失败。只读角色可以查看本人记录。

## 验证与后续

先核对 S01–S03 的 41 份验收文件并通过公共 reader 重读 S02 基线与 S03 开发验证，检查固定切分及开发统计。开发装配和工作树摘要见[机器验收记录](wealth-os-model-comparison-evidence.json)。

在 `apps/api` 执行 `../../infra/quant-development/.venv/bin/python -m pytest -q tests/test_model_comparison.py tests/test_model_experiments.py tests/test_migrations.py`，预期口径判定、摘要顺序、幂等和历史、授权及迁移通过。失败时先复核两个原运行、冻结 Dataset、授权和验证制品，再核对所报差异。Web 验收从真实开发环境发起，路径为 `/quant/experiments?view=compare`，覆盖同口径、时间窗差异、原制品失效后的恢复、键盘操作及两种视口。验收使用合成固定样本。同口径记录比较 `alpha=1` 与 `alpha=10`，同一会话的两侧 Rank IC 均为 1。改变清除参数后，候选移至另一开发会话，页面保留两侧独立统计并提示四项口径差异。已验证两条保存、单条幂等审计、制品缺失拒绝与恢复，以及跨账号隔离。[Chrome 操作记录](evidence/os-p05-s04/browser-report.json) [同口径截图](evidence/os-p05-s04/desktop-matched.png) [差异截图](evidence/os-p05-s04/desktop-mismatch.png)

当轮 API 定向回归 161 项、Web 284 项、Web 构建和项目门禁通过。扩展架构回归发现策略比较应用服务导入 HTTP schema，已在[阶段收尾](wealth-os-model-closeout.md)修复并通过全量 API 回归。

| 待验边界 | 所有者与后续输入 |
| --- | --- |
| 成本及完整可靠度 | WealthQuant 的公开成本场景和 `ModelReliabilityValidator` 需要可追溯的成本及外层折。实际样本和公开证据就绪后纳入 S06 验收。 |
| 新候选算法 | 训练与模型制品归 WealthQuant 的 `CandidateModelRequest` 及公开 provider。依赖和兼容制品固定后再适配现有 Worker，当前 Ridge 研究比较可独立运行。 |
| 真实模型数据、试验预算及最终锁定测试 | S06 在具备授权固定数据、试验记录与独立锁定访问凭据后核验。当前比较只读开发结果与锁定元数据。 |
| 非开发发布 | 生产或预发另验不可变 wheel、哈希和发布准入。 |

下一扩展轮 **OS-P05-S05 人工采用与回滚** 可消费明确的实验、模型与预测引用、比较记录以及两个独立的技术状态。核心路线可开始 **OS-P06-S01 运行计划**。
