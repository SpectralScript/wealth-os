# OS-P05-S01 实验与训练规格

验收日期为 2026-11-24。开发环境使用相邻 WealthQuant 0.2.0 editable 源码与冻结的开发依赖锁。

## 登记实验规格

在「量化分析 → 实验与回测」选择本人已生成的固定 Dataset 和一期复权收益标签，填写实验名称、研究目的、岭回归参数、种子和会话窗口。预检通过后检查以下闭区间和用途，再保存规格。

| 区间 | 用途 |
| --- | --- |
| 训练 | 供后续 Worker 拟合固定模型 |
| 验证 | 在开发阶段比较配置和选择模型 |
| 锁定测试 | 供模型选定后的独立评估使用 |

可登记的基线为 WealthQuant 内置 Ridge，使用 Dataset 已固定的特征、正的有限正则化系数和截距选项。切分采用一个扩展训练窗口，支持设定训练、验证、测试长度以及边界清除和隔离会话数。会话来源是 Dataset 快照引用的固定日历。预检沿用原配置的来源授权、修订口径和冻结时点。会话不足、样本或定义不可用、验证标签成熟时间触及测试期时，应调整窗口或回到数据管理另行准备输入。同步预检限制在 366 天的选择范围内，固定快照的各选定组成项最多 4,096 行。

保存后的本人记录可通过 `/quant/experiments?experimentId=<id>` 回读。管理员、操作员和研究员可登记本人实验，历史记录仅本人可读。保存时服务端重新验权和计算预检摘要。重复提交同一份已确认规格时复用原记录与原审计，参数、授权或源环境变更要求重新预检。已保存记录保留当时的来源和技术引用。

## 宿主和库的边界

WealthOS 拥有实验名称、目的、固定输入选择、访问控制、幂等保存和审计。0142 迁移新增 `model_experiments`，保存业务规格、有界区间及原生身份回执。唯一 QuantGateway 读取固定 Dataset 和可知时间证据，调用 WealthQuant 的 `ModelSpec`、`RidgeTrainer` 参数契约和 `TemporalSplitSpec`。样本归属、清除记录及锁定成员摘要由库的时间切分 API 提供。同步请求只预检和登记。本轮通过原平台 Worker 准备和构建测试 Dataset。

`protocol_hash` 和 `holdout_scope_reference` 绑定本次源 Dataset、标签及窗口，后者是宿主交给库的锁定范围引用。具体测试成员由 `holdout_membership_hash` 表示。回执只保存区间、计数和摘要，锁定测试的标签值及成员清单不随实验接口返回。

## 开发验收

测试使用两只证券的确定性合成行情，经原 API、Redis、平台 Worker 和 PostgreSQL 完成数据准备与固定 Dataset 构建。有界回执与 WealthQuant 原生切分计划一致。

| 分区 | 区间 | 样本 |
| --- | --- | --- |
| 训练 | 2026-09-02 至 2026-09-03 | 4 |
| 验证 | 2026-09-06 | 2 |
| 锁定测试 | 2026-09-08 | 2 |

黄金样本及已验真的训练和验证子集可解压到独立目录，作为 `WorkspaceConfig.root` 通过公共 `Workspace.datasets.load` 复查。Dataset ID 见机器证据所列的原生切分记录。平台授权在验收环境按账号独立建立。[固定 Dataset 归档](evidence/os-p05-s01/golden-dataset.zip)

Chrome 从 `/quant/experiments` 验证键盘选择、表单标签、禁用和加载状态，提交会话不足的请求后修改并恢复，检查编辑时旧预检失效、保存幂等、深链刷新、只读及越权。桌面使用 1440×900，窄屏使用 390×844。实际验收路径、固定身份和归档索引见[机器证据](wealth-os-model-experiments-evidence.json)。

本地回归从 `apps/api` 运行 `../../infra/quant-development/.venv/bin/python -m pytest -q tests/test_model_experiments.py tests/test_migrations.py`。应通过原生切分、阻断、权限、去重和迁移断言。若失败，先检查源码身份、工作区根目录、输入 Dataset 的版本和授权绑定，再核对公开契约。Web 运行仓库已有的 lint、类型检查、Vitest 与构建命令。

## OS-P05-S02 开工输入

固定基线已按此规格验收。[基线运行](wealth-os-model-baseline.md)

- 从本人已保存规格取 `configuration_id`、Dataset 与快照 ID、`source_identity`、冻结时点和标签定义，并重验当前来源授权与环境。
- 用同一固定计划恢复 `ModelSpec` 和时间切分，逐项比对 `model_spec_hash`、`split_spec_hash`、`split_plan_hash` 及测试成员摘要。训练和验证按库返回的精确成员集合消费，锁定测试隔离于拟合与开发验证。已用公共 `Dataset.select` 和 `load` 验证黄金样本的两个固定子集与库中开发成员完全一致。日期选择无法表达任意稀疏成员，遇到不一致应通过 WealthQuant 公共契约补齐精确成员的持久化。
- 用现有 ProgramRun 和平台 Worker 调用 WealthQuant 的训练、预测、制品读写及 Runner 预测输入契约。核验固定训练子集的身份和可重放血缘，训练失败与重试走原运行机制。若精确子集无法通过库的公开 Dataset 接口保留血缘，补齐 WealthQuant 公共契约后再验收派发。
- 当前没有第三方 provider 的准入证据。真实模型训练、预测制品、策略消费、锁定测试的访问治理及非开发 wheel/hash 各由后续轮次验收。核心计划可直接进入 OS-P06-S01。
