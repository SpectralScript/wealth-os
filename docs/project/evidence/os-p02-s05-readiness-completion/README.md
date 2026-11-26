# OS-P02-S05 本轮证据

本目录保存 2026-11-03 的实际命令输出、首次失败与修正复验、源码/前置身份、公共检查、真实 HTTP/Worker 回执及归档字节证明。

- `api-final.json` / `api-final.xml`：当前 832 个唯一用例的最终通过集合，逐项对应 `collected-tests.txt`；首次三组全量 829 例及两个夹具错误保留在 `api-shard-*` / `api-verified.*`，完整修正复验为 `readiness-final.*`，新增边界为 `namespace-guard.*`，历史提示复验为 `history-notice-final.*`。不隐藏首次失败或跳过用例。
- `postgres-final.*`：独立 schema 的 20 项数据库契约；`postgres-migration.*` 为一次性数据库两次升级/回退及零漂移。
- `quant-tests.*` / `direct-real-readiness.json`：独立公共库契约及真实固定 Dataset 的逐项对照。
- `qa-check-final-code.json` / `qa-check-final-code-byte-preservation.json`：最终宿主 adapter 的实际 Worker 回执、只读执行与字节不变；此前运行仍保留。
- `qa-history-gate-rejection.json`、`qa-http-permissions.json`、`qa-availability-*`：公共历史阻断、权限拒绝和可逆故障恢复。
- `development-final.txt`、`policy-final.txt`、`api-ruff-final.txt`、`api-mypy-final.txt`、`web-*`：实际开发装配、静态、前端测试及构建；`npm-audit.json` 和 `dependency-audit-final.txt` 记录仍未通过的既有发布审计。
- `persistent-archives.json` / `preservation-final.json`：完整技术目录副本、公共重新打开、旧输入与依赖锁/风险政策保留。实际数据在项目受管 var 目录；这里不复制技术 writer。

Chrome 尚未验收：Use Computer 多次报告 Mac 锁定且自动解锁因物理输入暂停。没有本轮成功图像、视口/键盘/console 断言；没有用历史图片或终端浏览器替代。

独立 QA 暂保留以便手动解锁后续验。认证信息仅保存在本机 0700 临时目录，未归档账号口令、访问令牌、数据库连接串或环境正文。脚本以 `.py.txt` 保存供审阅，不作为生产操作入口。
