# OS-P01-S10 源码运行时附件

核验日期：2026-10-24。当前结论、输入身份与限制以[源码运行时](../../wealth-os-source-runtime.md)和
[机器证据](../../wealth-os-source-runtime-evidence.json)为准。这里保留实际运行记录，不授予非开发发布准入。

| 验证 | 原始记录 | 结果 |
| --- | --- | --- |
| editable 来源、依赖锁与公共风险样本 | `source-runtime.json`、`development.txt` | 同一源码摘要，源码开发检查通过 |
| API 全量、Ruff、mypy | `api-tests.xml`、`api-tests.txt`、`ruff.txt`、`mypy.txt` | 692 项通过，0 失败、0 跳过；235 个文件类型检查通过 |
| PostgreSQL 运行专项 | `postgres-tests.xml`、`postgres-tests.txt` | 95 项通过，使用本轮专用数据库中的临时 schema |
| 源码测试镜像 | `test-image-build.txt`、`container-api-tests.xml`、`container-api-tests.txt` | 镜像构建和 15 项专项通过，无网络及只读源码挂载；未把它算作全量 Compose 验收 |
| Web | `web-lint.txt`、`web-typecheck.txt`、`web-tests.txt`、`web-build.txt` | 48 个文件、218 项测试及 lint、类型、构建通过 |
| policy 与迁移守卫 | `policy.txt` | 本轮旧断言迁移及其余现有门禁通过；不是 npm audit 通过声明 |
| 真实隔离和恢复 | `isolation.json`、`recovery.json`、`source-drift.json` | 资源/取消/回收、原引用恢复、有限重跑与同 commit 内容漂移拒绝通过 |
| HTTP/Worker 最终闭环 | `final-smoke.json` | 最终 profile 提交、平台 Worker 执行、保存与公共 reader 回读成功 |
| Chrome | `browser-cases.json`、`chrome-desktop.png`、`chrome-mobile.png` | 实际 Chrome 操作与双视口；截图是浏览器完整页面原图，包含固定侧栏的滚动位置 |
| 最终 profile Chrome 补验 | `browser-final-recheck.json`、`browser-final-console.json`、`chrome-final-desktop.png`、`chrome-final-mobile.png` | 解锁后在最终 profile 重新提交、成功、原始回读与双视口通过；正常控制台无错误/警告 |
| 旧入口 | `legacy-entry-checks.json` | 四类旧 Quant Job 在当前未准入能力下返回 409 |
| 依赖风险 | `npm-audit.json`、`npm-audit-gate.txt` | **门禁失败**：4 moderate、1 high，登记过期且新增未登记项；未放宽 policy |
| 清理 | `cleanup.json` | 仅结束本轮专用进程和 PostgreSQL/Redis，删除临时凭证；既有开发服务未动 |

宿主核心命令使用 `infra/quant-development/.venv/bin/python`，Python 检查的工作目录为 `apps/api`：

```bash
./scripts/wealth-os-ci development
./scripts/wealth-os-ci policy
../../infra/quant-development/.venv/bin/python -m ruff check .
../../infra/quant-development/.venv/bin/python -m mypy app
../../infra/quant-development/.venv/bin/python -m pytest -q tests --junitxml=<验收目录>/api-tests.xml
```

PostgreSQL 专项对执行、Worker、隔离、结果、恢复、控制台和源码运行时测试设置
`WEALTH_OS_EXECUTION_TEST_DATABASE_URL`，每个 fixture 使用独立 schema 并销毁。源码镜像以
`infra/docker/api.Dockerfile` 的 `test` target、相邻 `wealth_quant` build context 构建，
专项运行 `test_quant_source_development.py`、公共风险值对比和目录身份冻结测试。
完整 `wealth-os test verify`、远端 Actions 与容器内 Worker 的 Docker 接线未执行。

真实探针从仓库根目录运行；恢复使用本轮独立 Redis 的 DB7：

```bash
infra/quant-development/.venv/bin/python scripts/probe_program_run_isolation.py <验收目录>/isolation.json
infra/quant-development/.venv/bin/python scripts/probe_program_run_recovery.py \
  --broker-url redis://127.0.0.1:56391/7 --output <验收目录>/recovery.json
npm run lint --workspace web
npm run test --workspace web -- --reporter=dot
npm run build --workspace web
npm run typecheck --workspace web
```

源码漂移仅修改临时副本，真实只读子容器拒绝后删除副本。原相邻工作树未编辑。
初验 Chrome 的 profile 与最终 profile 因最后一项后端错误分类修复而不同；前端和量化源码身份相同。
最终后端经全量与真实闭环复验，解锁后又在 Chrome 使用最终 profile 新提交并验证原始结果与两个视口。
`cleanup-final.json` 记录补验专用服务的清理；原取消/重试、越权和投影修复证据保持不变。
附件不包含登录 token、租约 token、测试凭证或私有环境文件。
