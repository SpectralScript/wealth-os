# OS-P05-S02 基线训练与预测

本轮使用相邻 WealthQuant 源码和现有 ProgramRun、Celery Worker、断网 Docker 沙箱及受管结果目录。数据库沿用 S01 的实验记录和原 ProgramRun 表。

## 发起和回读

在「量化分析 → 实验与回测」打开本人已保存的实验，选择「运行基线训练」。平台复核实验摘要、固定 Dataset 授权和运行环境，再进入现有队列。重复登记同一命令会返回原运行。实验详情可回访本人运行，控制台提供状态、事件、取消、按原输入重试和结果验真。

`POST /api/v1/model-experiments/{experiment_id}/runs` 接受 `expected_snapshot_hash` 及 `Idempotency-Key`。同路径 GET 分页列出本人实验的运行。成功后从 `GET /api/v1/program-runs/{run_id}/result` 回读训练和预测 Dataset ID、模型和预测表内容摘要及两份技术制品引用。API 提供有界投影，模型系数、预测行和存储定位符留在原生存储中。

## 固定执行与制品

1. Worker 从 S01 收据恢复同一 `ModelSpec`、固定日历和时间切分。实际模型规格、切分、标签、Dataset 快照及源码身份须与原收据一致。
2. 原 Dataset 以只读方式挂载。沙箱在临时副本通过公开 `Dataset.select` 划出训练和只含特征的预测输入。两个子集的实际成员必须与库返回的训练及验证成员逐项相等。拟合仅消费训练成员，验证区间的预测由 `predict` 生成，锁定测试成员只参与切分核验。验证预测最多 64 行。
3. WealthQuant 的 `fit_model`、`predict` 和 `LocalArtifactStore` 生成、保存和读回原生模型与预测表。两个原生子制品的 manifest 以固定 Dataset 的冻结时点标识，同一输入的重试复用技术内容身份。宿主运行的实际时间、attempt、授权、保存凭据与展示投影保留在 ProgramRun。
4. 公共 reader 核验两个子制品的字节和相互绑定，构造原生 `PredictionTable`。验收用同一个 `Runner` 将读回的预测作为具名输入消费，输入指纹绑定预测内容。策略处置、采用和回滚继续由 OS-P05-S05 实施。

当前公开日期、证券选择无法表达所有稀疏样本集合。实际选择与切分成员不等时运行明确拒绝。若要覆盖这种输入，由 WealthQuant 提供按精确成员固定和恢复的 Dataset 契约。

## 验收与下一轮

以 S01 的两证券合成黄金 Dataset 验收。训练使用 2026-09-02 至 2026-09-03 的 4 个样本，验证期 2026-09-06 产出 2 条预测，2026-09-08 的锁定测试样本保留为隔离分区。在隔离 PostgreSQL、Redis 和同一平台 Worker 上验证了保存、同输入取消重试、子制品缺失时的拒绝和原引用投影修复。Chrome 在桌面与窄屏核对派发、状态回访、结果验真和跨用户访问。[机器证据](wealth-os-model-baseline-evidence.json)

本地回归在 `apps/api` 运行 `../../infra/quant-development/.venv/bin/python -m pytest -q tests/test_model_experiments.py tests/test_program_run_execution.py`。若失败，先检查固定输入、源码身份及本轮环境是否与目录一致，再根据运行事件核对读取授权、原生成员和结果存储。

OS-P05-S03 已使用成功基线的原生模型和预测引用、训练与验证范围及切分摘要接通独立开发验证。[开发验证](wealth-os-model-validation.md)真实训练样本、其他 provider、模型人工采用、锁定测试最终评估和非开发 wheel/hash 分别验收。核心路线可独立开始 OS-P06-S01。
