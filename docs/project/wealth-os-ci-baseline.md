# WealthOS 最小 CI 与耗时基线

类型：工程验证基线
状态：已完成
最后核验：2026-08-12
权威范围：P00-G04-T04 的必过门禁、平台矩阵、耗时预算、条件 skip、依赖告警和失败分诊

## 结论

CI 已从单个 `ubuntu-latest` Docker job 拆成三个每次变更必过 job、三个周度/手工扩展 job
和 fail-closed 汇总门禁。机器规则由 [CI policy](../../.github/ci-policy.json)统一维护，
GitHub workflow、本地入口、pytest JUnit 和 npm audit 都由
`scripts/verify_wealth_os_ci.py` 交叉校验，不使用全局 ignore、`continue-on-error` 或静默
allow-failure。

T04 本身没有执行数据库备份恢复；T05 随后把快速负向恢复测试加入 `policy`，并增加独立
`backup-rehearsal` 扩展 job。任何切片都没有连接 production，也没有使用
`npm audit fix --force` 实施 Vitest 或 Next.js 跨 major 升级。

## 每次变更必过集合

| Job | 精确入口 | 平台 | 冷/热预算 | 超时 | 内容 |
| --- | --- | --- | --- | --- | --- |
| `policy` | `./scripts/wealth-os-ci policy` | `ubuntu-24.04` / amd64 | 180s / 90s | 5min | policy、16 项项目契约、负向测试、CLI、四环境 Compose、`git diff --check` |
| `api-amd64` | `./scripts/wealth-os-ci api` | `ubuntu-24.04` / amd64 | 900s / 480s | 20min | frozen uv + `qlib-native`、Ruff、Mypy、API/SDK pytest、精确 skip JUnit |
| `web-amd64` | `./scripts/wealth-os-ci web` | `ubuntu-24.04` / amd64 | 540s / 300s | 12min | Node 22/npm 11.12.1、lint、typecheck、319 项 Vitest、Next.js build、audit policy |

`Required / Summary` 依赖上述三个 job，并拒绝任一 `failure`、`cancelled` 或 `skipped`。
分支保护只需要求该稳定名称即可得到完整传递门禁。uv 和 npm 都按 lockfile 启用缓存；预算要求
warm 不得高于 cold，且均不得超过 job timeout。

## 平台与定时扩展

| Job | 触发 | 平台 | 责任 |
| --- | --- | --- | --- |
| `full-arm64` | 每周日 04:20 UTC、手工 | `ubuntu-24.04-arm` | 运行 `./scripts/wealth-os-ci full`，验证 Docker 全栈、2 个精确 skip 和失败清理 |
| `s3-amd64` | 每周日 04:20 UTC、手工 | `ubuntu-24.04` | 使用受保护的 `DM64_S3_*` secret 实际执行外部 S3 测试；缺任一 secret 直接失败，不退化为 skip |
| `backup-rehearsal` | 每周日 04:20 UTC、手工 | `ubuntu-24.04` | 运行 `./scripts/wealth-os-ci backup`，在独立 Compose project 中验证不可变备份、负向门禁和两次隔离恢复 |

GitHub 当前为 Linux x64 与 arm64 提供 `ubuntu-24.04` / `ubuntu-24.04-arm` 标准 runner；
arm64 标签仍属于 public preview，若平台可用性变化必须修改 policy 与 workflow 后重新验证，不能
把 runner 缺失当成测试绿色。参考 [GitHub-hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)。

## 条件 skip 登记

允许的 skip 只有以下两项，校验器会从 pytest JUnit 同时核对 test node、scope、platform 和原因；
少一个、多一个或原因漂移都会失败。

| ID | amd64 core | arm64 full | 独立验收 |
| --- | --- | --- | --- |
| `external-s3-not-in-core` | 允许 1 次 | 允许 1 次 | `s3-amd64` 必须实际执行且不得 skip |
| `qlib-wheel-missing-on-arm64` | 禁止 skip，安装 `qlib-native` 后执行 | 允许 1 次 | amd64 required job 负责 production-compatible 冒烟 |

本地 Docker Desktop 是 linux/arm64，因此统一 verify 的合法结果仍是 `1,068 passed / 2 skipped`。
两次本地 amd64 仿真构建均在读取 Docker Hub `python:3.12-slim` 多架构元数据时发生
`DeadlineExceeded`，没有伪造本地 amd64 通过；amd64 原生验收由 required job 持续负责。

## npm audit 与工具链处置

T03 的 14 项告警在 T04 开始复核时因实时 advisory 库更新一度显示为 41 项。执行不跨 major 的
`npm audit fix` 后，lockfile 更新 27 个传递包，包括 Next.js `15.5.18→15.5.23`、PostCSS、
`ws`、`form-data`、`js-yaml`、`nanoid` 和 `brace-expansion`；当前 JSON 为 9 个 vulnerability
package、10 个根 advisory，分布 `moderate 4 / high 4 / critical 1`。

剩余项只能通过 Vitest 2→4 或 Next.js 15→16 等 breaking upgrade 完全关闭。CI 不是忽略
`npm audit` 的退出码，而是自行解析完整 JSON，仅接受 policy 中的 package、source ID 和严重度
上限；发现新增 advisory、严重度升级、计数增长或超过 `2026-09-15` 复审日期立即失败。Web
容器与 CI 都固定 Node 22/npm 11.12.1，宿主 Node/npm 只作开发者环境差异，不再定义 CI 结果。

`.env.test.example` 的 JWT 测试值已从 31 字符补足到 32 字符，消除 PyJWT HMAC key warning；
测试值仍只用于隔离环境，不是 production secret。

当前仍可见但不改变测试结果的 warning 有两项：AkShare 路径中的
`py-mini-racer/pkg_resources` 弃用提示归数据连接依赖维护，Vite CJS Node API 弃用提示归 Vitest
升级切片；二者保留原始日志，不能通过 warning filter 隐藏。新增 warning 必须先确认来源、影响与
owner；涉及安全或数据正确性的 warning 应升级为阻断。

## 失败与不稳定测试规则

1. required job 失败时先用同名 `./scripts/wealth-os-ci <mode>` 复现，不通过自动重跑改写结果。
2. 当前没有 flaky/quarantine 测试；未来隔离必须登记精确 node、owner、原因、scope、platform、
   复审日期和独立阻断 job，禁止使用全局 marker ignore 或 `continue-on-error`。
3. 条件能力只能按 S3/Qlib 模式拆为 core 的精确 skip 与会实际执行的扩展门禁，不能只留 skip。
4. policy、audit 与 JUnit 的合成负向 fixture 已证明未知 advisory、到期登记和未知 skip 均返回非零。
5. schedule 与 push 使用不同 concurrency group，普通提交不会取消正在运行的扩展验收。

## 本地验证证据

| 验证 | 结果 |
| --- | --- |
| `./scripts/wealth-os-ci policy` | 16 项项目校验、CI 负向测试、CLI、Compose 全通过；`4.67s` |
| `./scripts/wealth-os-ci web` | lint/typecheck、58 文件/319 测试、Next.js 15.5.23 build、audit policy 通过；约 `28s` |
| skip 定向 JUnit | linux/arm64 的外部 S3 与 Qlib 两个真实 skip 精确匹配 |
| `./scripts/wealth-os-ci full` | linux/arm64 完整返回 0；API/SDK `1,068 passed/2 skipped`、Web `319/319`、build 和清理通过；`465.82s` |
| 镜像准备 | 首轮新 Web toolchain 约 `34s`，缓存复验约 `6s`；统一全栈相对 T03 `532.49s` 降至 `465.82s` |
| 资源清理 | 成功与中途失败后，`wealth-os-test` 容器、卷、网络均为 0 |

首轮完整 API/SDK 已通过后，skip 校验因 `.dockerignore` 排除 `.github/ci-policy.json` 返回非零；
失败路径正确清理全部资源。修复为只纳入机器 policy、继续排除 workflow 后，统一入口完整复验返回
0。这同时证明新门禁本身能阻断配置缺失，而不是只验证业务测试。

## 复现

```bash
./scripts/wealth-os-ci policy
./scripts/wealth-os-ci web
./scripts/wealth-os-ci full
./scripts/wealth-os-ci backup

# 外部 S3 仅在已配置四个受保护变量的隔离环境执行
./scripts/wealth-os-ci s3
```

API required job 在原生 linux/amd64 runner 上先执行：

```bash
uv sync --project apps/api --frozen --dev --extra qlib-native
./scripts/wealth-os-ci api
```

缓存由 [setup-uv](https://docs.astral.sh/uv/guides/integration/github/)和 `actions/setup-node`
按 `apps/api/uv.lock`、`package-lock.json` 建立；cache miss 只影响耗时，不改变测试集合或 skip 规则。
