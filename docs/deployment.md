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

## 安全要求

- 真实券商凭据绝不能提交到 Git。
- 数据库、Redis、MinIO Console 和 Grafana 不应直接暴露公网。
- 生产部署前必须有备份和恢复验证。
- 实盘下单能力默认关闭，必须通过显式配置开启。
