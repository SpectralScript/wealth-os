# 系统架构

类型：稳定技术架构
状态：维护中
最后核验：2026-08-11
权威范围：目标运行时、代码边界、存储、任务、外部连接、安全和部署原则

## 架构策略

WealthOS 采用模块化单体与隔离 Worker 组合。优先保持清晰领域边界和可恢复任务，不为模块名称机械拆分微服务。

```text
Browser
  -> Next.js Web
  -> FastAPI API
       -> Application / Domain modules
       -> PostgreSQL
       -> Redis / task queue
       -> Object storage
       -> Search index
       -> Isolated research/data workers
       -> Read-only external connections
```

## 代码结构

```text
apps/api/       HTTP API、应用用例、领域模型与基础设施
apps/web/       Next.js 用户界面
packages/       可独立复用的受限 SDK 或共享契约
infra/          容器、监控、备份和部署资源
scripts/        统一开发、测试和运维入口
docs/           产品、架构、开发、运维、参考、项目状态与档案
```

领域代码按业务模块组织。基础设施适配器只能实现应用层端口，不能反向决定业务状态或事实归属。

## 运行组件

| 组件 | 责任 | 禁止事项 |
| --- | --- | --- |
| Web | 页面、交互、输入反馈和 read model 消费 | 权威计算、凭证处理、跨域隐式事务 |
| API | 协议、鉴权、用例、查询和审计 | 在请求内同步等待长运行完成 |
| Task Worker | 通用短后台任务和恢复 | 绕过业务用例直接修改多域事实 |
| Data Worker | 获取、检查、物化、快照和发布 | 直接生成投资决定 |
| Research Worker | 隔离运行研究/量化代码并生成受限产物 | 访问凭证、任意网络或生产写接口 |
| Scheduler | 创建到期 Task/ProgramRun | 自动批准业务对象或触发外部交易 |

## 数据与存储

### PostgreSQL

保存身份、业务对象、状态、版本、审计、任务元数据和关系。已批准或已确认事实采用追加、冲销或新版本，不原地静默覆盖。

### 对象存储

保存数据原始对象、规范制品、研究产物、导出和备份。对象使用内容哈希、不可变 locator、媒体类型、大小和血缘记录。

### Redis 与队列

用于短期缓存、分布式协调和任务传递，不作为业务事实库。任务消息必须能从 PostgreSQL/outbox 恢复。

### 搜索索引

保存有界摘要与定位键，可重建。搜索结果必须经过当前用户权限过滤，不能成为新的事实来源。

## Task、ProgramRun 与幂等

所有长运行遵循：

1. API 在同一事务创建业务请求、Task/ProgramRun 和 outbox。
2. publisher 投递任务，Worker 取得 lease。
3. Worker 使用幂等键和 checkpoint 推进。
4. 产物先校验并持久化，再原子更新运行结果。
5. 失败保存分类、影响和恢复动作；重试不重复写事实。

取消只能阻止尚未发生的工作，不能假装回滚已经提交的外部或数据库事实。

## 研究与量化隔离

- 使用固定镜像、非 root 用户、只读根文件系统和受限临时目录。
- 默认无外网、无数据库凭证、无 Redis、无云密钥、无用户 JWT。
- 输入为冻结数据与显式参数，输出必须符合 schema 和大小限制。
- 禁止任意模块导入、路径穿越、未审 pickle 和执行环境泄漏。
- 运行产物经过哈希和验证后才进入对象存储事实记录。

## 外部连接

允许的连接类型包括数据源、Zotero、Obsidian、只读历史事实文件和未来明确批准的工具。连接采用最小权限，凭证由 secret manager 或受限本地机制保存，业务表仅持有引用。

券商登录和写接口不属于系统架构。历史 broker connector、credential、live admission 和 order submission 代码在完成迁移前只能处于不可达、不可配置、不可调度的隔离状态。

## AI 架构

AI 请求统一经过 AI Gateway：

```text
业务页面
  -> AIRequest（上下文范围与用途）
  -> Privacy/Policy Gate
  -> Provider
  -> Schema/Citation Validation
  -> AICandidate
  -> HumanDisposition
  -> 业务草稿
```

模型不可直接访问数据库、对象存储或凭证。工具调用使用白名单和当前用户权限，输出仍视为候选。

## 安全与可观测性

- 所有写用例执行身份、资源所有权、权限、幂等和审计检查。
- correlation ID 贯穿 HTTP、Task、ProgramRun、日志、指标和产物。
- 日志不包含密钥、完整材料、个人资产明细或 AI 敏感上下文。
- 指标使用低基数标签，错误可定位到对象和恢复动作。
- 文件上传在隔离区验证类型、大小、内容和路径。

## 部署原则

- development、test、staging、production 使用相同镜像和显式环境配置。
- production 不从源码热加载，不使用开发 secret，不隐式创建 schema。
- 数据库迁移前建立可恢复备份，先在副本 dry-run。
- 发布失败保留现场；回滚应用前确认数据库兼容性。
- 生产构建和网络策略必须证明不存在可用券商写连接器、自动交易调度或隐式 AI 外发。

当前部署命令见[部署手册](../operations/deployment.md)，当前实现差距见[当前状态](../project/status.md)。
