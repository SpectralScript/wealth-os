# WealthOS 工程基线快照

类型：工程时间点证据与持续契约
状态：`P00-G04-T01 DONE`
最后核验：2026-08-11
机器清单：[wealth-os-engineering-baseline.json](wealth-os-engineering-baseline.json)

## 1. 结论

本切片在不清理、不暂存、不覆盖既有改动的前提下，冻结了当前分支、任务开始前的
未提交变更、语言/工具链、依赖解算与两个 CLI 入口。分支、HEAD、dirty worktree 和
宿主机版本是 `2026-08-11T23:05:59+08:00` 的时间点证据；依赖/容器声明、主 CLI 与
兼容转发器是持续契约，改变时必须同步刷新机器清单并说明原因。

这份快照不把当前 dirty worktree 当成以后必须永久保持的状态，也不声称工程已经绿色。
API 环境阻断、全量测试/构建结果、CI 必过集合和备份恢复分别属于
`P00-G04-T02..T05`。

## 2. Git 时间点快照

| 项目 | 记录 |
| --- | --- |
| 分支 | `codex/scaffold-wealth-os` |
| HEAD | `07b3cab93422b73263715713112657d976dd5d9d` |
| staged | 0 |
| modified | 58 |
| untracked | 104 |
| 总条目 | 162 |
| 条目摘要 | `e219650fb1b6fb0efe76f19170233caacdb28ebea264f358f4e3dbe2d4868c28` |
| 归属 | `P00-G01-T01..P00-G03-T06` 累积工作树，均早于本切片 |

机器清单逐项保存全部 162 个仓库相对路径及 ` M` / `??` 状态，并校验排序、唯一性、
计数和摘要。校验器不会拿这些旧路径与未来 `git status` 比对；这避免后续合法开发被
历史 dirty 快照误判。若要判断当前变更，仍须重新运行
`git status --porcelain=v1 --untracked-files=all`。

## 3. 语言与工具版本

| 工具 | 宿主机观察 | 仓库/容器声明 | 结论 |
| --- | --- | --- | --- |
| Python | `3.9.6` | 两个 Python 项目 `>=3.12`；API 镜像 `python:3.12-slim` | 宿主机不满足项目版本；使用 uv 管理环境或 Compose，交由 T02 恢复 |
| uv | `0.9.16` | 未固定 uv 可执行版本；两个 `uv.lock` 均为 revision 3 | 依赖解算由 lockfile 固定 |
| Node.js | `26.0.0` | Web 镜像 `node:22-slim` | 宿主机只作时间点观察，容器是可复现基线 |
| npm | `11.16.0` | 根 `packageManager` 为 `npm@11.12.1` | 宿主机小版本漂移已登记，不静默视作一致 |
| Docker | `29.6.2` | 本地开发要求 Docker Engine | daemon/构建结果由 T03 验证 |
| Docker Compose | `5.3.1` | 使用 `docker compose` v2 兼容命令 | CLI 可用 |
| Git | `2.50.1 (Apple Git-155)` | 未固定 | 时间点证据 |
| Bash / zsh | `3.2.57` / `5.9` | Bash 执行项目脚本，zsh 为开发宿主 shell | 两入口均有 executable bit |

## 4. 依赖版本

持续契约覆盖根 npm workspace、API、数据 SDK、Web、两个 lockfile、两个 Dockerfile 和
两个 CLI 文件的精确 SHA-256。完整直接依赖版本在机器清单的
`dependency_contract.resolved_direct_versions` 中；关键解算版本如下。

| 范围 | 关键解算版本 |
| --- | --- |
| API | FastAPI `0.136.1`、SQLAlchemy `2.0.49`、Celery `5.6.3`、Pydantic Settings `2.14.1`、pandas `3.0.3`、PyArrow `25.0.0`、Ruff `0.15.12`、Mypy `2.1.0`、pytest `9.0.3` |
| 数据 SDK | httpx `0.28.1`、PyArrow `25.0.0`、Ruff `0.16.0`、Mypy `2.3.0`、pytest `9.1.1` |
| Web | Next.js `15.5.23`、React/React DOM `19.2.6`、TypeScript `5.9.3`、Vitest `2.1.9`、ESLint `9.39.4`、Tailwind CSS `3.4.19`；Next.js 于 T04 通过非破坏性 audit fix 从 `15.5.18` 更新 |

`pyproject.toml` 与 `package.json` 仍使用允许范围表达意图，`uv.lock` 与
`package-lock.json` 表达本次可复现解算。依赖文件、容器版本或 CLI 发生合理变化时，
校验会失败并要求有意识地刷新这份基线，而不是默许漂移。

## 5. CLI 入口契约

主入口为：

```bash
./scripts/wealth-os <environment> <command> [options]
```

- 环境：`development`（`dev`）、`test`、`staging`、`production`（`prod`）。
- 命令：`config`、`build`、`pull`、`up`、`down`、`restart`、`ps`、`logs`、
  `exec`、`migrate`、`health`、`run`、`verify`、`deploy`。
- `verify` 只允许 `test`，入口为 `./scripts/wealth-os test verify`。
- production 高影响命令继续要求 `--confirm-production`，本切片没有执行部署或数据操作。

唯一兼容入口是 `scripts/wealth-quant`。它必须先输出弃用提示，再固定历史 Compose
project prefix `wealth-quant`，最后以 `exec` 原样转发到 `scripts/wealth-os`；它不是第二套
实现，也不得重新装配历史 broker 写能力。现有 CLI shell 测试继续验证该行为。

## 6. 校验与交接

```bash
python3 scripts/verify_wealth_os_engineering_baseline.py
uv run --project apps/api pytest --noconftest -q apps/api/tests/test_engineering_baseline.py
bash scripts/tests/test_wealth_os_cli.sh
```

工程基线校验器已置于统一 verify 的第一项，使依赖/CLI 漂移先失败关闭；它不执行 Git
写操作、不读取 secret、不启动服务。T02 应先解决机器清单已显式暴露的宿主 Python
不满足与测试依赖环境问题，再由 T03 记录真实全量运行结果。

### T02 诊断交接（已于 2026-08-11 关闭）

2026-08-11 只读复核得到以下可复现阻断：

- API Ruff：`apps/api/app/infrastructure/data/__init__.py` 有 1 个 `I001` import 排序错误。
- API Mypy：当前 uv 环境在 387 个源码文件中报告 38 个文件、69 个错误；绝大多数是
  PyArrow、pandas、Celery、cryptography、DuckDB、boto3 等 runtime 包/类型信息未安装，
  必须先恢复完整环境，再区分剩余代码类型缺陷。
- 普通 pytest：加载全局 `apps/api/tests/conftest.py` 时因 `ModuleNotFoundError: pyarrow`
  中断，尚未进入测试收集。
- 本切片新增代码自身 Ruff、Mypy 与 8 项 `--noconftest` 定向测试通过；16 个项目机器
  校验、CLI shell 测试、四环境 Compose 配置测试和 `git diff --check` 通过。

这些结果只说明 T02 的起点，并不把缺少依赖误写为 69 个业务代码缺陷，也不把隔离测试
通过冒充全量 API 绿色。T02 随后证明主要环境根因是 `.venv` 搬迁后 24 个 console
script 仍指向旧仓库，并修复了两个真实静态检查缺陷、archive 清单路径和一个脆弱日期
断言；最终 Ruff/Mypy 为 0，普通 pytest 为 1,053 passed、17 skipped。完整记录见
[API 工程绿色基线](wealth-os-api-engineering-baseline.md)。
