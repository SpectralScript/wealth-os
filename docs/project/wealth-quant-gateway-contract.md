# WealthQuant 风险调用与资源生命周期

> S10 源码迁移已完成开发范围验收。本页保留原轮次/旧装配说明，当前调用、读取和启用方式见[源码运行时验收](wealth-os-source-runtime.md)；不沿用本页旧 wheel 身份证明源码兼容。


类型：当前 Gateway 消费契约
核验日期：2026-09-21
范围：OS-P01-S03；唯一 Gateway 的候选风险调用已验收，运行依赖未发布切换

[机器证据](wealth-quant-gateway-evidence.json)绑定 [S02 环境证据](wealth-quant-environment-evidence.json)、实际 adapter/端口源码及黄金样本摘要。后续更改这些输入必须重验，不能只引用已保存的通过结果。轮次以[开发计划](wealth-os-development-plan.md)为准。

## 当前可调用边界

候选仍是 S01/S02 固定的 `wealth_quant-0.2.0-py3-none-any.whl`，SHA-256 为 `b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1`。本轮复用 macOS arm64 venv 和 Linux arm64 镜像，不安装新的量化包，不修改 API 的 vendor、pyproject、uv.lock 或生产依赖装配。

唯一实现仍是 [WealthQuantGateway](../../apps/api/app/infrastructure/wealth_quant/gateway.py)。模块导入和构造不加载 WealthQuant，也不创建目录、Workspace、线程、网络连接或 Worker。旧量化 import 延迟到各自方法，并置于兼容守卫之后；类型注解使用 TYPE_CHECKING。

| 安装环境与调用 | 行为 |
| --- | --- |
| 现行 a6、未指定候选环境身份 | 保留原有兼容守卫和已存在的调用路径；风险调用仍使用同一个公开函数 |
| a6、请求固定了候选环境身份 | 拒绝，不能忽略身份后用旧版执行 |
| 固定 0.2.0、正确的 S02 环境及实际执行身份、`calculate_risk` | 重新检查依赖完整性、平台/解释器、目录与环境身份后执行 |
| 候选身份缺失/不符、依赖损坏、其它库版本 | 返回平台边界错误，不回退到其它库或相邻源码 |
| 候选中的其余 26 个公共方法（含兼容检查） | 在旧量化 import 之前返回未准入错误；不伪造旧 public/v1 全能力 manifest |

这不是两个可切换后端：每个进程仅有一个安装的 WealthQuant，调用同一个 Gateway 和公共风险函数。版本判断只维护未切换的现行入口并约束候选实验；没有算法分叉、备用执行器或失败后回退。S10 仍须原子完成依赖切换、旧入口禁用及对应兼容状态投影。

## 输入、输出和错误

[QuantRiskRequest](../../apps/api/app/application/quant_gateway.py)只包含协方差、权重和新增的 `annualization_factor`（默认 252）。该入口的协方差单位固定为日尺度，候选调用显式传递 `covariance_scale="daily"`、`allow_short=False`；它不是任意尺度或卖空风险接口。已有 HTTP DTO 未扩大，当前路由继续使用默认 252；S04 再冻结新的作业请求。

结果保持平台自有 `QuantRiskResult`：日方差、年化波动率、日 VaR/ES、HHI 和按资产映射的方差贡献率。只映射库原值，不重算指标，不把贡献率误称金额。映射为只读 MappingProxy，不把库对象或 Workspace 返回 application。

| 平台异常 / code | 情形 | 恢复方向 |
| --- | --- | --- |
| QuantGatewayInputError / `quant_input_invalid` | 库拒绝不完整协方差、负权重、非法年化参数等输入 | 修正输入后新调用 |
| QuantGatewayDependencyError / `quant_dependency_unavailable` | 缺包、版本不符或公共依赖无法导入 | 按 S02 lock 重建环境 |
| QuantGatewayIncompatibleError / `quant_operation_unavailable` | 未准入操作、未知版本、错误环境身份、环境完整性不符 | 核验指定环境和操作，不能降级执行 |
| QuantGatewayError / `quant_execution_failed` | 公共函数运行失败 | 保留宿主运行诊断并人工排查 |

面向调用方的错误使用稳定 code 和中文说明，不包含库的私有错误详情；异常链保留给宿主诊断。本轮未调整 HTTP 状态映射或创建运行审计模型。

## 资源所有权

- 纯风险入口没有需要关闭的量化资源，不强制创建 Workspace、技术 Run 或 Artifact。S02 就绪检查会探测受控目录可写性，但计算本身只返回内存对象，运行前后没有新增持久文件。
- `runtime_root` 仅保存配置输入；旧 I/O 操作通过兼容检查后才构造 QuantConfig，原有 `with open_quant(...)` 继续按调用开启和退出。成功和异常两条路径均有关闭测试。
- 传入的 Qlib executor 是借入对象，Gateway 不关闭它。其实际 Qlib 调用仍按原轮次验收，不借首个风险样本宣布新版模型能力可用。
- 本轮不引入通用 Workspace 池、额外生命周期框架、制品保存或队列。候选 I/O 仍未准入；S07 才实现长期结果保存及授权读取。

## 验证入口与结论

先按 [S02 说明](wealth-quant-execution-environment.md)重建环境并运行就绪检查，再从结果中取得 `execution_environment_id`。构造器参数 `expected_environment_id` 必须填写这个实际执行身份，不能填规格级 `environment_id`。

```bash
apps/api/.venv/bin/python scripts/probe_quant_gateway_candidate.py \
  --environment /tmp/wealth-os-quant-s02-macos \
  --expected-environment-id '<该环境最新就绪报告中的 execution_environment_id>' \
  --output /tmp/wealth-os-quant-gateway.json
```

[探测脚本](../../scripts/probe_quant_gateway_candidate.py)将当前最小 app 代码复制到临时目录，由候选环境的 `python -I -B` 加载；不做 editable 安装，不加载相邻库源码，不改 S02 包环境。源码摘要与库环境身份分开记录，供 S04 固定两者。该脚本是契约测试入口，不是新的运行后端。

实际 macOS 与无网络、只读 Linux arm64 容器均已验证：

- 黄金样本五项风险标量及全部资产贡献率，与直接 Python 调用完全一致；非默认年化参数也正确传递，固定输入重复返回一致结果。
- 三组非法输入被库拒绝后，Gateway 保留原因类型并映射到稳定输入错误。
- 缺失或错误环境身份拒绝；其余 26 个公共方法全部在旧接口加载前阻断。
- 导入/构造未加载量化包或 Web/Worker 框架；未创建运行目录或持久结果。

从 `apps/api` 执行定向回归：

```bash
.venv/bin/python -m pytest tests/test_quant_gateway_lifecycle.py \
  tests/test_wealth_quant_gateway.py tests/test_wealth_quant_worker.py \
  tests/test_os01_quant_gateway.py tests/test_source_control_plane.py \
  tests/test_quant_candidate_environment.py tests/test_quant_candidate_probe.py \
  tests/test_quant_consumption_inventory.py tests/test_python_package_architecture.py \
  -o addopts='' -q
.venv/bin/mypy app
.venv/bin/ruff check . ../../scripts/probe_quant_gateway_candidate.py
```

本轮 67 项定向测试通过，全部 213 个 app 源文件的 mypy 与 Ruff 检查通过。S01 当前消费清单已更新源码摘要及方法位置，并在 `s01_review_baseline` 保留原始导入证据和被更改文件的原摘要。保守静态扫描仍覆盖 TYPE_CHECKING 与延迟 import，继续报告旧全量接口不兼容，不能因风险调用通过而删除这些缺口。M6.17 单一量化权威、M6.24 依赖所有权及旧版独立发布门禁通过；统一 policy 在既有 M6.15 历史漂移处失败，历史证据未修改。

未验证 Linux amd64、完整应用回归、真实风险队列或浏览器。现有 Worker 回归通过不代表它已支持新版风险作业；本轮未改 UI。

## S04 精确输入

1. 操作固定为 `risk.calculate`；入口为唯一 Gateway 的 `calculate_risk(QuantRiskRequest)`。请求固定日协方差、完整权重、年化参数，不接受任意 Python 路径。
2. 固定候选 wheel/hash、S02 的 `execution_environment_id` 和本轮 adapter/端口源码摘要；请求的预期身份必须与 Worker 实际环境一致。
3. 冻结 OS 自有请求、权限、幂等键及最小 ProgramRun/attempt 事实；业务运行身份不冒充 WQ 技术 run_id。环境变化和用户修改输入应产生新请求语义。
4. 成功载荷使用上述平台风险结果；失败记录稳定 code，区分输入错误、环境未准入和依赖问题。具体可重试政策由 S04/S05 定义，不能直接自动重试所有错误。
5. 本轮没有风险 JobType、API 提交和队列派发；S04 定义规格与持久化，S05 再接现有 Worker。S07 再保存长期技术结果，S08 再验收中断恢复。

G01 发布证明、G02 历史格式以及 S01 各领域缺口仍按原阻断轮次处理。首个作业规格不以完整研究治理、模型或投资业务为前置。
