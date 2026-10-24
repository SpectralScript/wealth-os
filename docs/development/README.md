# 开发指南

类型：开发导航
状态：维护中
最后核验：2026-08-12
计划引用更新：2026-09-12

本分区面向实现、调试和验证代码的开发者。它不包含 staging/production 发布步骤，也不承担 API 字段参考。

## 文档

- [本地开发](local-development.md)：开发环境、热更新、迁移、日志和本地数据清理。
- [测试指南](testing.md)：测试分层、最小 CI、全量验证、领域定向测试和前端图形化测试。
- [WealthOS 后端开发规范](backend-architecture.md)：FastAPI 模块化单体、内部用例、WealthQuant adapter、API/Worker 和架构守卫。
- [前端 UI 开发规范](frontend-ui.md)：shadcn/ui、组件边界、表单、样式和交互约束。
- [历史 OS01 数据实现背景](os01-data-foundation.md)：迁移前 PIT、Universe、Feature 与 Dataset 纵向切片的旧代码边界；当前开发以唯一[开发计划](../project/wealth-os-development-plan.md)和 WealthQuant 权威实现为准。

## 标准开发闭环

```text
理解产品与领域边界
  -> 启动 development
  -> 实现最小变更
  -> 运行定向测试
  -> 运行静态检查与相关构建
  -> 必要时执行 Chrome 图形化验证
  -> 发布前执行完整验证
```

## 分区边界

- 系统为何这样设计：见[总览与设计](../overview/README.md)。
- API、配置和数据格式：见[参考资料](../reference/README.md)。
- 数据平台、部署、备份和发布验收：见[运维手册](../operations/README.md)。
- 当前能力、开发路线和工程契约：见[当前状态与工程契约](../project/README.md)。
