# OS-P02-S05 就绪、质量与血缘补全

**OS-P02-S05 已完成。** 真实 Worker 和无头 Chrome 双视口均已通过。接下来是 OS-P02-S06 真实数据闭环验收。详见[机器记录](wealth-os-input-readiness-completion-evidence.json)。

## 身份和前置

开工核对 S04 的 121 项审阅输入和 99 项制品，全部匹配；保留 WealthOS 已有 244 个和 WealthQuant 已有 34 个变更文件。分支 `feat/wealth-quant-integration`、HEAD `79efe801a41ed778827ab2c166af87fbd868676e`，未创建 commit，未覆盖相邻工程的开发内容。

开发仍直接使用相邻 editable WealthQuant 0.2.0，commit `5bb0d25a77b575b91a6316d698c1b6b94fd97293`。开工源码摘要为 `67572b77c3c469d75c756153799560f86da73823b1597011681870c9fd4a6f1a`；期间观察到相邻工程的其他研究代码变更，当前验证摘要为 `9d35296298019975d303c168d6c43b4ae2169cd8b9fd68c0fd95ad97f3e18d34`，2348 文件，运行身份 `sha256:55bf04c86f49d42a3aaf45c7bcfd1ac52fa88309002ecebf3bfaf5dfabb839b6`。本轮没有修改 WealthQuant，按新身份重建输入，未沿用 S04 的运行准入结论。开发锁仍为 `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868`。历史 a6/0.2.0 wheel 仅作归档核对，不是开发前置。

## 交付和职责

| 能力 | 本轮交付 | 边界 |
| --- | --- | --- |
| 冻结质量策略 | 新 `input-configuration/v3` 冻结公共标准策略或标准策略加完整历史要求及 `policy_hash` | 阈值来自公共 `ReadinessPolicy`；请求不能提供 force、绕过或临时阈值。旧 v1/v2 保留原文，不回填伪策略 |
| 就绪和质量 | 唯一 Gateway 的 `inspect_dataset` / `require_dataset_ready` 调用 `Dataset.verify/read/readiness`、`ResearchReadiness.require_ready` | 原样投影 year、feature、expected、available、missing、not_known、duplicate、coverage、排除、阻断和警告；不计算综合覆盖率，旧聚合字段保持 null |
| 质量作用范围 | 固定 Dataset 的所选股票池与特征 | 标签只显示公共值/状态，不进入此门禁；通过不证明标签成熟、全市场完整或历史 PIT。当前重述警告始终可见 |
| 血缘 | Dataset manifest 的完整有界版本/来源链、直接边，以及实际组成项读取记录 | 内容验真覆盖 Dataset 组成项及根来源分区；未逐份回读所有上游正文。技术身份不替代授权 |
| 实际运行 | 新 `dataset.check` 经原 ProgramRun、outbox、队列、Worker 和无网络沙箱验证固定输入 | API 提交前和 Worker 消费时都调用公共门禁；只读挂载 Dataset，返回宿主验证回执，不运行模型/策略、不保存另一份质量事实 |
| 影响查询 | 按 owner + domain_run_ref 查询实际 `dataset.create` / `dataset.check`，区分生产者准备运行 | 本人配置与消费运行分别分页；不伪造模型/策略消费者，不提供全局影响结论。0137 只增加表达式索引，不新增技术表 |
| 恢复 | 来源/归档/权限失败时撤下缓存结论；准备新版本、另冻配置、重新检查 | 真正数据修复产生新计划/引用/配置/Dataset；原字节恢复只恢复可用性，不修改旧身份或终态，不丢弃问题样本来通过门禁 |

所有量化公式、质量判断、股票池/特征/标签计算、Dataset 内容身份与技术 writer 继续由 WealthQuant 公共契约提供。WealthOS 只拥有策略选择与冻结、授权、资源装配、运行、审计、分页和展示。

## 接口与资源边界

- GET `/api/v1/data/input-configurations/{id}/inspection?cursor=&run_cursor=&limit=20`：配置与运行游标独立；每页最多 20、Web 为 10。
- POST `/api/v1/data/input-configurations/{id}/readiness-checks`：幂等提交输入验证。缺少 Dataset、旧配置无冻结策略或质量未就绪拒绝派发；只读、失活、失权、来源变化、源码漂移均失败关闭。
- `dataset.check` 运行绑定配置 hash、完整冻结快照、Dataset、受管命名空间与策略 hash；结果另验证精确身份。派发前和成功接收时复核全部依赖授权；失权不登记成功审计。
- 沿用 256 目录项、单文件 8 MiB、总 16 MiB、无符号链接/特殊文件的受管限制。每组成项最多 62 行/8 MiB，来源最多 64 版本、64 记录、128 边，投影最多 128 KiB。本人配置扫描最多 100 个、每个 32 KiB；运行 SQL 只取本页及一条续页判断记录。

页面入口保持“标准数据 → A 股日行情 → 输入配置与冻结 → 检查就绪、质量与血缘”。新增冻结策略、逐项检查、公共阻断/警告、组成项与标签边界、本人实际运行分页，以及“验证固定输入”。运行控制台识别输入验证并展示回执，不按风险结果渲染。

## 验证依据与局限

最终命令、计数、原始输出、Chrome 图像与未验证项目统一保存在[机器记录](wealth-os-input-readiness-completion-evidence.json)与本轮证据目录。旧 S04/S05/S06 原始机器证据不改写，也不冒充本轮通过结果。

真实样本继续使用用户已授权的 TuShare 四类固定归档，000001.SZ、2026-09-21 至 2026-09-24，未重新在线采集。按本轮源码重新发布并构建三项特征：公共检查均为 3/3、缺失/尚不可知/重复均为 0。公共标准策略通过；同样窗口的完整历史策略因 current_restated 阻断，HTTP 409 且没有新增验证运行。成功验证任务实际经过只读挂载，固定 Dataset 的技术字节保持不变。此样本只有三条截面，不能扩大为市场数据质量或投资可用性结论。

缺失恢复另用明确标记的合成公共线报文验证：指标缺失 → 质量拒绝且不派发 → 同一证券/日期窗口的新计划与新 Dataset 通过，旧输入仍保持阻断。该合成更正不代替 S06 的真实数据更正。

保留本轮首次标签构建失败：旧真实日历归档的上限为 2026-10-24，新配置截止时点已到 11 月，公共标签装配要求的扩展日历未被覆盖，库明确拒绝。本轮真实正例只验收股票池与特征，未缩短选择窗口或伪造日历。S04 原截止时点的三行标签证据仍有效于其原身份；新截止时点的真实标签需先补齐公共依赖，不能宣称已验收。

## 2026-11-03 实现与首次验证

| 检查 | 结果 |
| --- | --- |
| API 当前集合 | 832 个唯一用例全部有通过结果，0 失败/错误/跳过；首次三组全量 829 例中的两个夹具错误保留原始输出，修正后完整复验该文件 10 例，并新增 3 例命名空间边界；与最终 collect-only 集合逐项核对，另对历史提示复验 2 例。不是宣称首次全量即绿色 |
| PostgreSQL | 两个目标文件 20 例通过，0 跳过；每例独立 schema；0136↔0137 两次往返、旧配置原字节和最终 Alembic check 通过 |
| WealthQuant 独立公共契约 | 46 例通过，0 跳过；含固定输入、Dataset 恢复、readiness 及架构；1 条 pytest 缓存目录沙箱警告，未改库代码 |
| Web | 52 文件、255 例通过；ESLint、TypeScript 和 Next.js 构建通过。运行终态会刷新消费索引 |
| 静态与契约 | API Ruff、mypy 260 文件、OpenAPI/生成类型、editable 开发门禁、policy、唯一 Gateway 与消费盘点、Junit 零跳过通过 |
| 真实运行与权限 | 标准/严格策略公共检查与 HTTP 逐项一致；实际 Worker 只读执行和字节保留；本人只读 200、提交 403、跨账号配置/运行 404、非法游标 422；缺失归档返回既有 409，原字节恢复后同一 ID/质量结论重新通过 |
| 依赖审计 | **既有发布门禁未通过**：登记在 2026-09-15 到期；当前 npm 报告 15 moderate、1 high，共 16 项，包含未登记项。本轮保留清单、锁与风险政策，不扩大为依赖升级或风险接受 |
| Chrome | **未验证**：Use Computer 多次明确报告 Mac 锁定，自动解锁因物理输入暂停；已发送手动解锁请求。没有本轮成功截图、真实布局、键盘、移动视口、浏览器 console 或 UI 故障恢复证据；不借用 S04 截图，也未用终端浏览器替代 |

独立 QA 使用 API 8114、Web 3114、专用 PostgreSQL/Redis 与队列，既有开发容器未改写。完整归档已字节一致复制至 `var/data/wealth-quant/acceptance/os-p02-s05-20261103`，两个真实 Dataset 经公共 API 重新打开并验真，标准/严格检查及来源身份与 HTTP 相同；旧归档不改写。首次独立环境供当时验收使用，2026-11-23 续验使用新建的独立环境。

## 2026-11-23 无头 Chrome 验收

2026-11-23 用户确认改用无需解锁的方式后，Playwright 驱动无头 Google Chrome 157.0.8103.79，在独立 development 环境完成 1440×900 与 390×844 两种视口验收。 在 `http://127.0.0.1:3115/data/assets?item=cn_a_daily_bars&feature=inputs` 登录，打开本人固定配置，检查就绪、质量和血缘，再用键盘提交验证，进入运行详情查看回执。[执行记录](evidence/os-p02-s05-readiness-completion/chrome-headless-20261123/headless-browser-report.json)

- 真实三项特征均为 3/3，逐项质量与 WealthQuant 公共 API 一致。完整历史策略显示阻断且提交返回 409，未构建输入显示未评估。[公共对照](evidence/os-p02-s05-readiness-completion/chrome-headless-20261123/headless-public-comparison.json)
- 归档暂不可用时，页面撤下旧就绪结论和验证按钮。首次浏览器验收发现 409 错误页没有重新检查入口。本轮已增加「恢复后重新检查」，恢复原字节后可通过该入口重新核对同一 Dataset。消费运行可向前翻页并返回。只读账号切换后仅显示本人配置，提交返回 403，读取其他账号的配置和运行返回 404。
- Enter 触发真实 `dataset.check`，等待时按钮禁用，Worker 成功后页面展示冻结策略回执。运行前后 Dataset 技术文件字节一致。[运行回执](evidence/os-p02-s05-readiness-completion/chrome-headless-20261123/browser-worker-receipt.json)
- 390 像素移动视口无整页横向溢出，质量表可独立横向滚动。受控的归档故障产生预期的 HTTP 409，未观察到其他浏览器错误。组件回归、Web lint、类型检查与构建通过。[桌面截图](evidence/os-p02-s05-readiness-completion/chrome-headless-20261123/desktop-quality.png) · [移动截图](evidence/os-p02-s05-readiness-completion/chrome-headless-20261123/mobile-quality.png)
- 当前源码环境为 `sha256:c727b28448feb7f6cc2472f05298c46fe6f8362e54abe232ff4b960ea8a6e440`，按其重新装配真实归档。就绪与输入检查 API 的 32 项定向测试通过。已保存本轮真实运行所用的技术目录并重新打开验真。[归档清单](evidence/os-p02-s05-readiness-completion/chrome-headless-20261123/headless-archives.json)


## 下一轮精确输入

下一轮为 OS-P02-S06 真实数据闭环验收，开始前必须确认本轮机器记录的最终状态并重新核对实际源码身份。消费 v3 冻结策略、0136 Dataset 绑定、0137 本人消费索引、真实三特征 Dataset、明确历史阻断及原字节恢复证据，复用唯一 Gateway 和平台 Worker。

S06 必须取得明确授权、同证券同窗口的真实新观察或更正材料，产生新公共计划、授权引用、配置与 Dataset，证明固定 A 不重选 B、旧运行不改写，并在 Chrome 验证恢复。两次同值观察、合成修复或文件恢复均不能充当真实价格修订证据。新截止时点需要标签时先补齐公共扩展日历；research/deployable 的额外证券/名称/停复牌依赖仍只阻断相应选择。INPUT-G03 因子桥接属于 P03-S02，在线凭证与非开发发布单独验收。
