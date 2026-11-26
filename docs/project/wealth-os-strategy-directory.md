# OS-P04-S01 策略目录与版本

策略目录位于「量化分析 → 策略目录」。管理员在本地安装单模块策略制品。研究员、操作员和管理员可以登记已验真的制品，查看入口、参数默认值、需要的 Dataset 名称和摘要，并启停本人版本。只读账号可以查看自己的已登记版本。

## 前置证据

复核 P03-S01 至 S07 的 52 个验收文件、622 个归档文件及各轮证据摘要。WealthOS 从干净的 `feat/wealth-quant-integration` 工作树开始，基线为 `c46b61f24ed279c2cd3dc510edf2f62b5aa06bb1`。

本轮按 `infra/quant-development` 使用相邻 `wealth-quant` editable 源码。实际 commit 为 `5bb0d25a77b575b91a6316d698c1b6b94fd97293`，保留了相邻工作树原有的 62 个改动路径。锁定的 `uv.lock` 与 2,358 个源码身份文件的摘要见[机器证据](wealth-os-strategy-directory-evidence.json)。使用当前源码环境生成并重新解析公开技术引用。

## 安装、登记与加载

| 环节 | 约定 |
| --- | --- |
| 管理员安装 | `wealth-os.strategy-package/v1` 声明名称、版本、名称展示、同步函数入口、源码 SHA-256、标量参数默认值和 Dataset 槽位名称。制品源码独立存放，支持一个 Python 文件，依赖来自当前已锁定环境。 |
| 存储 | `STRATEGY_PACKAGE_ROOT` 指向绝对目录，路径各级使用真实目录。装配用户写入，API 只需读取。目录按回执 SHA-256 寻址，原子安装，重复相同安装返回同一制品 ID。文件、清单和目录条目均有上限。 |
| 入口解析 | 核验源码原始字节后，从私有临时副本加载模块，解析本地定义的同步函数和单个位置参数。复用唯一 Gateway 调用公开 `StrategyIdentity.from_strategy().to_ref()`，库自有技术哈希算法。 |
| HTTP 与页面 | 页面只提交 `artifact_id`。HTTP 校验受管制品、回执和当前源码环境，登记后保存固定引用。API 不加载模块。 |
| 归属与启停 | 0139 保存本人、策略名/版本、制品 ID、固定回执与启停修订号。相同登记幂等，同名同版本更换内容返回 409。启停用修订号拒绝过期操作并同事务记录审计。重新启用前重验制品。 |
| 消费授权 | 宿主 `StrategyVersions.resolve` 先核对所有权、权限、启用状态和回执，加载时再次核对同一技术引用。禁用发生后，后续加载会被拒绝。已登记回执留存供核对。 |
| 旧能力 | 已有量化项目、实验、策略历史和采用记录继续由原入口维护。新目录只登记受管制品。旧记录进入新目录前须按同一制品流程登记，计划后续轮次按实际消费迁移。 |

管理员安装和复验会执行受信任模块的顶层 Python 代码。因此仅使用管理员审核过的源码。API 和浏览器只承担目录与授权，目前没有上传入口。安装和加载验证不调用入口函数正文。WealthQuant `strategy.catalog` 是不可变技术目录，WealthOS 持有自己的归属与启停状态。本轮使用公共 `StrategyRef`，待有实际运行证据时再形成 WealthQuant 的 `FrozenStrategy`。

从 `apps/api` 运行以下命令，使用既有开发源码虚拟环境。示例目录可替换为本机受管绝对路径，在容器部署时给 API 挂载同一目录。

```bash
export STRATEGY_PACKAGE_ROOT=/private/tmp/wealth-os-strategy-packages
../../infra/quant-development/.venv/bin/python -m app.strategy_package_cli install \
  --manifest tests/fixtures/wealth_os/strategy_package/manifest.json \
  --source tests/fixtures/wealth_os/strategy_package/strategy.py
../../infra/quant-development/.venv/bin/python -m app.strategy_package_cli verify \
  --artifact-id '<安装输出的 sha256:…>'
```

在 `/quant/strategies` 选择「持有示例 · 1.0.0」，可核对 `decide(context)`、`market` 槽位和 `lookback_sessions = 20`。登记、回读、禁用、恢复和重新启用均可在页面完成。示例入口只引用 WealthQuant 公开 `hold`。

## 验收范围与下一轮输入

Chrome 使用隔离的本地 PostgreSQL、Redis、API 和 Web，原平台 Worker 监听同一验收队列。验证桌面和移动页面，以及启停、受管文件暂时缺失、错误重试和只读账号。本轮未产生策略 ProgramRun。API 定向 89 项、同轮 PostgreSQL 回归 4 项、Web 271 项均通过。额外 API 全量回归已结束，尚无全量通过结论。完整结果见[验收记录](wealth-os-strategy-directory-evidence.json)。

OS-P04-S02 可以使用本轮的 `strategy_version.id`、启停修订号、`artifact_id`、公共 `StrategyRef`、P01 执行环境 ID、参数默认值和 Dataset 槽位名称。对每个槽位选择已授权的固定 Dataset 和来源，并接收参数覆盖、种子、逻辑时间和只读组合上下文。预检需区分计划参数与实际冻结快照，拒绝缺失绑定、越权、禁用、制品漂移或环境错配。

真实 Runner、Worker 结果和重现性属于 S03 及后续轮次。S01 当前公开策略身份契约通过，未发现阻断 S02 开工的库侧缺口。若 Runner 的只读输入或固定结果语义存在缺口，由相应轮次交 WealthQuant 公共契约实现。非开发 wheel、部署挂载策略和不可信代码隔离未验收。
