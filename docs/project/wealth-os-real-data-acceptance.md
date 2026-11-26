# OS-P02-S06 真实数据闭环验收

状态：**前置阻断，整轮及 P02 均未完成**。已核对前序证据、源码身份和工作树，补充可复现的 A/B 修订契约探针。固定 Dataset 桥接、所需依赖准备、已确认授权的真实样本和 Chrome 验收仍不具备条件。本轮合成契约测试不计为真实行情或阶段出口验收。

## 开工核对

保留原分支 `feat/wealth-quant-integration`、HEAD `4090cd04ba07241b9bd52bcbed1920970d826f40` 和开工时 425 个既有变更文件。S05 的 112 项审阅输入、47 项制品全部匹配；S04/S05 的未完成状态也已核对，不能把宿主切片成功当作 Dataset 已准入。工作树、保护摘要和验证绑定于[机器证据](wealth-os-real-data-acceptance-evidence.json)及[原始归档](evidence/os-p02-s06-real-data/README.md)。未创建分支、commit 或部署。

实际运行仍使用相邻 WealthQuant editable 0.2.0，身份与 S05 一致：

| 身份 | 实际值 |
| --- | --- |
| 源码 commit | `ca38162e57ecd9d10bb69493542a149aa9c37198`，dirty |
| 源码摘要 / 文件数 | `7f3d7b1d096c191d93ab9f07ff16f03a0ca916248c9d4b569bc55e94c77068de` / 2346 |
| 事实契约摘要 | `c2e0a0dc6b5a2955ee5b201f68d4947ed13463573ca90240cfc1d392e5786306` |
| 开发锁摘要 | `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868` |
| 运行环境 | `sha256:3c50993b35415bc42eb03d4fd0a675dffde13f6a5798da8eb568796474d6aeb4` |
| 保留 a6 wheel | `45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb` |
| 保留 0.2.0 wheel | `b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1` |

候选 wheel 静态预检仍为 `blocked`（41 项声明、1 项缺模块、1 项待核实，命令退出 1）；未安装该 wheel，结果不构成源码或非开发发布准入。未改量化工程、依赖清单、锁、环境目录或风险政策。

## A/B 公共契约探针

现有 `test_input_configuration.py` 新增一项合成黄金探针，使用公开 TuShare provider、RawReadPlan、raw.publish、data.query 和 Dataset create/load/select。只在临时目录经库公共 writer 生成两个不同采集时刻的修订，无网络调用或真实 Token，没有复制量化或存储算法。

| 步骤 | 实际行为 | 含义 |
| --- | --- | --- |
| 固定行情 A，close=11；再归档修订 B，close=22 | A/B 计划与标准版本身份不同 | 合成版本契约样本，不是真实市场修订 |
| 直接公共 Query 与唯一 Gateway 查询 A | 版本、查询 hash 和全部所选字段一致；修订后仍为 A | 精确 DataVersion 浏览不随最新修订漂移 |
| `data_versions.daily_prices=A` 且 B 已存在，创建 Dataset | 实际来源含 B 的采集记录，不含 A 的采集记录或 A 版本，值为 22 | 固定输入消费不成立 |
| load/select，再恢复缩小选择 | 仍读取 B；Dataset 创建期间 provider 调用为 0 | 离线自动重选也不等于消费冻结 A |
| 再经 Gateway 查询 A | 身份与结果不变 | 旧版本未改写，问题位于 Dataset 桥接 |

自动装配可能产生新的标准派生版本，因此不要求其 hash 等于手动 publish 的 B；以公共 manifest 的实际采集记录和回读内容判断。完整身份见 `fixed-a-revision-b-probe.json`。测试通过表示缺口得到重现，**不表示 Dataset 或 S06 验收通过**。

最小复现：

```bash
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest \
  tests/test_input_configuration.py -k '固定A版本' -q \
  --junitxml=/tmp/wealth-os-fixed-a-revision-b.xml)
```

当前预期 A 查询保持 11、自动 Dataset 采用 B 的 22。WealthQuant 补齐桥接后，应按新公共参数改成“指定 A 必须消费 A；缺失 A 明确失败”的正向准入断言，重验 create/load/select、身份和恢复；不能把“继续忽略固定版本”保留为准入条件。

## 真实样本与验收矩阵

已请求归档目录、证券/日期和授权使用范围，未请求 Token 或密钥。仅发现相邻工程默认存储指向 `var/data/warehouse`；目录名、其中的 `real-*` 名称和历史研究文件不证明授权、当前格式或符合有限预算。本轮没有读取该仓库的技术正文、导入旧研究结果、修改原归档或请求真实来源。

续验先固定 TuShare daily_prices、1–2 个证券、已结束的单月 `[start,end)`（至多 31 天）、用途授权及公共计划/版本。原归档保持只读，由公共能力提供有限且完整的归档，不手写 manifest、拆取 blob 或移动私有索引。超出当前 256 条目、单文件 8 MiB、合计 16 MiB 预算时，需要公共有限导出/读取契约，不能直接扩大限制。真实修订需另一份可追溯的真实观察，不能手工改价格伪造。

下表是**未执行的续验要求**：

| 场景 | 必须证明 | 入口 |
| --- | --- | --- |
| 正常来源→输入→回读 | 来源 revision、计划、精确依赖版本、配置 hash、Dataset/选择和源码环境固定；直接 Python 与平台身份及值相同 | 现有准备表单 → ProgramRun/Worker/沙箱 → 冻结 → 公共 Dataset/Query/readiness |
| 真实修订 | A/B 均有真实观察；旧配置/结果继续使用 A，新准备/配置明确采用 B，不自动替换 | 同一 Gateway，新运行和新配置 |
| 来源失败 | 来源停用/政策 revision 变化或归档缺失时失败，不登记成功引用、不泄露凭证或路径；区分旧事实回读和新来源准备 | 同一 API/Worker 负向流程及错误页 |
| 恢复 | 恢复原计划或明确创建新运行；尝试和新旧身份可追溯，旧终态/结果不改写 | 既有重试、计划恢复和新输入冻结 |
| Chrome | 正常/修订/错误/恢复真实交互；只读权限、键盘/焦点、1440×900 与 390×844、console，截图绑定同一运行 | 按[测试指南](../development/testing.md#前端图形化测试)使用 Use Computer/Chrome 插件与 Chrome |

最小 Dataset 可先无 Feature/Label，但显式 Universe 所需交易日历也必须真实、授权并固定；选入复权特征/标签时再准备其依赖。不以模型、完整研究治理或投资业务为前置，不用自然日、合成日历或空表补齐。

## 缺口与下一可开始轮次

| 缺口 / owner | 精确交付 | 阻断及解除证据 |
| --- | --- | --- |
| INPUT-G01 / WealthQuant | 具名精确 DataVersion 集合到 Dataset 公共桥接；定义/参数、选择、历史/as_of 随身份冻结；完整实际来源链；缺失、历史不足和不支持组合的稳定公共错误；不自动重选或采集 | S04 Dataset、S05 真实 readiness、S06 完整输入。A/B 探针指定 A 必须为 11 且来源为 A；缺失 A 不得用 B 兜底；load/select 保持 |
| INPUT-G02 / WealthOS，依赖 G01 | 复用 Worker 准备/授权交易日历及所选依赖，精确版本跨受管目录消费；冻结和接收前复验来源/政策/权限，消费公共 readiness/require_ready | 补 S04/S05 后续 S06；真实依赖版本、ProgramRun 绑定和不可忽略的公共质量阻断 |
| REAL-G01 / 验收输入提供方 + WealthOS | 指定授权真实归档、证券/日期、用途授权、当前公共格式、计划/版本及真实修订观察 | S06 正常/修订/真实来源失败。当前等待输入，目录存在不能当准入证明 |
| Chrome / 本机环境 | 手动解锁后按测试指南续验；Use Computer 刚报告 Mac 锁定、自动解锁失败，已发出请求 | S05 图形化、S06 真实场景；当前无成功截图或浏览器断言 |
| PREP-G01/04、FD-G01/02/03 / 前序 owner | 在线凭证/预算、非空政策解释、全局发现/大解码等沿用前序契约；有限离线真实归档不自动解除 | 仅阻断涉及的范围。需要在线取得样本时先补 PREP-G01，不将密钥放入输入或直接开放沙箱网络 |

下一主线仍是 **补全 OS-P02-S04**，随后补 S05 的真实 Dataset readiness 和 Chrome，再续 S06。可先在 WealthQuant 工程按本轮探针补 INPUT-G01；WealthOS 复用唯一 Gateway、0135 配置/准备关联及同一 ProgramRun/Worker。INPUT-G03 因子桥接按 P03-S02 独立验收，当前不宣布下一阶段已具备全部前置。

## 验证范围

本轮 177 项相关 API/架构测试及 12 项源码开发测试通过，无失败、错误或跳过；覆盖准备、固定浏览、冻结配置、来源检查、Gateway、源码身份、消费清单和包架构。独立运行与相关回归的 A/B 身份和值完全一致。源码装配校验、Ruff、消费清单、项目 policy、Junit 零跳过与文档链接/差异检查通过，原始命令与结果见机器证据。

425 个开工变更中 419 个文件保持原 hash，另 6 个仅为本轮测试、消费清单和当前文档的已登记调整；323 份历史文档/证据、7 项依赖/政策保护输入未变。没有修改生产实现或 UI，没有新增 Worker、接口、ORM、迁移或技术 writer，没有启动临时服务或修改用户数据库。

真实行情、真实修订、实际 Dataset 质量和完整 HTTP→Worker→Dataset→Chrome 链路均未验证；本轮未重跑完整 API/Web/真实 PostgreSQL 阶段出口，不沿用历史结果填充验收。未执行线上来源调用或非开发发布，既有 npm 风险门禁继续有效。
