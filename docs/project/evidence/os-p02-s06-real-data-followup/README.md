# OS-P02-S06 真实归档与 Chrome 续验证据

当前范围见[续验说明](../../wealth-os-real-data-followup.md)和[机器记录](../../wealth-os-real-data-followup-evidence.json)。首次 S06 及 S05 的原始文件保持历史，本目录是收到用户授权、拉取指示和解锁确认后的新证据。

- `baseline.json`、`source-identity.json`、`source-final.json`：开工干净工作树、113/21 项前序绑定、当前 editable 源码及 wheel/锁身份。
- `real-archive-discovery.json`：18 个既有公共目录入口没有枚举到当前 daily_prices，不代表不存在旧格式历史数据。
- `real-acquisition.json`、`real-refresh.json`：两次真实 TuShare 公共采集；标准范围 3 行、每次原始观察 21 行。A/B 来源和版本不同，但所选行情值没有变化，没有制造价格纠错。
- `real-source-configuration.json`、`real-worker-preparation.json`、`real-intake-summary.json`：真实 A 经现有 Worker、无网络沙箱与公共发布后，计划/版本与直接调用一致。取样是独立维护调用，平台在线凭证和采集仍未准入。
- `real-frozen-configuration.json`、`real-input-inspection.json`：仅宿主配置与来源检查；readiness 仍未知、Dataset 未生成。
- `real-query-equivalence.json`、`real-preview.json`：直接公共 Query、Gateway、HTTP 与 Chrome 的同一版本、查询身份、12 字段及 3 行对齐。
- `real-archive-before-failure.json`、`real-failed-run.json`、`real-recovered-run.json`、`real-recovered-inspection.json`、`real-recovery-summary.json`：归档缺失失败无结果，恢复同一字节后 Chrome 重新提交新运行成功，旧终态/输入/配置/结果不改写。
- `real-sample-location.json`：持久保留的完整归档和文件摘要；原始行情位于 Git 忽略的 WealthOS `var/`，未把运行数据混入源码发布。
- `preparation-fixture.json`、`worker-preparation.json`、`frozen-configuration.json`、`input-inspection.json`、`http-*.json`：先行合成样本的宿主与权限检查，不能作为真实来源证据；HTTP 中间回执当时的 Chrome pending 由后续 `chrome-validation.json` 承接，不改写原回执。
- `chrome-validation.json`、`chrome-*.txt/.png`、`chrome-console.json`：真实 Chrome 的空态、未知质量、血缘、错误恢复、只读账号、键盘及双视口。`chrome-mobile-quality.png` 为修正前，`chrome-mobile-fixed.png` 为修正后；这些宿主布局样本是合成数据，`chrome-real-*` 才是本次真实取样。
- `web-lint.txt`、`web-typecheck.txt`、`web-tests.txt`、`web-build.txt`、`api-guards.xml/.txt`、`policy.txt`、`source-development.txt`：本次重新执行的 Web、15 项架构/消费守卫、项目 policy 和源码装配结果。未重跑全量 API/完整 PostgreSQL 用例集。
- `inventory-review.json`、`preservation.json`、`cleanup.json`：唯一 UI 摘要调整、历史/依赖保护及临时服务/容器/账号清理。浏览器已退出、重置视口并关闭本轮标签页。
- `*.py.txt`：实际维护/核对脚本文本供审阅；含临时环境路径，不是平台在线采集入口，也没有新增生产 Gateway 或 writer。

`web-build.txt` 保留工具原始 CR 与行尾空白，其余源码、文档和 JSON 按正常空白规则检查；没有对原始输出做清洗，也没有新增 Git 空白豁免。

S06 的固定 Dataset、真实 readiness、同范围新观察选择和价格修订路径仍未完成。不能因本目录有真实样本、成功运行和 Chrome 截图就解除 INPUT-G01/02 或宣称 P02 完成。
