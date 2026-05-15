# 里程碑 1 认证与布局实施计划

> **给 agentic worker 的要求：** 实施本计划时必须使用 `superpowers:subagent-driven-development`（推荐）或 `superpowers:executing-plans`，并按 checkbox 步骤逐项推进。

**目标：** 增加认证用户、会话、角色、审计日志和第一版认证感知 Web 布局。

**架构：** FastAPI 负责认证和持久化；Next.js 负责登录、注册、受保护 dashboard 和会话管理界面。API 返回 token，前端通过统一 session provider 管理会话状态。

**技术栈：** FastAPI、SQLAlchemy、Alembic、PyJWT、pwdlib、pytest、Next.js、TypeScript。

---

## 任务 1：后端认证基础

**文件：**

- 修改：`apps/api/pyproject.toml`
- 创建：`apps/api/app/db/base.py`
- 创建：`apps/api/app/db/session.py`
- 创建：`apps/api/app/models/auth.py`
- 创建：`apps/api/app/schemas/auth.py`
- 创建：`apps/api/app/core/security.py`
- 创建：`apps/api/app/services/auth.py`
- 创建：`apps/api/app/api/v1/auth.py`
- 修改：`apps/api/app/main.py`
- 创建：`apps/api/tests/test_auth.py`

步骤：

- [ ] 先写失败 API 测试，覆盖 register、login、me、refresh、logout 和 sessions。
- [ ] 添加 SQLAlchemy、Alembic、PyJWT、pwdlib 和 psycopg 依赖。
- [ ] 实现数据库 base/session helper。
- [ ] 实现认证模型。
- [ ] 实现密码哈希和 token helper。
- [ ] 实现认证 service 函数。
- [ ] 实现认证 API 路由。
- [ ] 运行 API 测试、lint 和 typecheck。

## 任务 2：Alembic 基础

**文件：**

- 创建：`apps/api/alembic.ini`
- 创建：`apps/api/alembic/env.py`
- 创建：`apps/api/alembic/versions/20260513_0001_auth_foundation.py`

步骤：

- [ ] 添加 Alembic 配置。
- [ ] 接入 SQLAlchemy metadata。
- [ ] 添加认证表初始迁移。
- [ ] 验证迁移导入没有运行时副作用。

## 任务 3：前端认证界面

**文件：**

- 创建：`apps/web/src/app/(auth)/login/page.tsx`
- 创建：`apps/web/src/app/(auth)/register/page.tsx`
- 创建：`apps/web/src/app/(main)/dashboard/page.tsx`
- 创建：`apps/web/src/app/(main)/settings/sessions/page.tsx`
- 创建：`apps/web/src/components/layout/auth-shell.tsx`
- 创建：`apps/web/src/components/layout/main-shell.tsx`
- 创建：`apps/web/src/components/layout/protected-route.tsx`
- 创建：`apps/web/src/components/ui/button.tsx`
- 创建：`apps/web/src/components/ui/input.tsx`
- 创建：`apps/web/src/components/ui/card.tsx`
- 创建：`apps/web/src/features/auth/login-form.tsx`
- 创建：`apps/web/src/features/auth/register-form.tsx`
- 创建：`apps/web/src/features/auth/session-context.tsx`
- 创建：`apps/web/src/features/auth/session-management.tsx`
- 创建：`apps/web/src/features/auth/session-storage.ts`
- 修改：`apps/web/src/lib/api-client.ts`
- 创建：`apps/web/src/types/auth.ts`

步骤：

- [ ] 添加类型化 auth request/response 类型。
- [ ] 添加 auth API client 函数。
- [ ] 添加可复用 UI 基础组件。
- [ ] 添加登录和注册表单。
- [ ] 添加集中会话 provider 和 session storage。
- [ ] 添加受保护路由守卫。
- [ ] 添加 dashboard 和设备/会话管理页面。
- [ ] 运行前端 lint、typecheck、test 和 build。

## 任务 4：文档与验证

**文件：**

- 修改：`docs/api.md`
- 修改：`docs/implementation_plan.md`
- 修改：`docs/testing.md`

步骤：

- [ ] 记录认证路由。
- [ ] 记录认证验证命令。
- [ ] 运行完整 M1 切片验证。
