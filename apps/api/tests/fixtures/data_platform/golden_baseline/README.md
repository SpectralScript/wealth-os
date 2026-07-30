# 数据平台五资产正确性基线

本目录是 `DM-00B` 冻结的离线 golden evidence。它只包含固定 RawObject
导出、canonical JSONL、Snapshot/Release manifest 和校验锚点；校验过程不会
导入 `app.datahub`、旧 application service、ORM 或数据库。

权威元数据在 `manifest.json`：每个文件均声明来源、生成/复核命令、时间语义
和适用范围。`manifest.sha256` 锚定 manifest 的 canonical JSON 语义哈希。
日线与交易日历在旧 contract 中没有 `ingested_at`，此处以 `null` 明确记录，
不为对账伪造字段。

从仓库根目录运行：

```bash
uv run --project apps/api python \
  apps/api/scripts/verify_data_platform_golden_baseline.py \
  --bundle apps/api/tests/fixtures/data_platform/golden_baseline \
  --emit-hashes
```

验证器会同时检查文件哈希、schema、字段类型、主键唯一性及稳定顺序、
三时态范围、覆盖、质量结果、Snapshot/Release 引用和 manifest 哈希。
