# 配置参考

类型：契约参考
状态：维护中
最后核验：2026-07-14
权威范围：环境文件加载、核心变量、安全级别和 Compose 配置入口

## 环境文件

| 环境 | 默认文件 | 缺失行为 |
| --- | --- | --- |
| development | `.env.development` | 回退 `.env.development.example` |
| test | `.env.test` | 回退 `.env.test.example` |
| staging | `.env.staging` | 失败，不允许回退 example |
| production | `.env.production` | 失败，不允许回退 example |

可用 `--env-file <path>` 显式覆盖。staging/production 仍执行必填项、弱 secret、`APP_ENV` 和实盘开关检查。

## 核心变量

| 变量 | 作用域 | 说明 |
| --- | --- | --- |
| `APP_ENV` | 全部 | 必须与 CLI 选择的环境一致 |
| `APP_VERSION` | 全部 | 应用/镜像版本标识 |
| `API_IMAGE` | Compose | API 镜像完整名称和 tag |
| `WEB_IMAGE` | Compose | Web 镜像完整名称和 tag |
| `DATABASE_URL` | API | SQLAlchemy 数据库连接 |
| `POSTGRES_DB` | PostgreSQL | 数据库名 |
| `POSTGRES_USER` | PostgreSQL | 数据库用户 |
| `POSTGRES_PASSWORD` | PostgreSQL | secret，不得提交 |
| `REDIS_URL` | API | Redis 连接 |
| `JWT_SECRET_KEY` | API | secret；部署环境至少 32 字符 |
| `TUSHARE_TOKEN` | API/DataHub | secret；不得进入前端或日志 |
| `TUSHARE_BASE_URL` | API/DataHub | TuShare API 地址 |
| `BROKER_LIVE_TRADING_ENABLED` | API | 所有示例与当前部署必须为 `false` |
| `NEXT_PUBLIC_API_BASE_URL` | Web build | 浏览器可见 API 地址，构建时固化 |
| `CADDY_WEB_HOST` | deploy | Web 对外 host |
| `CADDY_API_HOST` | deploy | API 对外 host |
| `CADDY_EMAIL` | deploy | TLS 联系邮箱 |

完整变量集合以四份 `.env.*.example`、`compose*.yml` 和 `app/core/config.py` 为准。本表只承担跨组件核心变量导航。

## 安全分级

### Secret

数据库密码、JWT key、数据源 token、对象存储凭证、Grafana 密码和券商凭证属于 secret：

- 不提交 Git。
- 不进入 `NEXT_PUBLIC_*`。
- 不作为 Docker build arg。
- 不完整输出到日志或错误信息。
- staging/production 文件权限建议为 `600`。

### 公开构建变量

`NEXT_PUBLIC_*` 会进入浏览器制品，只能存放公开配置。`NEXT_PUBLIC_API_BASE_URL` 不同时，staging 与 production 需要分别构建 Web 镜像。

## 校验

```bash
./scripts/wealth-quant <environment> config [--env-file <path>]
```

development/test 可使用默认解析规则；staging/production 应传入对应真实环境文件。预期最终 Compose 配置可解析且不输出 secret。完整发布检查见[发布验收](../operations/release-validation.md)，部署流程与失败处理见[部署手册](../operations/deployment.md)。
