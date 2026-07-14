# 开发指南

类型：开发导航
状态：维护中
最后核验：2026-07-14

本分区面向实现、调试和验证代码的开发者。它不包含 staging/production 发布步骤，也不承担 API 字段参考。

## 文档

- [本地开发](local-development.md)：开发环境、热更新、迁移、日志和本地数据清理。
- [测试指南](testing.md)：测试分层、全量验证、领域定向测试和前端图形化测试。
- [前端 UI 开发规范](frontend-ui.md)：shadcn/ui、组件边界、表单、样式和交互约束。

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
- DataHub、部署、备份和发布验收：见[运维手册](../operations/README.md)。
- 当前能力和下一步：见[项目状态与计划](../project/README.md)。
