# OS-P05 阶段收尾

## 开发交付

- 策略比较和人工复核契约归入领域层。HTTP 继续导出原类型，OpenAPI 清单一致。应用层依赖、状态语义和能力登记均通过检查。
- 历史 `0.1.0a6` wheel 探测直接检查现有 Gateway 消费面。旧风险入口仍声明，缺失 `wealth_quant.modeling` 的制品无法准入。开发以相邻 editable 源码为准。
- Next.js 和 ESLint 配置升至 `15.5.29`，TypeScript ESLint 升至 `8.74.0`，Next.js 的 PostCSS 依赖固定到 `8.5.33`。用 CI 固定的 npm `11.12.1` 干净安装后，审计从 8 项降至 0 项。CI 接受显式零风险基线，仍阻断未登记风险、无效审计报告和逾期登记。新复审日期为 2026-12-24。[Next.js 公告](https://github.com/advisories/GHSA-7qx7-33qx-rqx2) [PostCSS 公告](https://github.com/advisories/GHSA-fxqj-rqcc-2cmp) [minimatch 公告](https://github.com/advisories/GHSA-g3hv-75wg-m249)

WealthQuant 源码为 `5bb0d25a77b575b91a6316d698c1b6b94fd97293`，实际源码摘要为 `d7c6d2268087248d9a74420c8ee04d8d52c4adc1682052837debac0131748f05`。冻结开发锁 SHA-256 为 `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868`，`uv sync --frozen --check` 无需变更。保留相邻工作树已有改动。

## 真实归档回放

使用已获准的 P02-S06 观察 A，复制并逐一核对 57 份文件，复用该观察的固定行情、复权、每日指标和交易日历版本。样本为 `000001.SZ`，研究区间为 2026-09-14（含）至 2026-09-25（不含），使用 `book_to_price` 和 `forward_adjusted_return_1d`。

用当前时点新建配置时，公共标签读取因归档日历覆盖不足拒绝计算。回放在独立验收数据库还原 P02-S04 记录的 2026-10-24 15:08:10.277779 UTC 可知时点，再用公开 API 冻结并派发。原归档字节经复核，未向数据供应商发出新请求。按当前时点执行带标签的生产或周期研究任务时，需要覆盖相应日期和未来标签区间的日历版本。

同一平台 Worker 完成固定 Dataset、两套 Ridge 训练和独立开发验证。两侧各训练 3 个样本，并对同一个开发会话生成 1 条预测。锁定测试只展示窗口和样本数。候选制品缺失时运行失败并保留人工采用决定，恢复制品后可回读历史运行。

人工回滚生成新的决定和申请，恢复基线预测摘要、Runner 输入指纹及原生技术运行 ID。原基线和候选结果保持可回读。直接 Python Runner 与平台 Worker 的固定输入指纹、模型版本及策略决定一致。[真实归档](evidence/os-p05-closeout/real-archive.json) [原生结果核验](evidence/os-p05-closeout/verification.json)

## 回归

复核 S01 至 S06 的 148 份历史证据。API 897 项、Web 284 项和 WealthQuant 公共契约 37 项通过。Ruff、mypy、OpenAPI、前端 lint、类型检查、生产构建、项目门禁和源码消费盘点通过。

无头 Google Chrome 使用 1440 × 900 和 390 × 844 视口。从「实验与回测」查阅同口径比较，在「策略目录」以键盘登记采用和回滚，再从运行控制台核对每次冻结的模型与预测。失败页保留固定引用，窄屏能回链到开发验证，跨账号读取返回 404。[Chrome 记录](evidence/os-p05-closeout/browser-report.json) [桌面对照](evidence/os-p05-closeout/desktop-comparison.png) [回滚结果](evidence/os-p05-closeout/desktop-rollback.png) [窄屏历史运行](evidence/os-p05-closeout/mobile-historical.png) [机器证据](wealth-os-model-closeout-evidence.json)

## 后续准入

| 边界 | 已核验事实与解锁条件 |
| --- | --- |
| 锁定测试与试验预算 | WealthQuant 的公开凭据和试验账本通过源码契约测试。WealthOS 继续保存锁定区间、成员摘要与比较历史。正式访问由研究负责人提供独立凭据、预算及试验记录后验收。 |
| 完整可靠度和交易成本 | 当前样本仅有一个开发配对，Rank IC 为空。公开可靠度及成本场景通过库侧样本测试。正式研究结论需要多外层折、参考与对照、稳定性及正交易成本等固定证据。 |
| 其他模型与外部执行 | WealthQuant 候选 provider 公共契约通过库侧测试。WealthOS 当前研究闭环验收 Ridge，其他模型由后续扩展按实际依赖和制品准入。真实组合与人工决定进入 P07，交易由用户在外部执行。 |
| 发布及目标平台 | 本轮验证源码开发装配和本地 QA。非开发环境独立核对 wheel、哈希、构建和发布权限。目标 Linux CI 以对应 runner 实测为准。 |

下一核心轮是 **OS-P06-S01 运行计划**。可使用已验收的策略版本和固定输入身份定义交易日历、频率、截止时间、资源预算与启停。启用模型时，后续派发应冻结实际采用决定及其模型和预测引用。
