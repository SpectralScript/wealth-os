# Docker Compose 统一运行架构记录

类型：设计与实施档案
状态：已实施
日期：2026-07-14

本文合并原“架构设计”和“实施计划”，保留背景、关键决策、实施范围和验收结果。当前命令以[部署手册](../operations/deployment.md)为准，当前测试门槛以[测试指南](../development/testing.md)和[发布验收](../operations/release-validation.md)为准。

## 背景

改造前存在以下问题：开发 Compose 使用生产启动方式、缺少隔离 test 和常驻 staging、CI 与本地/生产入口不一致、生产健康检查依赖未公开的宿主机端口。

目标是使用 Docker Compose 统一 development、test、staging、production，并由单一 Bash CLI 管理配置、构建、启动、测试、迁移、健康检查和发布。

## 设计决策

### Compose 分层

```text
compose.yml                 公共核心服务
  + compose.development.yml 开发热更新和本地端口
  + compose.test.yml        一次性测试容器
  + compose.deploy.yml      Caddy、监控和可选存储
    + compose.staging.yml   staging 覆盖
    + compose.production.yml production 覆盖
```

固定 project name 隔离容器、网络和卷：

```text
wealth-quant-development
wealth-quant-test
wealth-quant-staging
wealth-quant-production
```

### 镜像阶段

- API：`development`、`test`、`production`。
- Web：`development`、`test`、`builder`、`production`。
- development 挂载源码并热更新；test 保留开发依赖；production 只保留运行依赖。
- staging 与 production 使用相同生产拓扑，但 Web 的 `NEXT_PUBLIC_API_BASE_URL` 是构建期配置，地址不同则不能复用同一 Web 制品。

### 单一管理入口

```bash
./scripts/wealth-quant <environment> <command> [options]
```

CLI 负责环境别名、env file、Compose 文件、project name、profiles 和发布顺序。Makefile、CI 与兼容脚本只转发，不维护第二套逻辑。

### 环境语义

| 环境 | 生命周期 | 数据 | 入口 |
| --- | --- | --- | --- |
| development | 常驻 | 专属持久卷 | 3000、8000、5432、6379 |
| test | 一次性 | 结束后清理 | 不发布业务端口 |
| staging | 常驻 | 独立服务器持久卷 | Caddy 80/443 |
| production | 常驻 | 独立服务器持久卷 | Caddy 80/443 |

development/test 可回退 example env file；staging/production 必须提供真实文件并通过 secret 校验。

## 发布安全

- 默认部署拉取显式版本镜像；`--local-build` 才允许目标机本地构建。
- 已存在 PostgreSQL 时，迁移前必须备份；首次部署可明确跳过。
- 发布失败保留现场，不自动 `down`、镜像回滚或数据库回滚。
- production 高影响操作要求 `--confirm-production`。
- `BROKER_LIVE_TRADING_ENABLED` 必须保持 `false`。
- secret 不进入 Git、build args、前端变量或日志。

## 发布顺序

```text
preflight
  -> compose config
  -> pull / local build
  -> backup existing PostgreSQL
  -> start PostgreSQL and Redis
  -> alembic upgrade head
  -> start API, Web, Caddy and profiles
  -> internal health checks
  -> deployment summary
```

健康检查从容器网络访问 API/Web/Caddy，不依赖 production 未发布的宿主机 `8000/3000`。

## 实施内容

实施分为六个工作包：

1. 建立 `scripts/wealth-quant` 的命令路由、参数校验和 fake Docker 测试。
2. 建立多阶段 Dockerfile 与四环境 Compose 分层。
3. 建立四份 env template、部署 secret 校验和 test 自动清理。
4. 实现备份、依赖启动、迁移、应用启动、健康检查的发布流水线。
5. 接入 Makefile、CI、production workflow 和运维文档。
6. 执行 shell 语法、Compose config、API/Web 和文档一致性验证。

旧的 `compose.dev.yml`、`compose.prod.yml` 与分散命令入口被统一结构替代；兼容脚本仅保留转发。

## 验收标准

- development API/Web 能热更新，依赖卷不被源码挂载覆盖。
- test 成功和失败后都清理容器、网络和卷。
- staging/production 拓扑一致且环境隔离。
- 四环境 `docker compose config` 可解析。
- 弱 secret、缺失 env file 或错误实盘开关会阻止部署。
- 发布顺序固定，失败不破坏现场。
- API/Web lint、typecheck、test、build 和 CLI/Compose 测试可由统一入口执行。

## 后续演进

本次没有引入 Kubernetes、自动数据库回滚、secret manager、镜像仓库账号或真实券商写入。未来若更换编排平台，仍应保留单一入口、环境同构、迁移前备份、安全失效和可审查发布这些原则。
