# WealthQuant 消费契约与接入处置

P06-S03 复核了固定回测、账户恢复和模拟盘观察。追加下一信号或会话后，现有账户快照拒绝恢复。SIM-G01 等待可承接父状态的公共契约。[准入复核](wealth-os-continuous-simulation.md)

P04-S08 通过同一 Gateway 消费精确归档行情、限价、交易状态和日历，调用 WealthQuant 公开会话解析及执行证据绑定，再由现有 Worker 模拟回测。清单覆盖 57 个 Gateway 方法、73 处命名调用和原平台 Worker。[策略阶段验收](wealth-os-strategy-mvp-acceptance.md)

P04-S07 复用同一授权结果读取和原生回测 reader，比较两份固定结果的证据并在宿主存人工复核。[策略比较验收](wealth-os-strategy-comparison.md)

P04-S06 复用同一原生回测 reader，通过宿主有界投影提供逐日核对、成交、账本及公开事件证据。[回测明细验收](wealth-os-backtest-details.md)

P04-S05 新增同一原生回测制品的总览读取及公开绩效报告消费。机器清单覆盖 56 个 Gateway 方法和 71 处命名调用。[回测总览验收](wealth-os-backtest-overview.md)

P04-S04 新增公开固定回测请求、事件引擎调用与原生结果读写。机器清单覆盖 55 个 Gateway 方法和 70 处命名调用。[固定回测验收](wealth-os-fixed-backtest.md)

P04-S03 新增公开 Runner 调用及原生结果读写。机器清单覆盖 51 个 Gateway 方法和 68 处命名调用。原平台 Worker、隔离和结果恢复共用既有入口。[运行验收](wealth-os-strategy-runs.md)

P04-S02 时点增加 `prepare_strategy_context`，通过 WealthQuant 公开 `Policy` 和 `PortfolioView` 固定种子和只读组合。沿用 `read_dataset` 的元数据回读及 P02 授权校验，未增加 Worker 派发。精确覆盖见机器清单。[策略申请验收](wealth-os-strategy-applications.md)

P04-S01 时点覆盖 47 个 Gateway 方法、65 处命名调用和 4 条既有 Worker 派发。新增 `bind_strategy_entry`，在受管安装和加载时调用 WealthQuant 公开 `StrategyIdentity.from_strategy().to_ref()`。归属、制品登记和禁用由平台持有，策略执行由后续轮次承接。[策略目录验收](wealth-os-strategy-directory.md)

P02-S05 补全时点：40 个 Gateway 方法、64 处命名调用、16 个准入方法、24 个旧端口阻断、4 条旧派发。新增 inspect_dataset/require_dataset_ready，原样投影公共质量并通过同一 Worker 验证固定输入；冻结策略、资源/权限边界、真实运行与最终验收见[补全记录](wealth-os-input-readiness-completion.md)。后续段落保留对应历史时点，不作为当前完成状态。

P02-S04 补全历史状态：38 个 Gateway 方法、61 处命名调用、14 个准入方法、24 个旧端口阻断和 4 条旧派发。新增 create_dataset/read_dataset，data.prepare v2 冻结有限公共计划组；复用同一 ProgramRun/Worker，公共算法与技术 writer 全部留在 WealthQuant。固定版本、跨目录恢复、真实 Dataset 和 Chrome 通过，见[补全记录](wealth-os-fixed-dataset-completion.md)。以下记录描述相应交付时点，当前以本文顶部的最新轮次与机器清单为准。

P02-S06 续验：36 方法、58 命名调用、12 准入及平台 Worker 均未扩展。经用户授权由公共维护调用取得真实 TuShare 小归档，现有 Worker 离线发布与直接版本一致，12 字段 Query/Gateway/HTTP/Chrome 对齐；归档失败、原计划恢复及双视口通过。输入检查页只修正表格最小宽度并登记摘要。INPUT-G01/02、同范围新观察选择及真实修订场景仍阻断完整轮次，见[当前续验](wealth-os-real-data-followup.md)。

P02-S06 首次前置记录：仍为 36 个方法、58 处命名调用、4 条旧派发，准入 12、旧端口阻断 24；无新增生产调用或 Worker。新增合成 A/B 公共契约探针，精确 A 查询保持不变，但 Dataset 自动装配消费修订 B，INPUT-G01/02 继续阻断完整输入与真实闭环；见[首次验收卡](wealth-os-real-data-acceptance.md)。当时审阅后仅更新该测试文件摘要，未扩大准入。

P02-S05 当前更新：36 个方法、58 处命名调用、4 条旧派发；准入 12、旧端口阻断 24。新增 `inspect_data_version` 仅在受管小命名空间投影公共 `DataLineageGraph`、采集记录和根版本内容回读；不复制 readiness/覆盖/缺失算法。宿主检查本人配置影响及恢复入口，固定 Dataset 的 INPUT-G01/02 仍阻断完整 S05，见[当前交付](wealth-os-input-readiness.md)。

P02-S04 当前更新：35 个方法、57 处命名调用、4 条旧派发；准入 11、旧端口阻断 24。新增 `describe_input_definitions` 只投影有限公共元数据；宿主配置可冻结回读，Dataset 固定输入桥接按 INPUT-G01/02 阻断，轮次尚未全部完成。技术与宿主身份分离，见[当前交付](wealth-os-input-configuration.md)。

P02-S01 当前状态：开发直接消费相邻源码；30 个端口、48 处命名调用和四条旧派发完整登记。
风险计算/保存/读取、两个控制端口及 `describe_sources` 已准入，共 6 个，其余 24 个端口按明确后续轮次阻断。
新增目录是短元数据查询，不打开 Workspace，不解析凭证或联网；配置、依赖、执行与健康分层展示。
来源在线 probe 的宿主接入归 P02-S03，当前旧 `probe_source` 继续拒绝。字段单位/原始 schema 缺口、Chrome 与
新消费证据见[来源目录交付](wealth-os-source-capability-catalog.md)。
M6.15/M6.17 和关联 M6.18A/B 已迁移，G01 仅约束首次非开发发布。
下文保留 S01—S03 盘点背景，运行时前置身份见[源码运行时](wealth-os-source-runtime.md)，实时消费位置以机器清单为准。


P02-S03 当前更新：共 34 个 Gateway 方法、53 处命名调用、4 条旧 Worker 派发；准入 10、旧端口阻断 24。新增 `prepare_data` 仅允许 TuShare `daily_prices` 的有限 `cache_only` 准备，经现有 ProgramRun/Worker、同一 Docker 沙箱和公共 RawReadPlan/publish；旧 build/Snapshot 端口不启用。结果版本和受管 workspace_key 只通过平台授权引用访问，详见[本轮交付](wealth-os-data-preparation.md)。

P02-S02 更新：已新增精确版本发现/详情/有界 Query 三个端口，当前共 33 个 Gateway 方法、52 处命名调用、4 条旧 Worker 派发；准入 9、旧端口阻断 24。旧 Snapshot/canonical 语义继续拒绝。固定读取、授权引用与后续业务消费者边界见[当轮交付](wealth-os-fixed-data-browser.md)；源码与轮次证据覆盖当前切片，以下早期盘点仅保留历史背景。

类型：当前消费能力与迁移处置契约
核验日期：2026-09-21
范围：OS-P01-S01；完整盘点已完成，新版 Gateway/Worker 尚未准入

S03 更新：唯一 Gateway 的候选风险调用已在隔离环境验收，生产依赖仍未切换，Worker 尚未接入。当前机器清单更新了调用位置和源码摘要，S01 原始导入证据保留在 `s01_review_baseline`；下文初始预检数量描述 S01 时点。风险最新状态与其余方法阻断规则见[Gateway 消费契约](wealth-quant-gateway-contract.md)。

本文件维护现有消费者的唯一去向，不建立第二份开发路线。轮次以[开发计划](wealth-os-development-plan.md)为准；精确调用位置、签名、返回类型、源文件摘要和探测结果见[机器清单](wealth-quant-consumption-inventory.json)。后续调用或输入变化时须更新清单并重验，不能沿用过期盘点。

## 输入身份与实际结论

| 输入 | 本轮核验 |
| --- | --- |
| WealthOS 分支/HEAD | `feat/wealth-quant-integration` / `f723bade2607c464e4944a7b5c11e0b829c1db8c` |
| 工作树 | 保留前序规划、架构、fixture 元数据和候选预检的未提交修改；本轮新增消费清单、守卫和样本，不切换依赖 |
| 当前固定 wheel | `apps/api/vendor/wealth_quant-0.1.0a6-py3-none-any.whl`；SHA-256 `45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb` |
| 候选 wheel | `../wealth-quant/dist/wealth_quant-0.2.0-py3-none-any.whl`；SHA-256 `b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1` |
| 相邻源码 HEAD | `3ab9f2b5ec23e45e2a7655942391ba5393394bef`；当前源码及未提交内容不能代替上述 wheel |
| 发布证明 | 当前源码发布说明未声明候选或外部发布授权；旧归档 release 不可借用为当前准入证据 |
| 静态导入 | 当前 wheel 60/60 有声明；候选 14 有声明、29 缺模块、15 缺名称、2 动态待核实；不是运行兼容结论 |
| 真实样本 | Python 3.12.11 + 当前 pyarrow 25.0.1；独立子进程只加载指定 wheel 的量化模块；风险计算/非法输入/公共 writer 幂等与重新打开回读通过 |
| 依赖限制 | 当前环境缺 `filelock`；窄样本不触发该依赖，不代表 Workspace 或完整候选环境可用 |

实际候选根导出是 `__version__`、`WealthQuantError`、`WorkspaceConfig`、`open_workspace`。两个旧根名称 `QuantConfig/open_quant` 即使静态报告为 unresolved，查看该 wheel 根导出与 `__getattr__` 后也没有兼容别名。候选将 Qlib/vectorbt 放在 `providers/qlib.py`、`providers/vectorbt.py`，不能把没有同名子包误判为完全没有能力。

## 全量旧调用的 owner 与去向

模式：`pure` 为纯计算；`domain_io` 为公开领域读写或其调用组合；`research` 为按需研究组合。`host_control` 是宿主兼容/权限治理，不是第四类量化计算。下表覆盖 26 个 Protocol 方法与 adapter 独有的 `require_compatible`；构造器另由 S02/S03 迁移 `QuantConfig` 至公共资源装配。

所有表项当前仍调用旧版；“目标”是经 wheel 静态定位的迁移入口，除首个样本外尚未完成动态/数值验收。切换前必须完成相应能力验证或明确禁用入口，不能让全量旧路由带着新版 wheel 启动后再逐个报错。

| 旧方法 | 模式 / owner | 新版去向 | 处置与轮次 / 缺口 |
| --- | --- | --- | --- |
| `compatibility` | `host_control` / wealth-os | `元数据/导入/操作级能力预检` | 替换旧全能力 manifest，按操作准入；OS-P01-S02 / G01 |
| `require_compatible` | `host_control` / wealth-os | `宿主操作级前置检查` | 保留失败关闭，拆除旧 public/v1 全量能力绑定；OS-P01-S03 / G01 |
| `list_data_snapshots` | `domain_io` / wealth-quant | `WorkspaceData.catalog_versions/describe` | Snapshot 投影迁到 DataVersion，不把旧 ID 改名；OS-P02-S02 / G02 |
| `build_data_snapshot` | `domain_io` / wealth-quant | `BuildExecutor/DataRepository.publish` | 重建输入规格和权限，拒绝旧 snapshot_write 未经转换重放；OS-P02-S03 / G02 |
| `read_data_snapshot` | `domain_io` / wealth-quant | `WorkspaceData.query/Query` | 显式版本和 as_of，映射 Arrow 与有界响应；OS-P02-S02 / G02 |
| `read_canonical_data` | `domain_io` / wealth-quant | `WorkspaceData.query/describe` | 逐一迁移市场/研究/风险/汇率消费者，保留单位与时间语义；OS-P02-S02 / G02 |
| `probe_source` | `domain_io` / wealth-quant | `TushareProvider/AkshareProvider` | OS 配置凭证与健康，WQ 执行来源；AKShare 单独 extra；OS-P02-S01 / G03 |
| `define_experiment` | `research` / wealth-quant | `LocalResearchStore.put_experiment` | 技术规格写入独立，QuantProject 仍归 OS；OS-P05-S01 / G04 |
| `get_research_run` | `research` / wealth-quant | `LocalResearchStore.get_run` | 迁移类型/identity/Schema，旧结果须回读证明；OS-P05-S04 / G04 |
| `list_research_runs` | `research` / wealth-quant | `LocalResearchStore.list_runs` | 列表权限和分页归宿主；OS-P05-S04 / G04 |
| `compare_research_runs` | `research` / wealth-quant | `LocalResearchStore.compare_runs` | 确认指标口径与可比性，UI 排序不生成统计；OS-P05-S04 / G04 |
| `inspect_artifact` | `domain_io` / wealth-quant | `ArtifactStore.get_manifest` | 旧 ArtifactRef 更换为新版公开引用，拒绝不兼容引用；OS-P01-S07 / G02 |
| `read_artifact_json` | `domain_io` / wealth-quant | `LocalArtifactStore.read_json` | 公开读取加 OS 权限/容量限制，禁止裸 locator 任意读取；OS-P01-S07 / G02 |
| `train_model` | `research` / wealth-quant | `fit_model/LocalResearchRunner（按需）` | 旧 TrainingDataset 改 Dataset/ModelSpec；不自动采用；OS-P05-S02 / G05 |
| `get_model_registration` | `domain_io` / wealth-quant | `ModelRegistry.get` | 注册语义不是旧 current/Approved，保留业务采用分离；OS-P05-S05 / G05 |
| `list_model_registration_history` | `domain_io` / wealth-os | `宿主采用历史；技术版本 ModelRegistry.list_versions` | 候选无等价状态事件链，不能用版本列表伪装历史；OS-P05-S05 / G05 |
| `transition_model` | `domain_io` / wealth-os | `OS 人工采用命令；技术 register_model 只做登记` | 停止旧 Approved 状态转换语义，先冻结治理归属后迁移；OS-P05-S05 / G05 |
| `run_qlib_workflow` | `research` / wealth-quant | `QlibModelingRuntime.fit_predict` | 不恢复 QlibResearchAdapter；新 Dataset/provider 适配并验收 optional extra；OS-P05-S02 / G06 |
| `calculate_risk` | `pure` / wealth-quant | `calculate_portfolio_risk` | 首个轻量样本，显式 daily/252/allow_short；数值与错误已实测；OS-P01-S03 / G00 |
| `propose_adjustments` | `pure` / wealth-quant | `DeterministicMinimumVarianceOptimizer`、`estimate_linear_rebalance_cost` | OS-P07-S09 由平台 Worker 调用，固定风险矩阵、权重上限、两档换手及线性成本假设；建议与权限由 WealthOS 管理。 |
| `estimate_covariance` | `pure` / wealth-quant | `estimate_shrunk_covariance` | 新增收益单位/频率字段应显式映射，不只看同名函数；OS-P07-S08 / G07 |
| `calculate_tail_risk` | `pure` / wealth-quant | `calculate_historical_tail_risk` | 按固定收益矩阵/单位验收尾部口径；OS-P07-S08 / G07 |
| `calculate_forward_risk` | `pure` / wealth-quant | `calculate_forward_scenario_risk` | 固定随机性/期限/路径预算，迁移默认参数与结果；OS-P07-S08 / G07 |
| `optimize` | `pure` / wealth-quant | `portfolio.DeterministicMinimumVarianceOptimizer / providers.portfolio.CvxpyMinimumVarianceOptimizer` | 旧 Cvxpy 根导出不可直接用；需要优化的策略比较按 OS-P04-S07 / G06 单独准入 |
| `estimate_factor_risk` | `pure` / wealth-quant | `estimate_linear_factor_risk` | 真实 optional 依赖与矩阵单位需独立验证；OS-P07-S08 / G07 |
| `screen_vectorbt` | `pure` / wealth-quant | `providers.vectorbt.run_vectorbt_screen` | 移动公共命名空间并验收 backtest extra；对应可选筛选场景启用时处理 / G06 |
| `run_backtest` | `pure` / wealth-quant | `EventBacktester.run/BacktestRunRequest` | 旧 Job 路径保持阻断。S04 由 `backtest.fixed` 消费新请求与原生 writer；真实固定行情承接 OS-P04-S08 / G08 |
| `run_pit_signal_backtest` | `domain_io` / wealth-os | `OS 组合 data/datasets/strategy.Runner/backtest 公共调用` | 旧 workflow 已消失；保留 PIT→信号→T+1 黄金语义，不复制算法；OS-P04-S08 / G08 |

## 宿主执行与 DTO 处置

- `app/application/quant_gateway.py` 的 26 个 Protocol 方法、内部请求/返回值，以及 `app/schemas/quant_runtime.py`、`app/schemas/quant_gateway.py` 的 HTTP DTO 均已绑定清单摘要。Snapshot、Artifact、ModelRegistration 不只是 import 改名，必须按新版 identity、字段、单位和状态重新映射。
- `app/api/v1/quant_runtime.py` 的 16 个路由含 authority、数据、实验/运行、制品、风险、优化、模型、vectorbt 与 jobs；具体路径与 DTO 由源文件追踪。`/risk/covariance` 实际接收已知协方差计算风险，不是协方差估计接口；首条样本复用其语义，不能按路径名称改算法。
- `app/services/quant_jobs.py` 当前只有 `QUANT_DATA_BUILD→build_data_snapshot`、`QUANT_MODEL_TRAIN→train_model`、`QUANT_QLIB_WORKFLOW→run_qlib_workflow`、`QUANT_BACKTEST→run_backtest` 四条派发。该旧分支没有风险作业类型。S04/S05 已独立接通宿主 ProgramRun/attempt、事务发件箱及 `wealth_os.program_run.execute`，复用同一个平台 Worker，不增加旧 JobType 或双写。
- `workers/quant_tasks.py` 的 Celery 执行、超时和 stale 恢复，`application/jobs.py` 的权限/幂等，`JobRun/JobStep` 可复用其有效语义，但不能直接改名当成已完成 ProgramRun。当前 checkpoint 包含结果身份，不等于算法中断续算；S06/S08 验证硬终止、结果重关联和固定输入重跑。
- `read_canonical_data/list_data_snapshots` 的间接消费者覆盖市场状态、研究、风险、汇率、因子暴露、订单历史/校验；`rebalance.py` 消费协方差、风险、尾部和前瞻风险。不得只迁移 `/quant` 路由就声称完成切换：新数据能力未就绪时这些新计算也须不可用，已有业务历史仍可读。
- `source_control.py` 与数据 Worker 通过注入的 `_quant` 执行来源探测/构建。平台负责 secret 引用、权限和健康，库负责来源协议；不复制来源执行。
- `migration_inventory.py` 是平台运维只读盘点，当前无 WealthQuant Python 导入；保留历史盘点用途，不纳入新版日常数据通路，不执行目标数据库盘点。

S05 新增候选子进程风险调用后，S07 新增保存/读取后共 45 个命名调用位置全部在 JSON 清单中，守卫通过 AST 重建；它不宣称覆盖动态反射。当前代码未发现这条链路使用动态 import/字符串派发到量化函数；后续新增方式必须补充覆盖策略。

## 页面和用户可用性

本轮仅做源码/API 消费盘点，没有宣称完成浏览器验收。页面代码没有改动，S09 与对应领域出口再按规范通过 Chrome 验证。

| 页面/消费者 | 当前证据 | S10 切换时处置 |
| --- | --- | --- |
| `/quant/projects`、`/quant/experiments`、`/quant/models`、`/quant/artifacts` | `[workspace]/page.tsx` 统一渲染 `ModuleFoundationWorkspace`，明确“等待业务能力接入”；不是已接通新版 API 的业务页面 | 复用导航/布局/空态，不显示虚假可运行；P03/P04/P05 按轮次接通 |
| `/quant/projects/new` | `FoundationCreationWorkspace` 仅创建流程框架，无有效提交按钮 | P04 的宿主策略/项目契约具备后再开放动作，不先假造项目数据 |
| 数据目录/标准产品预览 | `lib/api/data-platform.ts` 实际消费 `/quant/data/snapshots`；标准项页面示例指向 `/quant/data/read` | G02 阻断时显示来源/版本不兼容及恢复入口；旧 Snapshot 示例随 DTO 一起迁移 |
| 设置系统状态/来源连接 | system_status 与 source_control 实际读取 compatibility/probe_source | 操作级可用状态替代旧全能力绿灯，缺 extra 不应让纯风险样本不可用 |
| 研究、风险、组合/再平衡 | 后端经数据读取与风险估计调用旧 Gateway；若干前端仅深链至量化框架页 | 历史事实只读保留；未验证新计算按钮/接口明确禁用，不回退旧算法 |
| `/tasks/runs`、jobs client | 现有通用任务框架和旧 Job 读取，不是新版风险运行控制台 | S04/S05 新执行规格与 S09 基本运行页一起验收，不以已有任务页面证明新闭环 |

## 外部缺口与宿主工作清单

“待验证”均有确定 owner、验收输入和阻断轮次；下列缺口不授权修改相邻仓库。

| 编号 | owner / 输入与所需输出 | 验收动作与阻断范围 |
| --- | --- | --- |
| G00 首个样本 | WealthOS 调用 `risk.calculate_portfolio_risk` 与库公共 ArtifactStore | 窄样本已通过；S03 Gateway 与 S05 队列闭环已通过，S08 尚须恢复验收，不阻断 S02 实验 |
| G01 发布与兼容 | WealthQuant 交付绑定候选 hash 的 release、事实契约和消费证明；OS 映射操作级准入 | S02 可先建隔离实验；无独立发布证据不得标正式准入，阻断 S10 发布切换。旧 `public/v1` 不能伪造到新版 |
| G02 数据/历史制品 | WQ 公共 DataVersion/Query/ArtifactRef 与旧样本；OS 提供 DTO 映射 | 在独立目录测试旧样本回读/显式迁移；未证明兼容不得重写。阻断 S07 历史制品兼容、P02-S02/S03 及 S10 对应旧入口；新风险 Artifact 样本不受此历史缺口阻断 |
| G03 来源 | 候选 Tushare/Akshare public provider、secret 规则与一个授权小样本 | 核对端口签名、调用最小范围、脱敏、依赖；阻断 P02-S01/S03 的真实来源，不阻断离线风险 |
| G04 研究记录 | LocalResearchStore 的定义、运行、列表/比较与固定旧结果 | OS 映射新版 schema/权限，WQ 若缺旧读取须交付契约；阻断 P05 研究比较，不作为纯调用前置 |
| G05 模型治理 | 候选 ModelRegistry 只有 register/get/list_versions，无旧 transition/current/history 等价状态机 | OS 拆出人工采用历史，WQ 提供技术版本；冻结状态迁移和旧事件保留规则，阻断 P05-S05，不用版本列表冒充事件链 |
| G06 可选计算 | WQ `providers.qlib`、`providers.vectorbt`、`providers.portfolio` 及 extras | S02 首个环境不安装 Qlib/优化等非必需依赖；对应操作到 P04/P05 单独做签名/平台/数值验证，未通过只禁用该操作 |
| G07 数值口径 | WQ 风险函数的新单位、频率、样本数、随机性与默认值；OS 显式映射 | 共用历史输入逐字段比较结果与错误；阻断相关风险/再平衡新计算，不因同名导出就宣称兼容 |
| G08 PIT/回测 | 新 BacktestRunRequest、行情 provenance、交易规则、Runner 和 Dataset | S04 的固定合成闭环通过；真实 Dataset 行情、交易会话和成交日需在 P04-S08 交叉验证。沿用公开契约，旧 workflow facade 停用 |
| G09 宿主运行时 | OS 的环境身份、操作白名单、作业/attempt、队列、资源、日志、恢复、结果授权 | S02—S09 实现，首轮只冻结样本和契约。无风险 Job 是宿主缺口，不要求 WQ 提供后台服务 |
| G10 展示和报告 | OS 的图表/分页/索引；WQ 的有界结果读取和实际指标 | 未发布 Portal 不作为依赖；只在公共结果缺字段/读取能力时交给 WQ。阻断具体 P03/P04 展示轮，不阻断运行基座 |
| G11 环境核心依赖 | 候选 METADATA 要求 filelock>=3.16、pyarrow>=18；当前解释器缺 filelock | S02 独立安装完整核心依赖并冻结 lock；当前窄样本通过不能代替完整环境准入 |
| SIM-G01 连续模拟 | WealthQuant 接收已验真父状态、下一批固定信号/会话/行情，提供带父引用的结果和公开读写。WealthOS 负责计划关联、授权和派发 | 验证两次有实际持仓和现金变化的推进、跨进程恢复、重复提交及错误父状态。仅阻断 OS-P06-S03；S04 可开始。[复验条件](wealth-os-continuous-simulation.md) |

## 旧 CI 断言迁移清单

本轮保持这些当前门禁不变，已确认 M6.15 仍因相邻新版源码/制品偏离旧基线失败。S02 设计新证据，S10 同步切换现行校验，历史记录不伪改为通过。

| 当前文件/断言 | 新版处理 | 必须保留的语义 |
| --- | --- | --- |
| `scripts/verify_wealth_quant_release.py`：fact-ownership/v1、固定 extra/lock、内置契约路径 | 读取候选实际 v2 事实契约及独立 release，对旧 v1 仅作历史验证 | 唯一 wheel/hash、单向依赖、唯一技术 writer |
| `app/application/quant_gateway.py`：REQUIRED_PUBLIC_API_VERSION/REQUIRED_CAPABILITIES | 按操作核验导入、签名、版本、依赖和结果，不要求全库能力同时具备 | 不兼容失败关闭，不能回退旧算法 |
| `quant_authority.py`、`jobs.py` 和 M6.17 门禁 | authority 保持 wealth_quant；作业→能力映射迁移至新操作 | 未准入操作不派发，业务权限和实际能力分开 |
| `scripts/verify_wealth_os_m6_15_migration_closure.py` + vendored source baseline | 分离历史关闭证据与当前候选消费验收，补当前发行身份 | 不改历史 hash 来迎合工作树，不借旧关闭记录证明新版 |
| `scripts/verify_wealth_os_m6_24_dependency_ownership.py`：硬编码 a6、AKShare/QLib extra | 新核心/extras 依据实际 METADATA/锁文件，按目标平台验收 | 第三方量化依赖仍从库 extras 进入，OS 不复制实现 |
| `test_wealth_quant_gateway.py`、`test_wealth_quant_worker.py`、`test_os01_quant_gateway.py` | 精确旧版本/旧模型/快照类型断言迁移；保留现有数值、错误、重试和 PIT 语义 | 不用 fake-only 测试代替真实 wheel 等价 |
| 前端 OpenAPI 契约及退休 API 门禁 | DTO、client 与能力禁用一起迁移；保持旧技术路由禁止恢复 | 不靠兼容别名重新启用旧 writer |
| `test_python_package_architecture.py` | 保留并追加新 adapter 导入边界测试 | 量化导入只在唯一 adapter、无框架反向依赖 |

## 黄金样本与 Worker 开工选择

样本入口为 [risk.json](../../apps/api/tests/fixtures/wealth_os/quant_candidate/risk.json)，使用两资产日协方差和 0.6/0.4 权重，显式 252 年化。独立已知值是日方差 0.000336、HHI 0.52，绝对容差 1e-12、相对容差 0。完整实际返回值及公共制品 hash 冻结在 JSON 清单中，后续数值口径变化须重新审阅。

- **轻量调用：** `calculate_portfolio_risk`，无数据源、模型、Workspace 或技术 Run。
- **首个 Worker：** 调用同一函数和同一输入，仅由 OS 加入 job/attempt/环境/权限。内部操作键 `risk.calculate` 已由 S04/S05 实现，不扩展旧 JobType；当前闭环见 [S05 Worker 契约](wealth-os-worker-execution.md)。
- **持久化：** 查询可只返内存；Worker 成功结果需要可回读，用候选 `LocalArtifactStore.put_json(ArtifactKind.RISK_REPORT, payload)` 保存字段映射。公共 writer 负责 canonical 编码、hash 和文件布局；OS 不复制 writer。
- **恢复样本：** 固定 created_at 后重复写得到同一引用，重新创建 store 可回读；用此样本在 S08 注入“制品已写、平台关联失败”。本轮已验证库级幂等/回读，尚未验证真实 Worker 故障。
- **负例：** 协方差与权重资产不匹配必须拒绝。当前返回 RiskCalculationError；未来 adapter 映射到稳定平台错误，不把原始堆栈暴露给页面。

## S02 精确输入与出口约束

1. 固定上述候选 wheel 名称与 SHA-256，禁止 editable 或从相邻 `src` 导入。首个 OS 环境使用 Python **3.12.11**；本机实验目标为 macOS arm64，部署画像另按现有 Linux Compose 平台取证。
2. 核心依赖建议固定 **pyarrow 25.0.1、filelock 3.32.3**：版本来自本轮读取的相邻 uv.lock（摘要在清单）。filelock wheel SHA-256 为 `7f0ca4bcc0e181c60dbbd8aa9ab5b120ebb99e4e064e83636340056f833a1f09`；macOS arm64 CPython 3.12 pyarrow wheel SHA-256 为 `df961f2e7ae9cf496459259d798652c70625f6c080650d6952f8c04053c58ee9`。这里只提供可验证输入，不宣称已下载/安装或适用于 Linux。
3. 在独立临时环境生成消费方自己的完整依赖锁和环境记录；不复用现有环境“恰好能导入”的状态，不装首样本无关的 Qlib/vectorbt/优化 extras。纯风险/本地制品无需 API、数据库、Redis、真实凭证或网络请求。
4. 运行静态预检、真实样本、错误版本/缺依赖/摘要错误的负例；分别记录库版本、Python/平台、依赖 hash 和操作可用性。旧导入预检应继续报 blocked，直至迁移 adapter；不能为让它变绿删旧清单。
5. OS 提供受控目录、环境身份与操作入口记录；当前 API/Worker/pyproject/uv.lock/vendor 维持旧版。S02 可开始隔离消费环境工作，G01 发布证据、G02 历史兼容和 S03—S09 宿主验收仍阻断 S10 切换。

## 可重复验证

本轮验证：候选预检、消费完整性守卫与 Python 包边界共 23 项测试通过；新增脚本和测试的 Ruff 检查、消费契约本地链接、`git diff --check` 通过。真实风险样本复跑与清单中冻结结果一致，当前固定 wheel 的独立发布门禁通过。M6.15 历史关闭审计仍因相邻工程证据漂移失败，未修改历史证据；未运行完整应用回归或浏览器验收。

从仓库根目录执行，使用项目 Python 3.12（系统 `python3` 可能是 3.9，不能解析全部项目源码）：

```bash
apps/api/.venv/bin/python scripts/probe_wealth_quant_candidate.py \
  --wheel ../wealth-quant/dist/wealth_quant-0.2.0-py3-none-any.whl \
  --output /tmp/wealth-quant-candidate-imports.json

apps/api/.venv/bin/python scripts/probe_wealth_quant_runtime_sample.py \
  --wheel ../wealth-quant/dist/wealth_quant-0.2.0-py3-none-any.whl \
  --sha256 b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1 \
  --output /tmp/wealth-quant-runtime-sample.json

apps/api/.venv/bin/python scripts/verify_wealth_quant_consumption_inventory.py \
  --candidate-wheel ../wealth-quant/dist/wealth_quant-0.2.0-py3-none-any.whl
```

首条命令退出码 1 是已知旧导入不兼容，不是应忽略的通过。第二条只在临时目录解包 wheel，并在 `-I` 子进程使用当前解释器依赖；输出明确依赖缺失与验证范围，不能代替 S02 环境安装或 S03 Gateway 验收。第三条证明盘点未遗漏或漂移，不证明量化功能已经上线。

S07 增量：`save_risk_result/read_risk_result` 仅对固定候选开放，复用公共 LocalArtifactStore 保存/回读 WealthOS 风险 DTO；OS 管理存储、接收凭据、授权和容量。原 S03 数值等价与生命周期证据保持历史快照，新增 Gateway 源码摘要与真实 I/O 证据见 [S07](wealth-os-result-storage-evidence.json)。
