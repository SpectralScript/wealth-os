# OS-P02-S01 来源能力目录附件

日期：2026-10-24。结论、缺口与下一轮输入见[交付记录](../../wealth-os-source-capability-catalog.md)，
完整绑定见[机器证据](../../wealth-os-source-capability-catalog-evidence.json)。
原始记录使用真实 editable 源码；不授予在线来源执行、数据准备或非开发发布准入。

| 验证 | 原始记录 | 含义 |
| --- | --- | --- |
| 前置与源码 | `starting-worktree.json`、`source-final.json`、`development.txt` | 开工保留 104 项未提交变更；源码、锁、保留 wheel 及 S10 原始证据不变 |
| API 全量 | `api-tests.xml`、`api-tests.txt` | 701 项通过，0 失败、0 跳过；包括新增公共目录契约与旧 wheel 拒绝断言 |
| 类型与风格 | `ruff.txt`、`mypy.txt` | 后端风格与 235 个文件类型检查 |
| Web | `web-tests.txt`、`web-lint.txt`、`web-typecheck.txt`、`web-build.txt` | 48 个文件、222 项测试；目录、单位、权限、启停提示和焦点恢复 |
| 契约与架构 | `policy.txt` | OpenAPI/生成类型、唯一 Gateway、M6.15/17/18A/B、消费清单、状态目录与现有守卫 |
| 实际目录 HTTP | `http-catalog-initial.json`、`http-catalog-final.json`、`http-negative.json`、`http-source-unavailable.json` | 35/116/3 真实元数据；401/403、未准入 probe 503、失效源码目录 503 |
| 平台 Worker 回归 | `worker-risk-regression.json` | 最终 profile 的真实提交→现有 Worker→受限 Linux arm64 容器→保存→原引用读取 |
| Chrome | `browser-cases.json` 和 `chrome-*.png` | Use Computer 操作真实 Chrome；截图为浏览器原图，双视口尺寸与完成状态以用例记录为准 |
| npm 风险 | `npm-audit.json`、`npm-audit-gate.txt` | 门禁失败：4 moderate、1 high，与 S10 一致；登记过期及未登记项未放宽 |
| 清理 | `cleanup.json` | 本轮专用进程、数据库与 Redis；临时会话与凭证文件清除 |

Python 检查工作目录为 `apps/api`，解释器为 `../../infra/quant-development/.venv/bin/python`。

```bash
./scripts/wealth-os-ci development
./scripts/wealth-os-ci policy
../../infra/quant-development/.venv/bin/python -m pytest tests --junitxml=<验收目录>/api-tests.xml
../../infra/quant-development/.venv/bin/python -m ruff check app tests
../../infra/quant-development/.venv/bin/python -m mypy app
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
python3 scripts/verify_wealth_os_ci.py audit
```

HTTP 与 Chrome 使用本轮独立 PostgreSQL（55493）、Redis（56393）、API（8111）和 Web（3111）。
数据库从当前 Alembic head 新建，仅保存一次性来源配置和测试账户；没有操作既有开发/生产库。
没有运行完整 Compose、容器全量 API 测试、远端 Actions 或 Linux amd64；这些不由本轮本机结果代替。
不归档会话 token、加密密钥、临时环境文件、来源凭证或 Worker lease。
