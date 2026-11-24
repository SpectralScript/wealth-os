# OS-P04-S02 执行配置与申请

在「量化分析 → 策略目录」选择本人的可用版本并点击「配置执行」。为策略声明的每个 Dataset 槽位选择已保存的固定输入，填写 UTC 逻辑时间与随机种子。可选填参数覆盖和只读组合快照。通过预检后可核对计划与本次实际输入，再提交、刷新并从「我的策略执行申请」回读同一快照。

## 计划与固定快照

| 内容 | 计划 | 本次固定快照 |
| --- | --- | --- |
| 策略 | 本人策略版本 ID 与启停修订号 | 制品 ID、代码 SHA-256、入口、公共技术引用及 P01 源码环境 |
| Dataset | 每个槽位选定的配置 ID 和 Dataset ID | 重新授权的固定 Dataset、技术快照、配置摘要、受管目录键、可知时点、日期窗口和精确来源版本 |
| 参数 | 用户明确覆盖的参数。空对象表示采用默认值 | 合并后的实际标量参数，未知键和不兼容类型被拒绝 |
| 时钟和种子 | 带时区的逻辑时间和显式随机种子 | UTC 时点和 WealthQuant 公开 `Policy(profile="research")` 参数 |
| 组合上下文 | 可空，选填时是用户提交的只读时点快照 | WealthQuant 公开 `PortfolioView` 与库计算的 `view_hash` |

一个槽位给 Runner 传固定 `Dataset`。两个及以上槽位使用具名映射，键必须与 WealthQuant `Dataset.name` 相同。该模式由快照固定。预检通过唯一 Gateway 回读并核对公共 Dataset 的内容、环境身份与可重放性，复用 P02 的本人固定配置和来源授权。可知时点和有效样本范围须在逻辑时间以内。日期范围沿用 Dataset 的左闭右开语义，日期上界按研究交易日所在的上海时区检查。

组合快照仅包含 `as_of`、`positions`、`cash` 和 `exposures`。持仓和现金以十进制字符串提交，避免精度损失。组合时点晚于逻辑时间会被拒绝。示例可以使用 `{"as_of":"2026-11-24T02:40:01Z","positions":{"600000.SH":"0.25"},"cash":{"CNY":"12000.75"},"exposures":{"equity":0.75}}`。本轮接受的是用户提供的研究上下文，真实账本的自动快照由 P07 承接。

## 申请边界与 HTTP 契约

- `GET /api/v1/strategy-applications/datasets` 分页返回本人已物化的候选。预检时再校验版本、来源以及受管制品。
- `POST /api/v1/strategy-applications/preflight` 回传 `plan`、`snapshot` 和覆盖两者的 `snapshot_hash`。预检不持久化申请。
- `POST /api/v1/strategy-applications` 接收同一计划及 `expected_snapshot_hash`。服务端重做预检，拒绝权限取消、版本禁用与修订变化、时点冲突、Dataset 替换、来源变化和摘要失配。
- `GET /api/v1/strategy-applications` 及 `GET /api/v1/strategy-applications/{id}` 分页回读本人记录。0140 将计划与快照保存为独立正文，按本人及摘要幂等登记，同事务记录申请审计。详情重新验真正文摘要。
- 历史回读保留申请时的证据。后续运行用宿主 `StrategyApplications.require_current()` 重验当前授权、制品和原摘要，拒绝漂移。申请属于 WealthOS 业务事实，`submitted` 表示已经登记。它尚未进入 ProgramRun 或队列。

## 验收与后续输入

开工保留 WealthOS 当前分支的 S01 未提交变更以及相邻 WealthQuant 原有变更。校验 S01 归档，并使用实际 editable 源码和开发锁。离线重放 P03 真实样本，既有平台 Worker 完成数据准备和 Dataset 创建。应用通过同一 Gateway 验证四条精确来源绑定，预检组装值与独立公开 Python 契约一致。浏览器在隔离的开发系统使用无头 Google Chrome 验收键盘、焦点、空态、加载、503 重试、时间阻断、申请幂等、权限和双视口回读。API 定向 91 项、独立 PostgreSQL 4 项及 Web 273 项均通过。真实来源撤权后，预检和提交均返回 409，历史快照字节的摘要保持一致。验收步骤、摘要及截图附在[机器证据](wealth-os-strategy-applications-evidence.json)。

**OS-P04-S03 策略执行结果**可使用 S02 的 `application_id`、`snapshot_hash`、计划和固定正文。按当前账户及来源权限调用 `require_current()`，经 S01 的受管入口和唯一 Gateway，在原平台 Worker 与隔离环境装配公共 `Runner`、`Policy`、固定 Dataset 与可选 `PortfolioView`。以本轮实际 Dataset、`hold_demo@1.0.0` 和固定参数为黄金样本，比较直接 Python 与 Worker 的技术身份、信号和授权结果。结果读取与保存按公共契约验收，技术结果缺口归 WealthQuant。验收数据库已回收，归档的申请 ID 用于核对审计证据。下一轮重放同一制品与 Dataset 后，使用当前环境重新登记的申请 ID。

S02 的验收覆盖申请的数据与组合输入契约。策略执行和结果重放已由[S03 运行验收](wealth-os-strategy-runs.md)承接。S02 时点未覆盖 API 全量回归、非开发 wheel/hash、容器出货和真实账本自动快照。
