# API 指南

API 以稳定健康检查和版本化路由组为基础，后续按领域逐步扩展。

## 当前端点

```text
GET /
GET /health
GET /api/v1/health
POST /api/v1/auth/register
POST /api/v1/auth/login
POST /api/v1/auth/refresh
POST /api/v1/auth/logout
GET /api/v1/auth/me
GET /api/v1/auth/sessions
DELETE /api/v1/auth/sessions/{id}
```

`/health` 和 `/api/v1/health` 返回相同结构：

```json
{
  "service": "WealthQuant API",
  "environment": "development",
  "status": "OK",
  "version": "0.1.0",
  "checked_at": "2026-05-13T00:00:00Z",
  "components": [
    {
      "name": "api",
      "status": "OK",
      "message": "FastAPI application is serving requests."
    }
  ]
}
```

## 通用约定

- 公开业务 API 使用 `/api/v1` 前缀。
- 根路径健康检查保留给基础设施使用。
- 响应模型使用 Pydantic 声明。
- Access token 使用 `Authorization: Bearer <token>`。
- Refresh token 是不透明随机字符串，服务端只保存哈希。
- 前端通过统一会话 provider 保存当前 token pair，不允许页面组件直接散落写入 `localStorage`。
- 如果 `/auth/me` 拒绝已保存的 access token，前端会尝试一次 `/auth/refresh`，持久化轮换后的 token pair，然后恢复认证状态。
- 未来交易相关路由必须写审计事件。
- 未来订单相关路由在批准或提交前必须调用风控检查。

## 认证

注册和登录返回：

```json
{
  "access_token": "jwt",
  "refresh_token": "opaque-token",
  "token_type": "bearer",
  "user": {
    "id": "uuid",
    "email": "investor@example.com",
    "display_name": "Long Term Investor",
    "is_active": true,
    "roles": ["admin"]
  }
}
```

Refresh 会轮换 refresh token。Logout 和 session 删除会撤销 refresh session。前端设备/会话管理页面位于 `/settings/sessions`。

Session 列表包含 token hint 和设备元数据：

```json
{
  "id": "uuid",
  "refresh_token_hint": "ab12cd34",
  "user_agent": "Mozilla/5.0 ...",
  "ip_address": "127.0.0.1",
  "created_at": "2026-05-14T00:00:00Z",
  "last_used_at": "2026-05-14T00:00:00Z",
  "expires_at": "2026-06-13T00:00:00Z",
  "revoked_at": null
}
```

## 后续 API 方向

里程碑 2 将加入市场与证券主数据：

```text
GET /api/v1/markets
GET /api/v1/markets/{market_code}/calendar
GET /api/v1/markets/{market_code}/sessions
GET /api/v1/markets/{market_code}/rules
GET /api/v1/instruments
```

市场规则必须按 `market`、`exchange`、`rule_code` 和交易日期选择有效版本。
