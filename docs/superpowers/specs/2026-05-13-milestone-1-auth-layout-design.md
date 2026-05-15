# 里程碑 1 认证与布局设计

## 目的

里程碑 1 将里程碑 0 的基础外壳升级为具备认证能力的应用基础。它引入用户、角色、登录会话、token 轮换、审计日志，以及第一版认证后 Web 布局。

## 范围

本里程碑包括：

- SQLAlchemy 和 Alembic 基础。
- 用户、角色、用户角色、登录会话和审计日志持久化。
- 密码哈希。
- JWT access token。
- Refresh token 轮换。
- 认证 API 路由。
- 登录、注册、dashboard 等认证感知前端路由。
- 受保护路由跳转。
- 设备/会话管理页面。
- 前端集中会话 provider。

本里程碑不包含市场数据、策略、组合、风控或交易逻辑。

## 后端设计

认证使用：

- `users`：身份。
- `roles` 和 `user_roles`：权限基础。
- `login_sessions`：refresh token 状态和设备/会话跟踪。
- `audit_logs`：登录、退出、注册、刷新和会话撤销事件。

API 暴露：

```text
POST /api/v1/auth/register
POST /api/v1/auth/login
POST /api/v1/auth/refresh
POST /api/v1/auth/logout
GET  /api/v1/auth/me
GET  /api/v1/auth/sessions
DELETE /api/v1/auth/sessions/{id}
```

Access token 是短生命周期 JWT。Refresh token 是不透明随机字符串，数据库只保存 SHA-256 哈希。Refresh 会轮换当前 session 的 token hash。

## 前端设计

前端增加路由组：

```text
src/app/(auth)/login
src/app/(auth)/register
src/app/(main)/dashboard
src/app/(main)/settings/sessions
```

会话策略：

- 登录和注册成功后统一调用 `AuthProvider` 写入会话。
- 页面组件不直接散落访问 `localStorage`。
- 启动时从统一 session storage 恢复 token pair。
- `/auth/me` 失败时尝试一次 refresh token rotation。
- 失败后清空本地会话并跳转登录页。

## 安全规则

- 密码绝不明文存储。
- Refresh token 不直接存入数据库。
- 登录失败不暴露邮箱是否存在。
- Logout 撤销当前 refresh session。
- 删除 session 写审计事件。
- 角色检查先预留，本里程碑只要求基本认证访问。
- 受保护路由未登录时跳转到 `/login?next=...`。

## 测试

后端测试必须覆盖：

- 注册创建用户和审计日志。
- 重复注册失败。
- 登录返回 token。
- 错误密码失败。
- `/me` 要求 access token。
- Refresh 轮换 refresh token。
- Logout 撤销 session。
- 删除 session 撤销指定会话。
- Session 列表返回设备元数据。

前端测试覆盖：

- Session storage 读写、半残状态清理。
- `next` 跳转只接受站内路径。
- 受保护路由在 anonymous/loading/authenticated 状态下的行为。
