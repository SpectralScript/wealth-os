# OS-P02-S03 数据准备任务

类型：当轮交付与公共契约边界
状态：开发范围完成，验证记录见机器证据
日期：2026-10-24

本轮交付 TuShare `daily_prices` **已归档原始数据的有限离线准备**：标准数据页选择来源、1—2 只证券和单一月份内的至多 31 天，API 登记冻结输入，现有 ProgramRun、Celery Worker 和 Docker 沙箱调用 WealthQuant 公共准备/发布，成功后登记精确版本的授权引用，沿用 S02 页面回读。在线采集、真实账号权限和任意数据类型没有准入。本轮没有发布依赖切换、提交 commit 或修改相邻 WealthQuant 源码。

机器证据：[wealth-os-data-preparation-evidence.json](wealth-os-data-preparation-evidence.json)。前置记录：[S02](wealth-os-fixed-data-browser.md)、[S01](wealth-os-source-capability-catalog.md)、[S10](wealth-os-source-runtime.md)。原始归档证据保持原字节；当前实现以本轮输入摘要为准。

## 开工核对

- WealthOS：`feat/wealth-quant-integration`，HEAD `4090cd04ba07241b9bd52bcbed1920970d826f40`，起始 220 个未提交文件；逐文件摘要已留存，未清理或覆盖前轮工作。
- S02：81 项输入绑定、44 项交付物摘要在本轮开工时全部匹配。旧 S10/S01/S02 证据不改写。
- 实际依赖：相邻 `../wealth-quant` editable 源码 0.2.0，commit `ca38162e57ecd9d10bb69493542a149aa9c37198`，工作树 dirty；2346 个文件，内容摘要 `7f3d7b1d096c191d93ab9f07ff16f03a0ca916248c9d4b569bc55e94c77068de`，事实契约 v2 摘要 `c2e0a0dc6b5a2955ee5b201f68d4947ed13463573ca90240cfc1d392e5786306`。
- 开发锁 `infra/quant-development/uv.lock` 摘要 `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868`；源码环境身份 `sha256:3c50993b35415bc42eb03d4fd0a675dffde13f6a5798da8eb568796474d6aeb4`。
- a6 历史 wheel：`45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb`；相邻 0.2.0 wheel：`b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1`。本轮重跑静态预检为 38 项声明、1 项动态导出未解析（`providers.optional_dependency_status`），不是开发源码运行失败，也不构成发布准入。

## 分工与准入

| 责任 | 唯一实现与边界 |
| --- | --- |
| 请求、权限、共享意图、幂等、来源撤销 | WealthOS；管理员/操作员提交，冻结 source_id、配置版本、证券、日期、`cache_only`、`current_restated` 与源码环境。API 不打开量化 Workspace，不执行采集或清洗 |
| 范围规划、归档选择、转换、单位、修订和技术发布 | WealthQuant 公共 `Workspace.raw.prepare/read_plan/publish`、`Data.describe`；无平台内算法、IPC/Parquet writer 或私有模块导入 |
| 调用适配 | 唯一 `WealthQuantGateway.prepare_data`；新增模块只作为该 adapter 的内部公共契约映射和黄金样本入口 |
| 运行、资源和恢复 | 同一 ProgramRun/平台 Worker/队列、outbox、租约、attempt、重试与取消；复用 DockerSandbox，无第二套 Worker 或后台服务 |
| 技术计划正文 | 公共 ArtifactStore 保存冻结计划的 JSON 消费包，公共 reader 验真，`RawReadPlan.from_value` 恢复公共值，再用公共 `raw.read_plan` 核对库内原计划。宿主接收日志只保存制品引用和冻结绑定，不复制技术索引或 manifest writer |
| 产品与技术版本的关系 | 显式把产品 `cn_a_daily_bars` 绑定到本轮实际 `daily_prices`；字段从公共版本取得（如 `symbol`），不根据旧产品说明的 `ts_code` 猜测映射 |
| 结果授权 | 0134 为 S02 授权引用增加 `workspace_key`；只保存受管目录选择和精确版本授权，不保存 Schema、分区、原始数据或谱系正文 |

受管原始归档在任务生命周期内不得并发更新或迁移；补充不同归档时须升级来源配置版本并建立新的受管范围。该轮不提供在线刷新或存储迁移入口。

每个冻结范围获得服务端计算的 64 位目录 key；请求不接收路径、凭证、任意来源 endpoint 或 writer 配置。API 查询只从已授权引用取出 key，不能把一个版本 ID 换到另一个受管目录。同一目录经宿主文件锁串行借给沙箱，公共技术文件保持库所有权。上级准备目录必须为 0700，有限叶目录借给容器 UID。来源配置在执行前和结果接收时重验；接收事务锁定来源行，变更或撤销后不会新登记结果。非空配额/使用限制尚未实现时拒绝执行，不能忽略这些策略。停用来源不隐式撤销历史已授权版本。

来源目录的 `execution_admitted=false` 继续表示在线探测/采集未准入；本轮离线准备通过独立的 `data.prepare` 操作目录准入，不能据此打开全部供应商能力。离线准备不解析 `credential_ref`，不读取 Token，也无网络通道。来源配置与受控凭证解析器继续复用；在线路径未来应在宿主授权后按调用注入，不能把 Token 放入冻结请求、日志或制品。

## API、生命周期与预算

- `GET /api/v1/program-runs/data-preparations/options`：当前账号提交资格和已启用的开发/测试 TuShare 来源；只读账号没有提交资格。
- `GET /api/v1/program-runs/environments`：通过 `operation` 区分 `risk.calculate` 与 `data.prepare`；风险表单只选择风险环境。
- `POST /api/v1/program-runs/data-preparations`：`Idempotency-Key`，正文仅 source_id、environment_profile_id、symbols、start、end、shared。202 登记，200 幂等复用；额外路径/凭证/范围字段拒绝。
- 状态、取消、新运行重试、尝试与事件继续使用已有 `/program-runs/{id}`、`/console`、`/events`、`/cancel`、`/retry`。最终结果投影含 plan_id、version_id、workspace_key、历史保真度、行数、源码身份及平台 reference_id。
- 成功后通过现有 `/data/versions/{reference_id}` 和 `/preview` 授权回读。共享意图不同的同版本登记报 `data_access_conflict`，不隐式扩大或缩小既有授权。

首次 Worker 准备后，公共计划消费包和宿主引用日志落盘，再发布标准版本。重试和取消后重新提交沿用冻结范围；已有日志时只能恢复原计划，不重新选择最新归档。发布后接收前崩溃可经原有租约清理和有限 attempt 重试重新执行公共幂等发布；精确授权引用与 ProgramRun 成功在同一数据库事务登记。取消只在确认容器退出后完成，取消不删除已经由公共 writer 保存的技术对象；后续重试可复用，孤立目录由维护者按保留政策处理。

| 项目 | 本轮边界 |
| --- | --- |
| 范围 | 1—2 只 A 股代码；已结束、左闭右开、单一月份且不超过 31 天；最多 2 个原始片段/标准分区、62 行 |
| 目录 | 每个范围最多 256 个条目；普通文件至多 8 MiB，合计至多 16 MiB；拒绝符号链接和非普通文件；准备根目录最多保留 128 个范围，需维护者归档 |
| 公共调用 | `cache_only`，无归档立即失败；`raw_maximum_age=None` 表示显式使用所提供归档，不代表新鲜度认证；历史模式固定当前重述，PIT 查询继续拒绝 |
| 沙箱 | 与风险操作相同：无网络、只读代码与量化源码、256 MiB RAM、1 CPU/10 CPU 秒、32 PID、32 MiB scratch、60 秒墙钟、32 KiB 输出/单文件 RLIMIT、2 个槽位；未提高轻量读取或沙箱预算 |
| 重试 | 2 次尝试，既有瞬态错误白名单、5 秒退避；归档缺失/来源变化/共享冲突不可按原错误盲目重试 |
| 关闭 | `with open_workspace`，公共批 reader 由既有 S02 适配关闭；目录锁 finally 释放；Docker 确认退出并回收后接收 |

`persist_result=false` 是既有风险 DTO 制品开关，本轮不将数据版本伪装成 risk_report。数据技术版本本身已由公共 writer 持久保存，恢复从原 RawReadPlan 发布。运行控制台按操作区分风险指标与数据计划/版本，并提供固定版本回读链接。

## 黄金样本与运行复现

源码入口：`apps/api/app/infrastructure/wealth_quant/data_preparation_fixture.py:create_data_preparation_fixture`；冻结期望：`apps/api/tests/fixtures/wealth_os/data_preparation/expected.json`。样本是明确标记的**合成 TuShare 线报文**，由真实公共 TuShareProvider、RawDataRequest、Workspace.raw.prepare 写入归档；字段转换、成交量换算和标准技术发布均由库提供。没有真实账号/行情、没有网络请求，也不证明真实来源覆盖完整性。

固定输入：fixture-source/配置版本 1，000001.SZ、600000.SH，2026-09-01 至 2026-09-04（不含），仅本人。plan_id `sha256:231687c5d45415198b31427d07c7fb37144d3e783932cf99d544701fa2cf2aea`，标准版本 `sha256:5388d167840272b7b277f29418616a32283fa86ceaecc7f91a74e756b3d32f57`。同一源码/依赖环境生成相同结果。真实 HTTP/Chrome 使用独立临时来源 UUID 和 10 月区间，因此其 key、计划和版本不同，见证据；不把两套身份混用。

维护者须先在服务器计算的范围目录中提供与本轮公开原始管理协议一致、可信且受限的归档，再允许离线准备；未提供时页面明确报归档缺失。样本入口只用于验收，不能作为真实数据导入工具。请求冻结和准备可在 Web 未启动时通过应用用例与 Gateway/Worker 端口运行。

验证命令遵循 [testing.md](../development/testing.md)：新增准备测试、Python 包架构、迁移和全量 API；Web lint/typecheck/Vitest/build、政策/源码开发门禁、真实 PostgreSQL/Redis/Worker/Docker，以及 Chrome 桌面/移动视口的成功、输入错误恢复、归档缺失、只读账号、焦点和结果回读。准确结果与截图见机器证据，不以历史数字代替当前验证。

本轮最终验证：

| 检查 | 结果 |
| --- | --- |
| API 全量（含架构、权限、迁移、黄金样本、恢复、来源限制） | 746 通过，0 失败/错误/跳过 |
| 真实 PostgreSQL 定向运行/准备/恢复 | 71 通过，0 失败/错误/跳过；另在独立数据库验收空库迁移、S02 引用保留、0134 约束及回退再升级 |
| Web | 49 个文件、231 个用例通过；ESLint、TypeScript、Next 构建与新增 UI 结构扫描通过 |
| 开发与政策 | editable/开发锁/公共黄金样本门禁、政策门禁、消费盘点及 JUnit 零 skip 门禁通过；34 个 Gateway 方法、53 个命名调用、10 个准入、24 个旧端口阻断 |
| 真实闭环 | Redis → 同一 Celery Worker → 无网络 Docker → 公共准备/发布 → 精确授权引用 → 6 行回读；取消/冻结输入新运行重试成功；风险保存/回读回归成功；10 个实际 HTTP/运行负向场景通过 |
| Chrome | 临时 `http://127.0.0.1:3113`，1440×900 与 390×844；校验修正、排队取消、冻结输入重试、回读、归档缺失恢复、只读/私有空态、焦点返回和未支持产品深链通过；最终构建重跑成功，控制台 0 错误/警告 |
| npm audit | **发布门禁未通过**：既有 5 项（4 moderate、1 high），风险登记 2026-09-15 已到期，另有未登记包/advisory；本轮包清单、锁与风险政策均未改变。不能声称完整 Web CI 或发布全绿 |
| 清理 | 本轮临时进程、容器、账号与私有验收目录已清理；Chrome 退出并恢复视口，两个验收标签页回到 about:blank；未修改用户持久数据库 |

未验证在线供应商/真实凭证和真实数据完整性、非受管大命名空间与大数据压力、存储迁移或并发修改归档、PIT 数据桥接、完整容器化 API/Worker 部署、非开发环境及发布。CPU/RSS 与退出回收来自既有宿主审计；未新增资源监控页。额外来源限制与股票池/因子/标签配置不因本轮完成而获得准入。

## 外部缺口与阻断轮次

| ID | owner / 缺口 | 阻断与当前处置 |
| --- | --- | --- |
| PREP-G01 | WealthOS：真实来源授权、受控凭证注入与有限出网/供应商预算尚未验收 | 阻断在线 `ensure/refresh`、真实来源准备验收和生产来源接入；S03 只准入无网络 cache_only，不自动调用控制面探测或解析凭证 |
| PREP-G02 | WealthQuant 公共契约：计划恢复 ID 的独立字符串构造入口未公开 | 本轮通过公共 RawReadPlan 消费包与公共制品 writer/reader 完成恢复，不导入 `_core`。阻断未来只携 plan_id 字符串、跨存储恢复的简化接口；在对应跨环境迁移轮前提供公共构造/恢复契约 |
| FD-G01 | WealthQuant：全目录与传递谱系先全量遍历，缺少真正有界入口 | 阻断 S04 自动全量发现、大命名空间、任意外部谱系；S03 限制每范围的小受管命名空间与可信有限图，不复制技术目录 |
| FD-G02 | WealthQuant/宿主：任意大正文解码与查询的资源准入 | 阻断 S04/S05 任意大版本的 API 轻量读取；沿用 S02 8 MiB/2000 行/512 KiB 响应预算，准备走既有沙箱，不能提预算绕过 |
| PREP-G04 | WealthOS：非空 quota_policy/compliance_policy 的解释与执行未准入 | 阻断带自定义配额或使用限制的来源准备；当前失败关闭，不要求移除策略来绕过限制。S04 只有在相关宿主约束已实现后才能消费这些来源 |
| PREP-G03 | WealthQuant/对应来源：当前重述不提供历史时点真实性 | 阻断 S04 将本轮版本声明为 complete/as_of 历史输入，以及后续 PIT 模型/策略用途；配置可以明确选择拒绝，真正 PIT 样本和桥接须按公共契约另验 |
| FD-G03 | WealthQuant：部分字段单位/来源原始 schema 未声明 | 阻断对应字段用途和未验证来源类型；浏览保持“未声明”，不得从旧页面字段猜单位或静默补字段 |
| G01 / npm | 发布准入 | 仅阻断首次非开发发布。历史 wheel/候选预检与已有 npm 风险不能由本轮开发证据消除；不改依赖锁或放宽风险政策 |

## 下一轮精确输入

下一可开始 **OS-P02-S04 输入配置与冻结**。输入是本轮证据/冻结样本、S02 授权有界读取、0134 引用模型、唯一 Gateway、同一 ProgramRun/Worker/沙箱，以及当前真实源码和开发锁。先核对这些摘要，不复用已经漂移的执行 profile。

在 S04 范围实现 Universe/Feature/Label/Dataset 的选择、显式配置与冻结，逐个核验实际公共 `discover/prepare` 和 `datasets.create/load 与 Dataset.select` 契约，不恢复旧 Snapshot DTO。产品码、DataSpec、字段、版本、修订与历史模式保持分离。仅使用已准入的小范围、精确版本和授权引用；本轮 current_restated 日行情不能被自动提升为 PIT 输入。若公开配置所需的因子/股票池/历史数据桥接尚未具备，登记为具体公共契约缺口及被阻断的配置/用途；不得在 WealthOS 复制算法或将整个研究、模型、投资业务作为 S04 的前置。
