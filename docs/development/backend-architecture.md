# WealthOS 后端开发规范

类型：开发规范
状态：维护中
最后核验：2026-08-15
权威范围：FastAPI 后端分层、模块边界、WealthQuant 集成、测试和评审

## 基本架构

WealthOS 后端采用面向 Web 平台的模块化单体。它保持 domain/application/infrastructure/API 的内部边界，但不把整个平台功能发布成供外部量化脚本使用的 Python 包。量化可导入能力属于独立 WealthQuant。

```text
FastAPI router / Worker / CLI
  -> internal application use case
  -> domain + ports
  -> infrastructure adapters
       -> PostgreSQL / object storage / queue / WealthQuant
```

## 实现顺序

1. 在目标业务域定义不变量、内部命令/查询和领域错误。
2. 在 application 层定义用例、平台事务、权限、审计和所需端口。
3. 使用 fake port 完成不启动 HTTP 的内部用例测试。
4. 在 infrastructure 实现 repository、outbox、外部连接或 WealthQuant adapter。
5. 最后增加 FastAPI DTO、dependency、错误映射和路由；Worker 复用同一内部用例。

内部应用服务不等于对外公共 Python SDK。只有确有外部消费者和稳定兼容承诺的契约才进入 `packages/`；量化脚本直接依赖 `wealth_quant`。

## 推荐目录

```text
apps/api/app/
  domain/<domain>/
  application/<domain>/
  infrastructure/<domain>/
  api/
    dependencies/
    schemas/
    v1/
```

存量 `app/services` 和顶层 `app.schemas` 逐域迁移，不新增技术债。旧 `apps/api/wealth_os` 迁移期门面已在 M6 移出代码工程，架构测试禁止恢复该公共包。

## WealthQuant 集成

- application 层依赖 `QuantGateway` Protocol，不直接导入 `wealth_quant`。
- `app/infrastructure/wealth_quant` 是唯一允许依赖 WealthQuant 公共 API 的区域。
- adapter 只导入稳定命名空间，禁止 `_internal`、repository、第三方 client 和存储实现。
- 短查询可以进程内调用；长任务由 Worker 调用并通过 Task/ProgramRun 关联执行事件。
- WealthOS 保存用户、权限、业务关系和采用决定；WealthQuant 保存量化执行、指标和制品。

## API 与事务

- 路由只处理 HTTP 鉴权、DTO 转换、用例调用、响应和错误映射，不实现业务 SQL 或量化算法。
- 应用用例拥有 WealthOS 数据库事务；WealthQuant 运行不能参加同一个分布式事务。
- 长运行使用 outbox、幂等请求、lease/checkpoint 和 artifact-after-validation；重试不重复写业务事实。
- 外部错误映射为稳定平台错误 code 和中文恢复说明，不把堆栈或 secret 返回前端。

## 测试要求

每个后端切片至少包含：

1. domain/application 单元测试；
2. repository/adapter 集成测试；
3. FastAPI 鉴权、DTO、状态码和错误映射测试；
4. Worker 幂等、失败、取消和恢复测试；
5. 涉及 WealthQuant 时的 fake gateway 测试与真实跨工程契约测试；
6. architecture test，阻止恢复 `apps/api/wealth_os` 公共门面、散落 WealthQuant 导入和反向依赖。

## 完成定义

- 没有把 Web DTO、ORM、JWT、Request 或 Worker 对象传入领域或 WealthQuant。
- FastAPI 与 Worker 调用同一平台用例，未复制规则。
- 量化核心在 WealthQuant 直接 Python 测试中成立，WealthOS 测试只验证集成和产品语义。
- 状态、权限、幂等、审计、可观测性、错误恢复和数据迁移均有证据。
