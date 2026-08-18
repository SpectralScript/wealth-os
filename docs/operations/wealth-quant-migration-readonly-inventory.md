# WealthQuant 迁移生产只读盘点

状态：development-only 当前不适用；首次 staging/production 前执行
最后核验：2026-08-18

项目所有者已确认当前从未部署 staging/production。当前证据状态是
`NOT_APPLICABLE_GREENFIELD`，不是 production `COMPLETE`；以下流程保留用于首次非开发部署。任何
staging/production 环境不得使用 greenfield 状态绕过本手册。

## 目的与边界

本流程为 M6.1 生成 PostgreSQL、对象存储和活跃 writer 的可审计证据。它不迁移数据、不停服务、
不切换 reader/writer、不创建临时表、不写对象，也不授权删除报告中的孤儿候选。

盘点器只有以下外部动作：

- PostgreSQL `SELECT` 和只读 catalog/statistics 查询；连接参数强制
  `default_transaction_read_only=on`，并设置 statement/lock/idle timeout。
- S3 `ListObjectsV2` 和有界 `GetObject`；源码不包含 `PutObject`、`DeleteObject`、upload 或 bucket
  管理调用。
- 报告只输出目标 fingerprint、聚合统计、对象 key fingerprint 和 secret 是否存在，不输出 URL
  密码、access key、secret key、token 或对象 key 原文样本。

## 权限准备

应使用一次性、到期后撤销的专用只读身份，不直接复用 API/Data Worker 的 writer 身份。

PostgreSQL 最小权限：

```sql
GRANT CONNECT ON DATABASE wealth_quant TO wealth_quant_inventory;
GRANT USAGE ON SCHEMA public, data_platform TO wealth_quant_inventory;
GRANT SELECT ON ALL TABLES IN SCHEMA public, data_platform TO wealth_quant_inventory;
GRANT pg_read_all_stats TO wealth_quant_inventory;
ALTER ROLE wealth_quant_inventory SET default_transaction_read_only = on;
```

`pg_read_all_stats` 用于完整观察其它角色的 writer session；缺少该权限时报告不能作为 writer 切换
证据。不要授予 schema/table 写权限、superuser、`CREATEDB`、`CREATEROLE` 或 replication。

S3/MinIO 身份只允许目标 bucket 的 `ListBucket` 和以下前缀的 `GetObject`：

```text
.staging/
raw/sha256/
source_replica/partitions/sha256/
standard/partitions/sha256/
canonical/
snapshots/standard/sha256/
snapshots/manifests/sha256/
exports/
research/
```

显式拒绝 `PutObject`、`DeleteObject`、multipart upload、bucket policy 和 lifecycle 写权限。

## 预检

在目标主机创建权限为 `600` 的独立 inventory env file。它可复用镜像、主机和非 secret 配置，但
`DATABASE_URL` 与 S3 凭证必须替换为上述只读身份。

```bash
./scripts/wealth-os production inventory \
  --env-file /secure/.env.production-inventory
```

默认只运行 `preflight --json`，不发网络请求。只有结果为 `READY` 才进入采集。

首次非开发部署前，如果还没有目标 env file，预检应返回 `BLOCKED_NO_TARGET`；它和当前
development-only 的 `NOT_APPLICABLE_GREENFIELD` 都不能替代 production 报告。

## 正式采集

先使用 metadata 模式评估耗时：

```bash
./scripts/wealth-os production inventory \
  --env-file /secure/.env.production-inventory \
  collect --scope all --confirm-read-only
```

随后在低峰执行 M6.1 完整证据：

```bash
umask 077
./scripts/wealth-os production inventory \
  --env-file /secure/.env.production-inventory \
  collect --scope all --confirm-read-only --exact-counts \
  --observe-seconds 30 --max-references 250000 --max-objects 250000 \
  > /secure/evidence/wealth-quant-m6-1-production.json
```

若对象或引用超过上限，报告必须为 `PARTIAL`。应提高明确上限并重新执行，不能把截断结果标成
`COMPLETE`。大表精确查询超过 statement timeout 时同样保持 `PARTIAL`，需要先评估索引/离峰窗口，
不得移除超时保护。

## 报告解释

报告 Schema 为
`wealth-os.wealth-quant-migration-readonly-inventory/v1`，机器契约位于
`docs/project/schemas/wealth-quant-migration-readonly-inventory-v1.schema.json`。

`COMPLETE` 至少要求：

- PostgreSQL 精确计数已启用且所有相关表完成；
- 外键孤儿查询无失败；
- 对象引用未截断；
- writer 观察窗口不少于 30 秒，并具有完整 stats 可见性；
- 所有受控对象前缀列举完毕；
- 抽样回读无失败，内容寻址对象没有 hash 不一致。

`orphan_candidate_count` 只表示“当前已扫描引用中没有命中”，不是删除授权。任何归档或删除还必须
完成 reader 引用扫描、保留期确认、备份回读与用户批准。

## 证据验收与后续

1. 使用 JSON Schema 校验报告并复算 `evidence_sha256`。
2. 保存目标 fingerprint、执行时间、代码/镜像版本、只读角色授权快照和报告文件 hash。
3. 连续在代表性业务窗口执行，不以单次 30 秒观察证明没有 writer。
4. 将 production 报告引用登记到 M0 台账；只有实际证据满足条件，才能解除
   `WQM-DEC-001/002`。
5. 进入 M6.2 shadow read 前仍保持旧 writer 唯一，禁止 dual-write。
