# 文档中心

更新时间：2026-06-03

本目录按文档用途分区维护。新增文档应先选择所属分区，再补充本页入口，避免重新形成平铺散放的文档堆。

## 阅读路径

新接手项目时建议按以下顺序阅读：

1. [当前开发计划和路线图](planning/implementation_plan.md)
2. [开发交接状态](planning/development_handoff.md)
3. [开发记录](planning/development_records.md)
4. [架构概览](overview/architecture.md)
5. [API 指南](reference/api.md)
6. [测试指南](operations/testing.md)
7. [部署方向](operations/deployment.md)

## 分区

### 总览与设计

- [架构概览](overview/architecture.md)
- [技术设计文档](overview/technical_design.md)
- [V1 实用化设计蓝图](overview/v1_practicalization_blueprint.md)

### 计划与交接

- [当前开发计划和路线图](planning/implementation_plan.md)
- [开发交接状态](planning/development_handoff.md)
- [开发记录](planning/development_records.md)

### 参考资料

- [API 指南](reference/api.md)
- [市场主数据 CSV 导入](reference/market_master_csv.md)
- [市场规则](reference/market_rules.md)

### 运行、测试与部署

- [DataHub 运行手册](operations/datahub_runbook.md)
- [测试指南](operations/testing.md)
- [部署方向](operations/deployment.md)

### 前端规范

- [前端 UI 开发规范](frontend/ui_guidelines.md)

## 维护规则

- `planning/` 是当前计划、交接和执行记录的唯一落点。
- `overview/` 只写稳定设计边界，不写每日进度。
- `reference/` 只写接口、字段、规则和格式，避免夹带实施计划。
- `operations/` 只写可执行命令、运行手册、测试和部署。
- `frontend/` 只写前端 UI、组件和视觉交互规范。
- 过时的阶段性草稿应合并到计划或记录后删除，不另开“历史计划”目录。
