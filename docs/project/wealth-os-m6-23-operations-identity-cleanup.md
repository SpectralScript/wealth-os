# M6.23 WealthOS 运维身份清理

类型：交付记录
状态：COMPLETE（development-only）
最后核验：2026-08-20

## 结论

WealthOS 的平台运维身份已从历史 `wealth_quant` 收敛为 `wealth_os`：PostgreSQL 数据库与角色、
SQLite 默认文件、CI/test 数据库、ClickHouse 样例、MinIO 管理用户、部署示例主机名、备份目录和
默认容器名均不再复用 WealthQuant 身份。`wealth_quant` Python 包、唯一 QuantGateway adapter、
`wealth_quant_runtime_data`、`/var/lib/wealthquant` 与 `wealthquant-artifacts` 属于真实 WealthQuant
runtime/artifact 契约，明确保留。

本轮只迁移 development 现场；没有连接、启动或修改 staging/production。非开发环境仅更新未来首次
部署所用样例，首次部署前仍须重新验收。

## Development 数据迁移

迁移前现场为 PostgreSQL 17，数据库和登录角色均为历史名称，数据库包含 83 张用户表，Alembic 为
`20260820_0127`，所有用户对象归同一角色所有。

迁移前生成 custom dump 与不可变 manifest：

- 备份目录：`/Users/dengcy/Code/wealth-atlas/.backups/wealth-os/postgres`；
- 文件：`wealth_quant-20260820T134434Z.dump`；
- dump SHA-256：`c14c4a571b0e0ba233cafb9bd79c64a195df3813d0a7708d9bbb7533b70adebf`；
- TOC 条目：963；manifest 自校验通过；
- 保留类别：`migration-baseline`。

随后停止 API、Web、Data/Research Worker 与 Scheduler，保留 PostgreSQL；使用一次性受控 superuser
终止旧库连接，原位执行数据库与角色重命名并轮换 development 密码，再删除一次性角色。角色 OID 与
对象所有权不变，因此不是 dump/restore 重建，也不产生双份业务库。

## 固化门禁

`scripts/verify_wealth_os_m6_23_operations_identity.py` 检查所有活动运维入口的 WealthOS 身份，并
拒绝 PostgreSQL/SQLite/备份/容器/MinIO 的旧身份回流；同时反向保护真正的 WealthQuant runtime 与
artifact 命名，避免把技术边界误清理。

验收范围包括 policy、API、Web、Compose 渲染、备份恢复脚本、migration head、运行健康、Worker ping
和数据库/角色/对象所有权检查。现场证据只对应 development，不可外推为 staging/production 结论。
