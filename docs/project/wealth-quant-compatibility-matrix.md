# WealthQuant 兼容矩阵

当前开发入口复用 OS-P01-S10 的源码运行时。发展到 P08 后，固定数据与 Dataset、质量血缘、因子、策略、回测、Ridge、周期运行和风险均有开发验收记录。实际可用范围见[各阶段出口](wealth-os-development-plan.md#44-全阶段收尾)。


状态：开发源码与发布基线分环境维护
最后核验：2026-11-25

development 直接依赖相邻 `wealth-quant` 源码，装配见[本地开发](../development/local-development.md)。
源码通过公开 Python API 被消费；私有模块、跨仓 ORM 和库 HTTP 服务仍禁止。

| 开发输入 | 当前选择 | 验收要求 |
| --- | --- | --- |
| 装配入口 | `infra/quant-development`，editable `../../../wealth-quant` | 实际导入必须来自选定 `src/wealth_quant`，缺源码不得回退 |
| Python / 库版本 | CPython 3.12 / 源码声明 `0.2.0` | 版本号之外还核对 commit、工作树内容摘要与依赖锁 |
| 依赖 | 由 API 声明生成的开发锁；第三方版本独立固定 | extras 的实际依赖完整，不通过 override 丢弃 |
| 当前证据 | [核心交付证据](wealth-os-core-delivery-evidence.json) | 源码身份及开发锁、唯一 Gateway、平台 Worker、保存/回读、恢复及 Chrome 闭环 |
| 来源元数据 | [来源目录证据](wealth-os-source-capability-catalog-evidence.json) | 35 类标准数据/116 个 TuShare 原始接口/3 个 AKShare 接口；字段单位只按公共声明；配置不等于准入 |
| 连续模拟 | SIM-G01 尚未交付 | 同批账户恢复已验证，下一批信号及会话需要公共父状态契约。[连续模拟准入](wealth-os-continuous-simulation.md) |

以下表格只描述保留的 a6 历史发布基线及其历史验收，不是 development 的默认依赖或新版能力承诺：

| 项目 | WealthOS 要求 | 当前验证值 |
| --- | --- | --- |
| Python | `>=3.12` | `3.12` |
| WealthQuant 包 | 精确固定 | `0.1.0a6` |
| 公共 API | 精确匹配 | `wealth-quant.public/v1` |
| 安装制品 | 独立 release manifest + 唯一 wheel + lock | `apps/api/vendor/wealth_quant-0.1.0a6-py3-none-any.whl` |
| wheel SHA-256 | 发布时重算并匹配 | `45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb` |
| 必需能力 | runtime、L1—L4/PIT、PIT-signal-T+1 workflow、Experiment、Model、event/vectorbt、portfolio/CVXPY、risk/factor、legacy readonly | 最低能力全部满足 |
| 安全边界 | 无券商写入、无模型自动采用 | 两项均为 `false` |
| M6.2 生产 adapter | 来源、对象、引擎、旧 identity | 9 项新增代码能力；实际可运行状态由 `optional_dependencies` 单独报告 |
| M6.3 Gateway | 同步短计算与只读规划 | 兼容 API 投影 optional dependency；CVXPY、因子风险、vectorbt、legacy plan 已映射且直接调用等价 |
| M6.7 Gateway/Worker | 完整量化平台端口与长任务隔离 | 数据/研究/模型/制品/Qlib 接口；四类原生任务具备幂等、取消、恢复、错误映射和内容检查点 |
| 既有 PIT Gateway | PIT 数据纵向切片 | direct/Gateway manifest、信号、回测与 workflow hash 黄金样本一致；T+1 失败关闭 |

非开发升级仍等待 G01。P08 重建的 `0.2.0` 内部包通过完整性检查，正式准入需核对发布方清单、源码映射、wheel/hash、依赖锁及 conformance。WealthOS 需在同一不可变 API/Worker 镜像和目标环境复验。[P08 阶段收尾](wealth-os-p08-closeout.md)

开发允许并默认使用上述路径依赖；没有 wheel 或发布清单不是开发阻断。vendor 只保留历史及发布基线，
正式发布使用精确版本和 hash 锁定，不把可变源码工作树直接当作生产制品。
