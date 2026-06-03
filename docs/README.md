# 文档中心

更新时间：2026-06-03

本目录按文档用途分区维护。新增文档应先选择所属分区，再补充本页入口，避免重新形成平铺散放的文档堆。

## 版本口径

- V0：已完成的基础框架，对应 M0-M12 和 `v0.13.0`。
- V1：基于 V0 的进行中优化计划，当前围绕 DataHub、真实数据入口、数据项治理、研究中心和交易中心推进。
- `/api/v1`：API 版本号，覆盖 V0 基础接口和 V1 已落地接口，不等同于产品 V1 计划。

## 阅读路径

新接手项目时建议按以下顺序阅读：

1. [路线图](planning/roadmap.md)
2. [V0 基础框架](overview/v0-foundation.md)
3. [V1 实用化蓝图](overview/v1-blueprint.md)
4. [交接指南](planning/handoff.md)
5. [开发记录](planning/change-log.md)
6. [系统架构](overview/system-architecture.md)
7. [API 参考](reference/api.md)
8. [验证指南](operations/verification.md)
9. [部署方向](operations/deployment.md)

## 分区

### [总览与设计](overview/README.md)

- [V0 基础框架](overview/v0-foundation.md)
- [系统架构](overview/system-architecture.md)
- [工程设计](overview/engineering-design.md)
- [V1 实用化蓝图](overview/v1-blueprint.md)

### [计划与交接](planning/README.md)

- [路线图](planning/roadmap.md)
- [交接指南](planning/handoff.md)
- [开发记录](planning/change-log.md)

### [参考资料](reference/README.md)

- [API 参考](reference/api.md)
- [市场主数据导入](reference/market-data-import.md)
- [市场规则](reference/market-rules.md)

### [运行、验证与部署](operations/README.md)

- [DataHub 运行](operations/datahub.md)
- [验证指南](operations/verification.md)
- [部署方向](operations/deployment.md)

### [前端规范](frontend/README.md)

- [UI 组件规范](frontend/ui-components.md)

## 维护规则

- 所有文档必须能判断自己属于 `V0 基础框架`、`V1 进行中优化` 或 `V0/V1 通用`。
- `planning/` 是当前计划、交接和执行记录的唯一落点。
- `overview/` 只写稳定设计边界，不写每日进度。
- `reference/` 只写接口、字段、规则和格式，避免夹带实施计划。
- `operations/` 只写可执行命令、运行手册、测试和部署。
- `frontend/` 只写前端 UI、组件和视觉交互规范。
- 过时的阶段性草稿应合并到计划或记录后删除，不另开“历史计划”目录。
