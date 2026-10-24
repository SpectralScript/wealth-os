# WealthQuant 兼容矩阵

当前开发入口已完成[OS-P01-S10 源码运行时验收](wealth-os-source-runtime.md)。
P02-S01 新增[来源能力目录](wealth-os-source-capability-catalog.md)准入，读取实际 provider/标准 schema 与可选依赖元数据。
当前实际准入为风险计算、风险 DTO 保存/读取及来源目录；旧发布包和下文先前候选结论按历史身份理解，不恢复旧全能力 API。
新调用的环境身份包含源码 commit、工作树内容、锁及调用代码；未迁移能力继续按消费清单阻断。


状态：开发源码与发布基线分环境维护
最后核验：2026-10-24

development 直接依赖相邻 `wealth-quant` 源码，装配见[本地开发](../development/local-development.md)。
源码通过公开 Python API 被消费；私有模块、跨仓 ORM 和库 HTTP 服务仍禁止。

| 开发输入 | 当前选择 | 验收要求 |
| --- | --- | --- |
| 装配入口 | `infra/quant-development`，editable `../../../wealth-quant` | 实际导入必须来自选定 `src/wealth_quant`，缺源码不得回退 |
| Python / 库版本 | CPython 3.12 / 源码声明 `0.2.0` | 版本号之外还核对 commit、工作树内容摘要与依赖锁 |
| 依赖 | 由 API 声明生成的开发锁；第三方版本独立固定 | extras 的实际依赖完整，不通过 override 丢弃 |
| 当前证据 | [源码运行时证据](wealth-os-source-runtime-evidence.json) | Gateway、真实 Worker/受限容器、保存/读取/恢复及 Chrome 闭环 |
| 来源元数据 | [来源目录证据](wealth-os-source-capability-catalog-evidence.json) | 35 类标准数据/116 个 TuShare 原始接口/3 个 AKShare 接口；字段单位只按公共声明；配置不等于准入 |
| 尚待迁移 | 旧数据、研究、模型、回测和扩展风险端口 | 按 P02—P07 对应轮次逐项准入，当前明确拒绝，不回退 |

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

非开发发布升级必须核对库侧交付证据、构建 wheel、更新 hash/lock、运行
`test_wealth_quant_gateway.py`、API 全量测试和 WealthOS policy。公共 API 或必需能力不匹配时新量化调用
失败关闭；已有平台结果和非量化功能继续可用。

开发允许并默认使用上述路径依赖；没有 wheel 或发布清单不是开发阻断。vendor 只保留历史及发布基线，
正式发布使用精确版本和 hash 锁定，不把可变源码工作树直接当作生产制品。
