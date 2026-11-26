# WealthOS 源码运行时验收

类型：OS-P01-S10 当前交付与消费契约
核验日期：2026-10-24
范围：开发直接消费相邻 WealthQuant 源码；非开发发布另行验收

本轮完成 Gateway 公共契约适配、ProgramRun/Worker 源码身份迁移、旧 CI 断言迁移和真实 Chrome 运行闭环。
下一可开始轮次为 **OS-P02-S01 来源与能力目录**。原 S02—S09 和 S10 wheel 预检证据保持原字节，
不改写为源码验收结果；当前依据是[机器证据](wealth-os-source-runtime-evidence.json)。

## 实际输入与执行拓扑

开工分支为 `feat/wealth-quant-integration`，HEAD 为 `4090cd0`，工作树干净。
相邻源码已有研究报告相关未提交修改，本轮未编辑该工程。身份同时记录 commit 和内容摘要：

| 项目 | 实际值 |
| --- | --- |
| WealthQuant 版本 / commit | `0.2.0` / `ca38162e57ecd9d10bb69493542a149aa9c37198` |
| 源码工作树 | 有未提交修改；2,346 个选定源码/契约文件 |
| 源码内容 SHA-256 | `7f3d7b1d096c191d93ab9f07ff16f03a0ca916248c9d4b569bc55e94c77068de` |
| 开发锁 SHA-256 | `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868` |
| 公共事实契约 | `wealth-quant.fact-ownership/v2`；SHA-256 `c2e0a0dc6b5a2955ee5b201f68d4947ed13463573ca90240cfc1d392e5786306` |
| 算法实际执行环境 | Linux arm64、Python 3.12.13、非 root、无网络、只读根文件系统 |
| 固定执行镜像 | `sha256:fd1450e55576d38425190953ebbb21a2ee69c4f7ce35e550dda9bd08f0e0fc3b` |
| 源码执行身份 | `sha256:3c50993b35415bc42eb03d4fd0a675dffde13f6a5798da8eb568796474d6aeb4` |

验收使用宿主源码环境中的 API 和现有 Celery Worker/Beat、受限 Linux 子容器、独立 PostgreSQL/Redis
及 Chrome 中的 Web development 服务。没有重启既有 development 服务或迁移既有业务库。
Compose 的 Python 服务和测试镜像统一使用源码开发锁；这不代表已为容器内 Worker 配置宿主 Docker 控制权限。
当前验收拓扑和手动启用条件见[本地开发](../development/local-development.md)。

`execution_environment_id` 绑定源码版本、commit、内容摘要、事实契约和开发锁；`profile_id` 进一步绑定
解释器/平台、镜像、调用代码、容器入口、资源和重试政策。API 进程的 Python 平台不冒充算法子容器平台。
源码身份只用于开发，不构成不可变发布制品身份。

## 唯一 Gateway 与操作可用性

唯一实现仍为 `WealthQuantGateway`，API 依赖工厂与受控隔离 child 是两个明确的组合根。
构造不导入量化领域模块、不创建 Workspace 或目录。旧 a6 实现和类型导入已从 adapter 移除；
没有增加另一个 Gateway、HTTP Quant 服务、算法实现或技术 writer。

| 端口 | 当前行为 |
| --- | --- |
| `compatibility` / `require_compatible` | 返回宿主 `wealth-os.quant-consumption/v2` 操作可用性，不伪造库的旧全能力 manifest |
| `calculate_risk` | 调用公共 `wealth_quant.risk.calculate_portfolio_risk`；显式日协方差、禁止卖空，映射公共原值与稳定错误 |
| `save_risk_result` / `read_risk_result` | 只消费公共 `wealth_quant.artifacts`，保存/验证有界的 `wealth-os.risk-dto/v1` |
| 其余 24 个旧端口 | 在库领域导入前抛出 `QuantGatewayIncompatibleError`，按消费清单的具体后续轮次接入 |

`compatible=true` 只描述当前准入集合。量化权威报告继续逐能力评估，旧数据、模型、Qlib、回测等不会因此变成可用。
四类旧 Quant Job 在 HTTP 登记前和 dispatcher 发消息前阻断；已有旧队列消息也不能通过真实 Gateway 执行。
[消费清单](wealth-quant-consumption-inventory.json)覆盖 29 个端口、46 处命名调用和四条旧派发，保留 owner、适配责任和阻断轮次。

本轮风险契约与持久化读取没有库侧算法缺口。其余领域由 WealthOS 按公共契约适配；只有缺少实际公共计算/读取能力时才登记 WealthQuant 缺口，不能复制旧算法补齐。

## 冻结、漂移与恢复

- 环境目录从服务端配置、实际 editable 来源、源码内容和调用代码生成。客户端只选择 profile 摘要，不能提交源码路径、凭证或 Python 入口。
- 原幂等请求只回放已登记事实；新请求重新核验环境。本人终态重试先解析原 profile，源码或调用配置已变更时拒绝创建重试运行。
- 发件箱在派发前验证当前目录与完整冻结正文，不匹配时登记宿主失败且不发送消息；Worker 在实际计算前再次核验；子容器再校验调用文件、实际 Python/平台、editable 来源和源码身份。Gateway 调用前后复核源码，已加载模块的进程不能静默混用新内容。
- API/Worker 使用同一平台队列、事务发件箱、认领、租约、attempt、审计和退出回执。没有第二套运行事实或隐式 wheel 回退。
- 保存结果仍由受限容器调用公共 writer。本人有界读取在 API 完成授权、目录/容量和接收凭据检查后，经同一 Gateway 调用公共 reader；读取本身不需要授予 API Docker 控制权；源码/依赖环境故障返回可恢复的 503，不冒充制品失效的 410。
- 历史风险 DTO 可通过当前公共 reader 验真；原 run、环境、凭据和技术字节保持不变。这不是重新执行历史算法，也不意味着旧 Snapshot、模型或回测制品都兼容。

真实故障验收在临时源码副本追加注释，保留同一 commit，子容器返回 `environment_mismatch`，未返回计算结果；
相邻原工作树和内容摘要保持不变。资源探针重验只读源码、CPU/内存/进程/输出/期限、并发、取消和 Worker 丢失回收。

S07 原始 237 字节结果及其 manifest 原样回读，恢复只用一次 attempt、计算次数为零；
无持久结果的失联运行以第二次 attempt 重跑。重复投递仅接收一次，投影修复不修改运行终态。
没有宣称算法 checkpoint 续算。

## CI 断言迁移

| 门禁 | 当前约束与保留边界 |
| --- | --- |
| M6.15 | 从固定 a6 wheel 重建 46 个 Python 源文件清单并核对原摘要；历史 release、事实契约与跨仓冻结记录不改写。相邻当前源码单独验证 editable 配置、单向依赖和 v2 事实契约，不再要求它等于 a6 |
| M6.17 | 唯一量化 adapter、唯一实现；构造位置只允许进程工厂和带固定身份校验的 child；继续禁止旧算法、后端选择和回退 |
| M6.18A/B | 保留旧 ORM/来源旁路禁令；旧 canonical reader 和来源 probe 尚未迁移时，必须只有明确的拒绝路径，不能恢复 a6 实现或静默返回空结果 |
| M6.20 | 原 0127 结构清理与索引断言保留，最终 head 与前序运行台迁移同步到 `20261024_0132`；实际迁移回归继续覆盖结构 |
| API / test Compose | 使用 `infra/quant-development` 的源码开发锁；不把 a6 发布环境中的测试算作当前源码兼容证据 |
| CI checkout | API/完整测试并列检出两个工程，固定源码 commit；真实远端 runner 和跨仓读取权限未在本轮执行 |

历史跨仓文档摘要是历史登记，当前源码不是其镜像；本轮没有恢复丢失的旧外部证据或以此宣称旧发布可重新回放。
旧数据读取和来源 probe 在 P02 开放时，须把拒绝断言替换为真实有界读取/来源公共契约测试，不能直接删除门禁。

## Chrome 与回归

真实 Chrome 在 `http://127.0.0.1:3111/tasks/runs` 完成：登录、空列表、非法 JSON、Tab/Enter 提交、
排队到成功、保存与原始读取、缺失投影后的修复、取消及按原输入新建重试、本人深链恢复和其他 owner 的 404。
源码 commit、内容摘要与锁可见；实际结果日方差为 `0.000336`，HHI 为 `0.52`，与直接调用一致。

`1440×900` 和 `390×844` 均检查布局、长摘要换行和操作可达性，截图见机器证据。
正常运行阶段控制台无错误/警告；越权测试故意产生一条 404，不声称全程 HTTP 零错误。
旧数据目录仍可浏览定义，量化项目/设置框架保留；目录不再暗示所有底层数据已就绪，未迁移的实际操作保持阻断。

Chrome 验收后补充了计算后源码漂移的错误分类回归；源码身份与前端代码不变，最终 profile 因 Gateway 代码摘要变化而更新。
该修复经 API 全量与真实 HTTP/Worker 闭环复验。Mac 解锁后已用最终 profile 新提交运行
`0c6f3bbe-627a-4ac8-9707-9833e9173daf`，在 Chrome 观察排队到成功、原始结果验真及两个视口；
正常控制台无错误/警告。机器证据分别保留初验与最终 profile 的运行、截图，不覆盖原浏览器运行事实。

源码 API 全量、PostgreSQL 运行专项、Web、类型、lint、构建、policy 和资源/恢复探针的具体命令、数量及结果以机器证据为准。
运行与类型兼容成功不替代依赖风险处置：npm audit 仍按现有登记独立返回结果，没有放宽阈值、过期日期或 skip。

## 出口与后续输入

OS-P02-S01 可复用本轮源码身份、唯一 Gateway、现有来源控制面、运行/结果入口和消费清单，
核对公共 provider 目录/schema、实际 extras 与配置，把允许展示和未配置/未接通原因映射为平台 DTO。
旧 `probe_source`/数据端口不能当作已接通能力；P02 对应门禁和有界读取验证是明确输入，不恢复 a6 façade。

G01 的不可变发布包和 npm 残余风险仍阻断 P08-S07 或更早的首次非开发发布；它们不要求开发回退到发布包。
未验证 Linux amd64 的真实算法执行、既有实例部署/回滚、容器内 Worker 的 Docker 接线、多主机存储/多 daemon、
整机断电及容量。上述限制不冒充已通过项。

原始记录与命令见[验收附件](evidence/os-p01-s10-source-runtime/README.md)。Chrome 原始截图：
[桌面 1440×900](evidence/os-p01-s10-source-runtime/chrome-desktop.png)、
[移动 390×844](evidence/os-p01-s10-source-runtime/chrome-mobile.png)。
最终 profile 补验原图：[桌面](evidence/os-p01-s10-source-runtime/chrome-final-desktop.png)、
[移动](evidence/os-p01-s10-source-runtime/chrome-final-mobile.png)。
