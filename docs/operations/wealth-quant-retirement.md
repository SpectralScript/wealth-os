# WealthQuant 旧实现与数据退役手册

状态：development-only 绿地退役计划完成
最后核验：2026-08-18

## 当前检查

```bash
cd apps/api
uv run python -m app.cli.wealth_quant_retirement plan --json
```

当前预期退出码为 `0`，状态为 `COMPLETE`，汇总为 1 retired、9 retained、0 blocked、0 ready。
CLI 没有 `apply` 或 `delete` 子命令，也不会连接数据库、对象存储或删除本地文件。

## 为什么没有执行数据删除

项目从未部署 staging/production，所以不存在生产表、生产对象或生产 writer 可供清理。现有
`apps/api/wealth_quant.db` 和本地对象属于 development 状态，清理目标没有精确到具体测试记录或临时
对象；按安全边界统一保留。`COMPLETE` 表示清理分类和适用动作已经完成，不表示“删除了所有数据”。

## 保留项

- WealthOS API、ORM、业务编排、Worker、权限与审计投影；
- QuantGateway 及平台契约映射；
- Alembic migration history；
- development SQLite 和本地数据对象；
- 研究、回测、风险与优化的平台状态、人工采用和恢复证据。

禁止通过目录名或 `wealth_quant` 字样推断上述内容可删除。

## 首次 staging/production 前

1. 删除或覆盖 `NOT_APPLICABLE_GREENFIELD` 部署配置；
2. 使用专用只读身份运行 M6.1；
3. 只有真实报告为 `COMPLETE` 才可做生产能力切换；
4. 对具体孤儿表、行或对象另建精确清单；
5. 完成备份回读、保留期、reader/writer 归零和单独删除授权；
6. 为该批次单独实现并评审执行脚本，不能扩展本 CLI 为任意删除器。

任一非开发环境使用 `NOT_APPLICABLE_GREENFIELD` 时，Settings 必须拒绝启动。
