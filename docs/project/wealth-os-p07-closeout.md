# OS-P07 阶段收尾

2026-11-25 · 十二轮源码开发验收完成。以同一合成 CNY 账户和受控时钟验证投资闭环。收尾逐一复核 S01–S12 与 P04-S08 的 13 份验收清单、123 份证据文件，确认相邻 WealthQuant 源码 commit、工作树摘要及开发依赖锁与 S12 一致。[阶段机器记录](wealth-os-p07-closeout-evidence.json)

## 成果和收尾修复

| 范围 | 验收结果 |
| --- | --- |
| S01–S03 研究 | 本人项目可关联外部材料和固定量化制品，记录正反证据、假设、结论版本及人工事件处置。撤权和失效有历史依据。 |
| S04–S07 账本、估值和绩效 | 期初与离线账单确认、冲销、固定估值串成同一账户事实链。单份连续确认账单的区间绩效与 WealthQuant 公共结果一致。 |
| S08–S10 风险、建议和决定 | 同一平台 Worker 执行风险及调整候选。平台保存业务阈值、限期例外和正式人工决定。冻结决定可追溯研究、估值、原生策略、风险和候选。 |
| S11–S12 核验与复盘 | 关联原确认回执及成交行，记录差异、复盘和改进行动。建议计算失败仍可推迟或拒绝，归因缺少基准时仍可完成事实核验。 |

- 并发追加复核时，页面保留进入表单时的版本、已选事实和录入内容。保存遇到 409 后读取最新版本，用户显式采用新版并重新预览后才能保存。
- 撤回后发生的成交须按偏差记录。用户从「部分完成」改为「存在偏差」时可沿用已选成交、估值和基准。取消复核退出当前草稿，历史链接支持键盘切换及新标签打开。
- 更新阶段状态和投资模块总览，归档本次复验。决定、账本、复盘与审计归 WealthOS，估值、风险、优化与绩效继续通过唯一 Gateway 消费 WealthQuant 公共 API。

## 复验

隔离环境使用相邻 editable 源码、PostgreSQL、Redis、Celery 及 Docker 运行容器。Chrome 以无头模式在 1440×900 与 390×844 复验跨会话 409、保留草稿、显式换版、重新预览、保存偏差、历史回链及只允许本人账户读取。实际 PostgreSQL 核对两份复核审计、唯一当前成交归属，以及复盘前后账本与运行记录。[浏览器记录](evidence/os-p07-closeout/chrome.json) [并发提示](evidence/os-p07-closeout/desktop-review-conflict.png) [窄屏](evidence/os-p07-closeout/mobile-reviewed.png) [审计结果](evidence/os-p07-closeout/runtime.json)

从仓库根目录运行定向复验。预期 API 保留成交归属和历史、Web 仅在显式换版并预览后保存。若失败，先核对当前复核版本、原确认回执及冻结证据摘要。

```bash
./scripts/wealth-os-ci development
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest -q \
  tests/test_investment_cycle.py tests/test_decision_outcomes.py)
npm run test --workspace web -- src/features/review/decision-outcomes-workspace.test.tsx
```

## 阶段边界

- **非开发发布**由 OS-P08-S07 核验不可变 wheel/hash、目标环境升级及回滚。
- **真实客户数据和外部客户端联调**须使用明确授权的账单与材料。当前证据来自合成账本、已核准的策略归档、材料定位链接及人工复核。
- **多币种、任意多账单区间、改进行动调度**按各自公开契约与后续产品需求推进。券商写入、自动下单和实盘交易属于产品排除项。

**下一核心轮为 OS-P08-S01 运行工作台。** 使用 P01 的运行控制台、P03 因子结果、P04 策略结果和 P06 周期异常的现有接口，按启用范围聚合摘要并保留来源权限。[下一轮开工卡](wealth-os-development-plan.md#14-下一轮开工卡与复用提示词)
