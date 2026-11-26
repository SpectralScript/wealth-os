# OS-P05-S05 人工采用与回滚

从「量化分析 → 策略目录 → 管理模型」选择已保存比较中的基线或候选，填写理由并保存。每次决定针对一个精确策略版本，采用状态和开发验证状态各自展示。当前合成 Ridge 样本的完整可靠度仍为证据不足。

| 决定 | 状态与效果 |
| --- | --- |
| 采用固定模型 | 核对比较及所选侧的原训练、验证和预测制品，形成新修订。已保存申请的原绑定可回读。 |
| 暂停当前模型 | 阻止该策略版本以当前绑定提交新申请或通过 Worker 执行复核。 |
| 退役当前模型 | 对该策略版本关闭指定模型内容身份的再次采用。 |
| 回滚至历史采用 | 选择一条原采用记录并核对该侧的制品。用新的决定修订绑定原模型和原预测，已退役版本不能恢复。 |

## 固定调用

`GET/POST /api/v1/strategy-versions/{version_id}/model-decisions` 提供本人历史和人工处置。0144 保存理由、业务状态和固定制品引用并记录审计。写入校验当前决定修订，冲突后重新回读。只读角色可读取自己的历史。WealthQuant 拥有原生模型与预测，Registry 的精确版本属于技术身份，业务决定归 WealthOS。

策略申请预检固定当时的决定 ID、训练与验证运行、模型及预测摘要。申请须包含采用模型的原固定源 Dataset。当前决定变化后，旧申请须重新预检才可派发。既有无模型申请保留原摘要格式，已保存申请仍按原快照回读。

同一个平台 Worker 在运行前和结算前校验当前授权及冻结申请。断网沙箱只读借用被选中的训练结果目录，经同一 QuantGateway 原生验真，以 `Context.predictions["adopted"]` 交给 WealthQuant Runner。结果保留 Runner 的原生指纹，ProgramRun 输入保存使用的决定、模型和预测。回滚只核验目标一侧，另一侧制品缺失时仍可恢复。

## 验收

S01–S04 的 61 份证据及原生制品当前源码回读通过。两条合成 Ridge 验证用于核对采用、换版、暂停、退役、明确回滚与不可用目标拦截。运行闭环以固定源 Dataset 和实际 Worker 为输入，收集策略读到的模型身份、历史和截图。[机器验收记录](wealth-os-model-adoption-evidence.json)

API 定向回归 142 项，最后修改后的策略相关用例复跑 8 项。Web 284 项、构建及项目门禁通过。SQLite 和验收 PostgreSQL 均达到迁移 0144。独立包分层检查仍报告策略比较模块的既有 HTTP schema 导入。

验收保留五条人工决定及对应审计。候选验证制品移出时，基线仍可按明确记录回滚。首次策略执行因容器环境校验拒绝而结束。复核只读挂载和代码摘要后，按同一冻结申请和环境重新提交，平台 Worker 已完成并保存原生结果。策略返回的信号记录了所消费的基线模型身份。[桌面回滚](evidence/os-p05-s05/desktop-rollback.png) [移动决定历史](evidence/os-p05-s05/mobile-history.png) [运行结果](evidence/os-p05-s05/desktop-run-result.png)

在 `apps/api` 执行 `../../infra/quant-development/.venv/bin/python -m pytest -q tests/test_model_adoption.py tests/test_strategy_applications.py tests/test_strategy_runs.py tests/test_migrations.py`。预期修订冲突、历史、跨账号、策略固定输入和迁移通过。失败时先核对策略版本、决定修订、模型来源及原生制品，再检查 Worker 事件。Chrome 路径为 `/quant/strategies`，覆盖空态、键盘、保存中、失败恢复、权限及两个视口。

下一扩展轮 **OS-P05-S06 模型闭环验收** 可复用两份验证、比较 ID、原采用与回滚决定、固定策略申请及 Runner 结果。真实模型数据、完整可靠度、成本、其他 Provider、独立最终锁定测试及非开发发布另验。核心路线可独立开始 **OS-P06-S01 运行计划**。
