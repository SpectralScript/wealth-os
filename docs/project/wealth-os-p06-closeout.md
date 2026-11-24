# OS-P06 阶段收尾

核验日期：2026-11-25

OS-P06 五个核心轮次通过源码开发验收。S03 连续模拟尚未闭环，记录为 SIM-G01。最近一次触发、冻结输入和结果见[收尾证据](wealth-os-p06-closeout-evidence.json)。

## 修复与真实归档复验

- WealthOS 按原计划的截止时点核对日历。当日的固定休市证据在截止前已可知时，迟到扫描仍可记为跳过。恰好截止或之后才可知的日历记为错过，并保留日历证据不足的通知及原触发。补跑继续使用实际发起时间核对输入。
- WealthQuant 为 TuShare 提供显式的采集时点发布选项。标准版本的 `known_at` 取归档快照的原始采集时间，发布配方绑定原始版本和快照。历史研究的默认口径保持日终，已保存版本可继续回读。
- 复用 P04 已授权的沪市归档，调用公开发布入口生成调度日历。原采集时间为 2026-11-03 12:30:12（北京时间）。用受控时钟在 2026-11-12 19:15 派发 `600000.SH` 的固定策略计算，保留 P04 策略实现和参数，按当前源码重新登记安装制品。同一平台 Worker 完成固定输入准备、Dataset 物化和策略执行，原生结果通过验真。
- 另用同一真实日历重放 2026-10-31 休市记录迟到的情况。11 月 3 日才采集到的证据无法将 10 月 31 日的错过改为跳过。触发留下告警，未派发计算。[正常运行](evidence/os-p06-closeout/real-result.json) · [迟到告警](evidence/os-p06-closeout/late-result.json)
- 两条原策略运行回归切换到 S02 共用的策略服务入口，重新验证正常派发、授权撤销和失败结果回读。

## 调度日历准备

使用 WealthQuant 公共的 `TushareConfig().create_provider(calendar_from_capture=True)`，把该来源和已归档的 `trading_calendar` 快照编号传给 `create_standard_service(repository).publish_from_snapshot`。所选原始范围须覆盖目标日及上一交易日。返回的标准版本应同时带原始版本引用和原采集时点。对同一日选择具有时窗内可知证据的版本，再由平台登记对应账号的固定引用。[登记命令](wealth-os-automation-plans.md#登记日历与复验)

从仓库根目录运行以下回归，检查截止前、截止时及截止后的三种情况。

```bash
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest \
  tests/test_automation_scheduler.py -k 迟到扫描 -q)
```

预期三项通过。若失败，核对原计划时区及截止、归档 `known_at`、触发状态和通知原因，检查是否曾登记 ProgramRun。

## 回归结果

逐项核验了 P06 六轮清单中的 36 份证据。API 全量 912 项、PostgreSQL 专项 34 项、WealthQuant 相关测试 72 项、Web 284 项均通过。源码装配、依赖锁、消费盘点、OpenAPI 及静态门禁通过。隔离 PostgreSQL 应用迁移到 0146，确认两条触发和三个成功的 Worker 操作。无头 Chrome 在桌面验真原生结果，在窄屏用键盘定位错过触发并核验跨账号访问限制。[浏览器记录](evidence/os-p06-closeout/browser-real.json) · [桌面](evidence/os-p06-closeout/desktop-real-trigger.png) · [窄屏](evidence/os-p06-closeout/late-mobile.png)

## 仍需完成的准入

| 问题 | 现状和关闭条件 |
| --- | --- |
| SIM-G01 连续模拟 | 复跑了账户快照、连续研究组合及模拟观察。上一批恢复仍只接受同一固定输入，新增信号和会话时拒绝。ETF 逐日观察适配可在同一进程使用回调推进，公开接口未提供可在新进程验真的原生父状态和下一批输入凭据。WealthQuant 须产出连续两次触发的原生父子制品，覆盖持仓、可卖批次、现金、固定信号和行情版本，再由 WealthOS 同一 Gateway 和平台 Worker 验收去重、暂停恢复和授权回读。仅阻断 OS-P06-S03。[准入条件](wealth-os-continuous-simulation.md) |
| 其他市场与实时运行 | 本轮实际归档限沪市一证券和两个历史触发。启用其他市场或时窗时须具有各自当时可知的固定日历。本轮未请求实时供应商。 |
| 目标环境发布 | 本轮验证相邻 editable 库及冻结开发锁。部署升级、wheel/hash 和目标运行环境留到 OS-P08-S07。 |

还复验了完整回放这一替代路径。把在父区间内生效的信号补入后，旧区间成交从 1 笔变为 3 笔。把新增信号安排到下一会话执行时，旧区间成交数值相同，但日账和成交记录的原生前缀仍变化。需要库侧公开验证旧前缀并绑定已保存父制品后，才能用于连续模拟。[复验探针](evidence/os-p06-closeout/sim-prefix.py) · [实际对照](evidence/os-p06-closeout/sim-prefix.json)

下一核心轮为 **OS-P08-S01 运行工作台**。工作台可读取已验收的 P06 触发、通知和 ProgramRun 引用。
