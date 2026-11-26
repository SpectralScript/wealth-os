# WealthOS 后端开发规范

类型：开发规范
状态：维护中
最后核验：2026-09-12
权威范围：FastAPI 后端分层、模块边界、WealthQuant 集成、测试和评审

## 基本架构

WealthOS 后端采用面向 Web 平台的模块化单体，拥有作业装配、运行环境、调度恢复、可视化查询和业务工作流。它保持 domain/application/infrastructure/API 的内部边界，但不把整个平台功能发布成供外部量化脚本使用的 Python 包。底层量化语义、算法、类型与技术制品公共契约属于独立 WealthQuant。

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
- adapter 只导入实际源码或制品公开导出的入口、领域类型、窄端口与 provider；开发通过 editable 路径装配相邻源码，不在业务代码中拼接 `sys.path` 或导入库私有模块。跨仓 ORM 和直接访问库内部存储仍禁止；公开接口名称含 repository 或 store 不等于私有，也不能绕过库调用第三方量化引擎。
- application 定义平台作业步骤、依赖、权限与资源要求；adapter 将执行规格装配为公开领域调用并转换结果和错误。OS 可以组合数据准备、因子、策略、组合与回测调用，不复制其中的算法。
- 短查询和有界轻量计算可以进程内调用；长任务由 Worker 调用。一个 ProgramRun 可关联 0..N 个技术 Run，实际不存在的技术身份不得伪造。
- 纯计算直接调用领域 API，不强制创建 Workspace、技术 Run 或制品。需要 I/O 组合入口时才创建 Workspace；需要长期留存时调用 WealthQuant 公共序列化与 writer/reader，缺少契约则登记具体缺口。
- WealthQuant 定义技术 Schema、内容身份、编解码与 writer；WealthOS 提供存储、挂载、访问权限、容量、保留期和备份恢复，保存稳定引用、业务关系与展示投影。不得复制 writer、自定替代技术格式或就地改写内部 SQLite、Parquet 和技术注册表。
- WealthOS 拥有策略制品登记与宿主加载契约、Python 与可选依赖环境、provider 和凭证注入。WealthQuant 提供作者调用协议与 Runner，不承担策略包部署、HTTP 服务或常驻 Worker。
- WealthOS 实现授权分页、筛选、排序、单位显示、绘图投影和展示降采样；保持完整结果引用及原值读取，标明降采样方式，不生成新的收益、回撤、IC、风险或其他金融统计。

详细职责与当前来源见[WealthQuant 集成架构](../overview/wealth-quant-integration.md)。新版 Workspace 与领域 API 按当前源码逐项验收，源码装配通过不表示旧领域接口已经迁移；非开发发布另验制品。

## 宿主运行时

- WealthOS 在开发中固定 Python、WealthQuant 源码 commit/工作树摘要、策略输入、可选依赖和环境摘要，派发前及重试时检查代码漂移；非开发发布另固定 wheel/hash。存储可用性及资源配额由宿主验证。
- Worker 负责排队、并发、lease/心跳、attempt、硬超时、进程终止与资源回收。进程或容器提供 CPU、内存、磁盘和输出容量边界；库的协作取消不等于任务已终止。
- Workspace 只管理进程内资源。宿主借入的资源由宿主关闭，公共资源工厂创建的资源按库契约关闭。secret 按任务所需范围注入，不进入请求正文、日志或制品。
- 平台从首个 Worker 闭环提供队列延迟、耗时、资源用量、attempt 和日志关联；库的量化诊断作为结果消费。进度只展示实际阶段或公共契约提供的进度。
- 平台调度决定何时、何处执行；库的回测事件循环、计算步骤和交易规则保持在量化领域内。`LocalResearchRunner` 是可选的同步研究证据操作，不替代平台调度与恢复。

## API 与事务

- 路由只处理 HTTP 鉴权、DTO 转换、用例调用、响应和错误映射，不实现业务 SQL 或量化算法。
- 应用用例拥有 WealthOS 数据库事务；WealthQuant 运行不能参加同一个分布式事务。
- 长运行使用 outbox、幂等请求、lease、attempt 和经校验的结果引用；技术写入与平台数据库提交不保证原子，结果已写出而关联/投影失败时应复用原引用恢复，重试不重复写业务事实。
- 平台恢复记录未完成步骤、租约和执行尝试；算法 checkpoint 只按库公开契约传递。只有完成中断续跑验证才声明可从 checkpoint 继续，否则按固定输入重跑或复用已完成结果，并保留新 attempt。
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
- 状态、权限、幂等、审计、环境装配、资源隔离、可观测性、错误恢复和数据迁移均有对应证据。
