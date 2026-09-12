# WealthQuant 兼容矩阵

状态：当前生效
最后核验：2026-08-20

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
| OS-P01 Gateway | PIT 数据纵向切片 | direct/Gateway manifest、信号、回测与 workflow hash 黄金样本一致；T+1 失败关闭 |

升级必须重新运行 WealthQuant 全量门禁、构建 wheel、更新 hash/lock、运行
`test_wealth_quant_gateway.py`、API 全量测试和 WealthOS policy。公共 API 或必需能力不匹配时新量化调用
失败关闭；已有平台结果和非量化功能继续可用。

当前 wheel vendor 是尚无私有制品仓库时的过渡发布方式，不是共享源码。建立制品仓库后改用 index、
版本和 hash 锁定，禁止改回 `../../../wealth-quant` 路径依赖。
