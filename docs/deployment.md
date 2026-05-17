# 部署方向

里程碑 0 提供开发用 Docker Compose 和早期 Dockerfile。生产部署会在专门的生产部署里程碑中完成，当前不提前引入复杂部署自动化。

## 开发服务

```bash
docker compose -f compose.dev.yml up postgres redis
```

开发 compose 文件定义：

- `postgres`
- `redis`
- `api`
- `web`

## 生产方向

目标生产环境是家庭小型服务器，使用 Docker Compose、Caddy、GitHub Actions、备份任务和健康检查管理。

生产部署最终必须包含：

- Caddy HTTPS，或仅通过 VPN 访问。
- CI 构建 API 和 Web 镜像。
- PostgreSQL 和 ClickHouse 备份任务。
- Redis 持久化策略。
- MinIO 对象存储。
- Prometheus 和 Grafana。
- 恢复演练脚本。

## 生产镜像基线

M10 第一阶段先把 API 和 Web 镜像切换为生产启动方式：

- API 镜像使用 `uv sync --frozen --no-dev` 安装生产依赖，并通过 `uvicorn app.main:app` 对外提供服务。
- Web 镜像使用多阶段构建，先执行 `npm run build --workspace web`，运行阶段通过 `npm run start --workspace web` 启动 `next start`。
- Docker build context 通过 `.dockerignore` 排除 Git 元数据、本地缓存、Node 依赖、Next 构建产物和本地环境变量文件。

本地镜像构建冒烟命令：

```bash
docker build -f infra/docker/api.Dockerfile -t wealth-quant-api:m10-smoke .
docker build -f infra/docker/web.Dockerfile -t wealth-quant-web:m10-smoke .
```

## 安全要求

- 真实券商凭据绝不能提交到 Git。
- 数据库、Redis、MinIO Console 和 Grafana 不应直接暴露公网。
- 生产部署前必须有备份和恢复验证。
- 实盘下单能力默认关闭，必须通过显式配置开启。
