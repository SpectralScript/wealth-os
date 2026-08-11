# WealthOS 全栈运行验证基线

类型：工程运行记录
状态：`P00-G04-T03 DONE`
最后核验：2026-08-12
前置基线：[工程基线快照](wealth-os-engineering-baseline.md)、[API 工程绿色基线](wealth-os-api-engineering-baseline.md)

## 1. 结论

统一入口 `./scripts/wealth-os test verify` 已在 Docker Desktop 的隔离 test 环境完整返回
`0`，总耗时 `532.49s`。它覆盖 16 个项目契约门禁、API/Web test image 构建、
PostgreSQL/Redis 健康检查、API/SDK 静态检查与测试、Web lint/typecheck/test/build、测试卷
清理、CLI 脚本测试和四环境 Compose 配置测试。

本基线证明当前工作树在本机 arm64 宿主与项目测试容器中可重复通过，不代表 staging 或
production 现场验收，也不代替 T04 的 CI 平台矩阵和 T05 的备份恢复演练。

## 2. 最终验证结果

### 2.1 统一 Docker 主证据

| 阶段 | 结果 | 数量与证据 |
| --- | --- | --- |
| 项目契约门禁 | PASS | 16/16；需求、边界、fixture、页面状态、工程/架构清单全部通过 |
| 测试镜像构建 | PASS | `wealth-os-api:test`、`wealth-os-web:test`，均为 `linux/arm64` |
| 依赖服务 | PASS | PostgreSQL、Redis 达到 healthy 后才执行测试 |
| API/SDK Ruff | PASS | 0 error |
| API Mypy | PASS | 380 个源码文件，0 issue |
| SDK Mypy | PASS | 7 个源码文件，0 issue |
| API/SDK pytest | PASS | 1,070 collected；1,068 passed、2 skipped、0 failed |
| Web ESLint | PASS | `--max-warnings=0` |
| Web TypeScript | PASS | `tsc --noEmit` |
| Web Vitest | PASS | 58/58 test files，319/319 tests |
| Web production build | PASS | Next.js `15.5.18`；编译、类型检查和 21 个静态页面生成完成 |
| 清理 | PASS | test containers、network、PostgreSQL/Redis volumes 均已移除 |
| CLI/Compose 脚本 | PASS | WealthOS CLI 与 development/test/staging/production 配置测试通过 |

统一命令墙钟耗时 `532.49s`，其中包含镜像构建、服务启动、所有容器检查和清理。pytest
因项目与命令均启用 quiet 模式而不打印汇总行；随后用同一 test image 执行 collect-only 得到
`1,070 tests collected`，结合最终运行中的两个显式 skip 和零失败，得到上述通过计数。

两个条件 skip 均有明确边界：

- `test_data_platform_s3_integration.py` 缺少外部 `DM64_S3_*` 隔离验收环境；
- `test_qlib_workflow.py` 在 arm64 test image 中缺少仅提供 amd64 wheel 的 `pyqlib 0.9.7`。

它们未被新增 ignore 或静默吞掉，交由 `P00-G04-T04` 纳入平台矩阵与 skip 登记。

### 2.2 宿主补充基线

| 命令 | 结果 | 墙钟耗时 |
| --- | --- | ---: |
| `npm run lint --workspace web` | PASS | `3.46s` |
| `npm run typecheck --workspace web` | PASS | `1.28s` |
| `npm run test --workspace web` | 58 files / 319 tests PASS | `12.47s` |
| `npm run build --workspace web` | Next.js production build PASS | `13.63s` |
| `bash scripts/tests/test_wealth_os_cli.sh` | PASS | `1.62s` |
| `bash scripts/tests/test_compose_config.sh` | 四环境配置 PASS | `0.93s` |
| PostgreSQL G1/G2 定向实库回归 | 2/2 PASS | `26.30s` |

宿主 API/SDK 普通 pytest 的前置证据仍是 T02 的 `1,053 passed, 17 skipped in
196.37s`。其中 15 个 PostgreSQL 条件测试在宿主普通运行中跳过，而本次容器基线提供了真实
PostgreSQL 并执行这些测试，因此容器只剩上述 2 个外部平台 skip。

## 3. 本切片关闭的运行阻断

| 阻断 | 根因 | 最小修复 |
| --- | --- | --- |
| API 容器 pytest 收集 8 个仓库级模块失败 | test target 只复制 API/Web/SDK 的部分路径，缺少 `scripts/` 与项目清单 | test stage 改为 `COPY . /app`；`.dockerignore` 继续排除 env、venv、node_modules、Git 和构建产物；production stage 不变 |
| PostgreSQL G1/G2 实库门禁缺 `health_check_interval_seconds` | 历史 `0111` schema 被错误地与包含 `0113` 字段的当前 ORM 全量比较，并用当前 ORM 写入历史 schema | 历史 G1 比较显式排除后续字段；当前 ORM 并发测试升级到 head；迁移所有权测试继续冻结历史 revision |
| Workflow head 降级找不到表 | `0093` 在升级事务内切换 `search_path`，令未限定的 `0116` 表落入 `data_platform`，降级事务却从 `public` 查找 | `0116` 在 PostgreSQL 升级和降级时显式 `SET LOCAL search_path TO public`，定向测试验证 head→`0115`→head |
| Web 容器固定日期断言失败 | 断言写死 Asia/Shanghai 显示值，Docker Node 使用 UTC | 测试复用产品日期 formatter 生成期望值，不改变生产 UI 或时间语义 |

## 4. 宿主与容器差异

| 项目 | 宿主 | 测试容器 | 影响 |
| --- | --- | --- | --- |
| CPU/OS | macOS arm64 | Linux arm64 | Qlib 原生 wheel 不可用，保持显式 skip |
| Python | API venv `3.12.11` | `python:3.12-slim` / `3.12.13` | 均满足 `>=3.12`；系统 Python `3.9.6` 不用于 API 检查 |
| Node | `26.0.0` | `node:22-slim` | 宿主高于声明运行时；两侧 Web 四项均通过 |
| npm | `11.16.0` | Node 22 镜像内 `10.9.8` | 根声明为 `11.12.1`；T04 应确定 CI 的唯一 npm 版本 |
| 时区 | Asia/Shanghai | UTC | 日期测试已去除执行环境依赖，产品仍按浏览器本地时区格式化 |
| 数据服务 | 宿主普通 pytest 不启动 PostgreSQL | 隔离 PostgreSQL + Redis | 容器多执行 15 个真实 PostgreSQL 门禁 |

最终 test image 大小约为 API `919 MB`、Web `357 MB`；它们是包含开发依赖与测试上下文的
本地测试镜像，不是 production image 体积基线。

## 5. 已登记但未在 T03 扩大处理的告警

- Web `npm ci` 报告 14 个 lockfile 依赖漏洞：1 low、3 moderate、9 high、1 critical。
  T03 不执行可能破坏兼容性的自动升级；T04 必须把依赖审计纳入 CI/处置登记。
- API 使用示例测试 secret 时产生 JWT HMAC 31-byte warning；真实部署仍由环境文件校验要求
  至少 32 字节，T04 应修正 test example 并冻结 warning 策略。
- `py-mini-racer` 使用已弃用 `pkg_resources`，Vitest 仍提示 Vite CJS Node API deprecated。
  当前不阻断运行，但必须在依赖升级任务中跟踪。
- 本切片没有生产 UI 变更，因此没有启动 Chrome 图形化验收；未来 UI 实现仍按
  `docs/development/testing.md` 执行。

## 6. 复现命令

```bash
./scripts/wealth-os test verify

npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
npm run build --workspace web

bash scripts/tests/test_wealth_os_cli.sh
bash scripts/tests/test_compose_config.sh
```

统一 verify 会创建 `wealth-os-test` 的隔离 network 和 PostgreSQL/Redis volumes，并在成功或
失败后执行 `down --volumes --remove-orphans`。若 Docker Buildx 需要更新 `~/.docker/buildx`
活动记录，应在有 Docker Desktop 权限的终端运行；沙箱权限失败不能冒充项目测试失败。
