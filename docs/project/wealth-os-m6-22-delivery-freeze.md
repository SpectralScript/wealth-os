# M6.22：交付验证与发布准入固化

状态：`COMPLETE_DEVELOPMENT_SCOPE`
日期：2026-08-20
适用工程：WealthOS

## 结论

WealthOS 与 WealthQuant 的 development 范围分离交付已通过代码、依赖、容器、数据库、备份恢复和
真实 Chrome 用户路径验证。WealthOS 只经唯一 QuantGateway/Quant Worker 消费固定
`wealth-quant==0.1.0a6` wheel；旧 L1—L4 内核、数值内核、ORM、writer、专属 API、测试和 migration
均保持物理不存在，来源控制面与 WealthOS 业务事实继续由平台持有。

本记录只证明当前源码与 development 发布准入，不冒充 staging/production 部署。首次非开发部署仍须
重新执行 M6.1 只读盘点，提供目标环境 secret、不可变 API/Web 镜像 tag/digest、备份和恢复证据，
再由受控 `deploy` 流程发布。

## 发布阻塞修复

- 新增 `quant-optimization` extra，显式安装 `wealth-quant[optimization]`；所有开发、测试和 production
  架构都具备 CVXPY/组合优化运行时。
- Qlib 继续只在 AMD64 安装；ARM64 不再依赖 Qlib 间接带入 CVXPY，也不恢复平台内 Qlib 实现。
- API production 镜像显式安装 optimization extra，避免开发测试通过而生产运行时缺失。
- M6.18C 已删除旧 Data Platform S3 实现及其测试，因此同步退役无执行对象的 `s3-amd64` job、
  `wealth-os-ci s3` 入口和条件 skip；核心 API 测试现在要求零 pytest skip。
- 受影响的遗留执行来源快照已重新审计并更新，确认没有恢复 broker、外部写入或源码执行装配。

## 验证实证

### 容器与自动化

- `./scripts/wealth-os-ci policy`：政策、迁移、契约、负向样本、CLI、Compose 与备份脚本门禁通过。
- `./scripts/wealth-os-ci full`：本机 linux/arm64 容器构建通过；API Ruff、Mypy（212 个源码文件）、
  全套 pytest 与零 skip 审计通过；Web lint、typecheck、47 个测试文件/210 项测试和 Next.js production
  build 通过。
- `./scripts/wealth-os-ci backup`：空库完整迁移到 `20260820_0127`，不可变 dump/manifest 生成成功；
  损坏备份、源库目标与非空目标均 fail-closed；同一备份连续恢复两个隔离目标成功。

### Development 数据库与服务

```text
head=20260820_0127
removed_objects=0
required_indexes=10
exact_duplicate_index_groups=0
retired_tables=0
retired_schemas=0
source_control_tables=3
alembic check: No new upgrade operations detected.
```

API、Web、PostgreSQL、Redis、Data/Research Worker 与 Scheduler 均运行；API `/health` 对数据库、Redis
和本地制品存储返回 `OK`，两个 Worker 均返回 `pong`。

2026-08-20 在 a6/OS01 工作树上重新同步 ARM64 development 共享虚拟环境并重建 API/Web 镜像；运行时
确认 `wealth-quant==0.1.0a6`、`wealth-quant.public/v1` 与 `workflow.pit_signal_backtest`，OS01 Gateway
纵向切片测试通过，API/Web、PostgreSQL、Redis、Data/Research Worker 与 Scheduler 全部恢复健康，
数据库保持在 `20260820_0127`。本次恢复没有重置数据库，也不替代下文已有 Chrome 验收的未来重验。

### Chrome 用户路径

真实 Chrome 验证完成以下链路：

1. `/login` 正常渲染；未认证访问 `/data/assets` 精确重定向到
   `/login?next=%2Fdata%2Fassets`。
2. 使用 development 合成账号登录后回到 `/data/assets`，标准数据目录展示 27 项产品投影。
3. 打开 `cn_a_instruments` 的“Snapshot 与分区”，API
   `/api/v1/quant/data/snapshots?...` 返回 200；空库页面显示“尚无 WealthQuant L2 Snapshot”，并明确
   不回退到已退役 writer。
4. Chrome Console 为 0 error、0 warning；API 日志中注册 201、登录 200、标准目录 200、Snapshot 200。
5. 验证后退出登录并精确删除合成账号、会话、审计和角色关联，复核残留为 0。

## 发布边界

当前代码可以固化到功能分支并通过 PR 进入远端 CI。production workflow 只接受手工触发或 `v0.*`
标签，且依赖目标环境已配置的不可变镜像；在缺少目标镜像 digest、M6.1 非开发证据与 production
运行确认时，不创建生产标签、不声称已经部署 production。
