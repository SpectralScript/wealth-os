# WealthQuant 非开发环境准入手册

状态：M6.17 单一量化权威已生效
适用范围：首次 staging/production 部署 WealthOS 与 WealthQuant

## 原则

WealthQuant 是唯一量化技术权威。准入流程只能决定某个非开发环境是否允许启动，不能选择 `legacy`、开启 shadow 双跑或把量化计算回退给 WealthOS。

development 已按绿地事实完成迁移。首次 staging/production 部署仍必须重新执行 M6.1 只读盘点，并保留不可变证据、审批引用和回滚到上一部署版本的操作能力。回滚部署不等于恢复已删除的 WealthOS 量化实现。

## 1. 形成准入证据

在目标环境执行只读盘点并取得 `COMPLETE`：

- 固定 WealthQuant package/public API 版本与 compatibility manifest；
- 验证目标对象存储、数据库、runtime root 和 Qlib provider 的身份与权限；
- 对代表性 L1—L4、研究、模型、回测、风险和优化输入执行结构化契约测试；
- 记录数据范围、artifact/snapshot hash、可选依赖状态和失败关闭结果；
- 不复制 secret，不启用双写，不创建第二份平台量化事实。

把盘点报告、测试摘要、变更窗口和回滚负责人纳入同一变更单，计算获批证据的 `sha256:` 内容哈希。

## 2. 配置准入

非开发环境必须同时设置：

```text
WEALTH_QUANT_PRODUCTION_INVENTORY_STATUS=COMPLETE
WEALTH_QUANT_CUTOVER_AUTHORIZED=true
WEALTH_QUANT_CUTOVER_APPROVAL_REFERENCE=<change-or-approval-id>
WEALTH_QUANT_CUTOVER_EVIDENCE_HASH=sha256:<approved-evidence-hash>
```

Qlib 能力另需 `WEALTH_QUANT_QLIB_PROVIDER_URI`。API 与 Quant Worker 的 `WEALTH_QUANT_RUNTIME_ROOT` 必须指向同一受控持久存储。

不存在 `WEALTH_QUANT_PORTFOLIO_OPTIMIZATION_MODE` 或 development authority 配置；出现这些旧变量应当视为配置漂移并清理。

## 3. 部署与验证

1. 先运行 `./scripts/wealth-os-ci policy` 与 compatibility probe；
2. 滚动一个 API/Worker 实例，读取 `/api/v1/quant/authority`；
3. 确认 `schema_version=wealth-os.quant-authority/v2`、`authority=wealth_quant`，所有计划使用的能力 `selected_backend=wealth_quant` 且 `ready=true`；
4. 执行代表性结构化任务，核对 snapshot/artifact/result identity 与审计引用；
5. 扩大实例前确认不存在 legacy API、技术 ORM writer、直接 `wealth_quant` 旁路导入或重复 Gateway 构造点。

## 4. 故障处理

版本不兼容、公共能力缺失、可选依赖不可用、数据身份漂移或资源越界时：

1. 停止扩大部署并保存 evidence hash、任务 ID、镜像和配置；
2. 让请求失败关闭，不调用隔离旧算法，不合并新旧事实；
3. 回滚到上一套仍以 WealthQuant 为唯一权威的已验证部署版本；
4. 修复 WealthQuant 包、数据或运行时依赖后重新走准入；
5. 任何恢复 WealthOS 量化实现、legacy/shadow 配置或双写的变更都应被 M6.17 policy 门禁拒绝。
