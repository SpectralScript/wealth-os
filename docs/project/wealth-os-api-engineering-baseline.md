# WealthOS API 工程绿色基线

类型：工程修复记录
状态：`P00-G04-T02 DONE`
最后核验：2026-08-11
前置快照：[WealthOS 工程基线快照](wealth-os-engineering-baseline.md)

## 1. 结论

API 与 `wealth_quant_data` SDK 的 Ruff、Mypy 和普通 pytest 基线已经恢复。修复没有调整
`pyproject.toml`、`uv.lock`、检查规则或依赖版本，也没有使用全局 ignore、放宽类型规则、
跳过失败测试或修改业务状态机。

最终宿主机验证结果：

| 检查 | 结果 | 范围与耗时 |
| --- | --- | --- |
| Ruff | PASS | API、测试、迁移、脚本及 SDK source；0 error |
| Mypy | PASS | API + SDK 共 387 个源码文件；0 issue |
| pytest | PASS | 1,053 passed、17 skipped；196.37 秒 |
| 定向回归 | PASS | archive 清单、数据切换/架构、Workflow API、Prometheus payload |

17 个 skip 是测试套件原有的显式条件跳过，不是本切片新增的静默 ignore；其是否进入最小
CI 或需要平台矩阵由 `P00-G04-T04` 逐项登记。本切片只恢复 API 基线，Web、生产构建与
Compose 全链路运行记录属于 `P00-G04-T03`。

## 2. 阻断分类与修复

| 初始现象 | 分类 | 根因 | 最小修复 |
| --- | --- | --- | --- |
| Ruff `I001` | 代码格式缺陷 | `app/infrastructure/data/__init__.py` import block 未按当前 Ruff 排序 | 仅执行确定性 import 排序 |
| Mypy `no-any-return` | 代码类型缺陷 | `prometheus_client.generate_latest` 缺少精确返回类型 | 在 `metrics_payload()` 边界用 `bytes(...)` 固化返回契约 |
| Mypy 38 文件/69 错误 | 命令口径 + 环境假象 | 从仓库根运行时未加载 API Mypy 配置；旧 console script 又跳向旧仓库环境 | 改为 API 工作目录运行；不新增 ignore |
| pytest 缺 `pyarrow` | 本地环境入口损坏 | `.venv` 搬迁后 24 个 console-script shebang 仍指向 `/Users/dengcy/Code/Individual/wealth-quant` | 按冻结 lockfile `uv sync --frozen --dev --reinstall`，0 个旧 shebang 残留 |
| 17 个数据切换/架构失败 | 测试/构建路径缺陷 | 历史清单已迁入 archive，测试和 API test Docker target 仍引用旧 current 路径 | 测试与 Docker COPY 改向 archive 唯一文件，不恢复重复副本 |
| Workflow API 日期失败 | 脆弱测试 | 测试把动态 run number 日期写死为 `20260809` | 验证稳定格式 `WR-YYYYMMDD-XXXXXXXX`，不改变生产编号逻辑 |

## 3. 可复现环境

项目宿主环境实际为 `apps/api/.venv` 的 Python `3.12.11`，符合两个 Python 项目的
`>=3.12`；宿主 `/usr/bin/python3` 的 `3.9.6` 不用于 API 检查。冻结 lockfile 同步后审计
156 个开发/运行包，PyArrow 为 `25.0.0`。

从仓库根目录运行：

```bash
uv sync --project apps/api --frozen --dev
uv run --directory apps/api ruff check . ../../packages/wealth_quant_data/src
uv run --directory apps/api mypy app ../../packages/wealth_quant_data/src/wealth_quant_data
uv run --directory apps/api pytest tests ../../packages/wealth_quant_data/tests
```

如果仓库或 `.venv` 曾被移动，普通 `uv sync` 可能认为包版本已满足而保留旧 shebang。
先检查 `head -1 apps/api/.venv/bin/pytest`；若路径不属于当前仓库，运行：

```bash
uv sync --project apps/api --frozen --dev --reinstall
```

这会按现有 lockfile 原地重建入口，不升级依赖。也可临时用
`uv run --directory apps/api python -m pytest` 绕开损坏的 console script，但该绕行不能
替代环境修复。

## 4. 历史清单与 Docker 边界

`data-module-legacy-inventory.json` 的唯一位置是
`docs/archive/wealthquant/data-platform-transition/`。测试继续读取它来证明 G8 遗留入口
保持清零；T03 已将 API test stage 扩展为复制经 `.dockerignore` 过滤的完整仓库上下文，
因此镜像仍只包含 archive 中的这一份清单，不在 `docs/project/` 恢复第二份当前权威文件。

本切片本身未执行 Docker build；后续结果已经由
[全栈运行验证基线](wealth-os-full-stack-validation-baseline.md)记录，避免把当时的宿主 API
绿色冒充容器与全栈绿色。
