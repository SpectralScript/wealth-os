# OS-P07-S12 投资闭环验收

2026-11-25 · 源码开发验收通过。OS-P07 十二轮均有验收证据。相邻 WealthQuant 使用 editable 源码，源码 commit 为 `9004e7f0d8d9dcb91f9d24fcd20a2d20b57309bd`，工作树 SHA-256 为 `73cbd4b0eb4e555c104a55242fc56956a24d2c2e2894863997b4f0c61f103c4d`，开发依赖锁 SHA-256 为 `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868`。开始和结束的源码身份一致。P07-S01 至 S11 与 P04-S08 共 12 份前置清单、113 份文件逐一核对摘要。[验收清单](wealth-os-investment-cycle-evidence.json)

## 同一账户的两条路径

| 检查点 | 验收结果 |
| --- | --- |
| 研究、组合与风险 | 同一合成 CNY 账户使用含正反证据的获批结论、已确认账单、固定估值和风险处置。在同一平台 Worker 重放已归档的 P04 策略，核对原策略摘要和新制品的原生结果引用。 |
| 建议与正式决定 | 平台 Worker 计算固定候选，Chrome 保存人工接受。决定固定研究结论、策略制品、估值、风险和建议摘要。Chrome 逐一打开原研究、策略运行、估值和风险回链。 |
| 事实与复盘 | 独立测试实例推进业务时钟，样本成交晚于 Chrome 保存人工决定的时点。使用 API 确认离线账单，Chrome 关联确认回执与原始第 8 行，保存部分完成、差异和改进行动。归因结果与 S07 接口逐字段一致。 |
| 建议执行失败 | 在原平台 Worker 的执行器响应处注入一次 `input_invalid`。运行登记为 `FAILED` 且没有结果投影。API 对接受请求返回 409，Chrome 可继续查看已有事实并记录推迟、拒绝和取代。 |
| 归因不可用 | 用可读取、仅含起点的固定指数版本复验。保留同一确认成交、实际估值与原决定，Chrome 保存人工复盘。冲销后拒绝再次使用原成交行，历史核验及原证据摘要仍可查。 |
| 权限与审计 | PostgreSQL 对齐研究、估值、风险例外、候选、决定、回执和复盘的主体。另一个账号对七类对象的详情均收到 404，API 回归覆盖本人只读角色写入 403。决定与复盘没有增加订单、交易或运行，样本账单冲销后余额恢复。 |

WealthOS 管理身份、账户、事实确认、决定、复盘和审计。策略、估值、风险、优化和绩效沿用唯一 Gateway 与 WealthQuant 公共契约，数据准备、Dataset、策略、风险和建议沿用同一平台 Worker。修复正式决定从固定链接发起取代时的历史回链，Chrome 验证同地址键盘切换及新标签打开。[运行与审计证据](evidence/os-p07-s12/runtime.json) [Chrome 证据](evidence/os-p07-s12/chrome.json)

## 复验入口与边界

API 回归由 `apps/api/tests/test_investment_cycle.py` 串联同账户的成功与降级路径。已按项目测试规范使用本机 Google Chrome，以无头模式在桌面 1440×900 和窄屏 390×844 验证交互，无需解锁 Mac。隔离环境包含真实 PostgreSQL、Redis、Celery、Docker 运行容器和相邻 WealthQuant 源码。样本账户、凭证和账单均为验收专用，测试后回收隔离服务。各项检查结果和截图摘要见验收清单。

在仓库根目录复跑回归时，先验证源码开发装配，再运行定向用例。

```bash
./scripts/wealth-os-ci development
cd apps/api
../../infra/quant-development/.venv/bin/python -m pytest tests/test_investment_cycle.py
```

提供独立测试 PostgreSQL 的 `WEALTH_OS_EXECUTION_TEST_DATABASE_URL` 后，可复用同一用例验证 PostgreSQL 事务。账单样本和固定业务身份可从本轮证据中核对。[样本账单](evidence/os-p07-s12/follow-up.csv) [运行与审计证据](evidence/os-p07-s12/runtime.json)

本轮使用合成投资账本及受控时钟，P04 重放使用前置轮已核验的归档。生产发布 wheel/hash、真实客户账单、券商连通、多币种和实盘交易均未纳入验收。首次非开发发布仍按 OS-P08-S07 核验制品与升级回滚。

下一核心轮为 **OS-P08-S01 运行工作台**。输入为 P01 运行控制台、P03 因子结果、P04 策略结果及 P06 周期异常的现有接口、状态和权限。[开发计划](wealth-os-development-plan.md#14-下一轮开工卡与复用提示词)
