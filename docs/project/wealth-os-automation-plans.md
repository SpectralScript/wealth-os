# OS-P06-S01 运行计划

在「量化分析 → 策略目录 → 运行计划」选择本人已保存的固定策略申请、已授权交易日历版本和 `strategy.run` 执行配置。支持沪市和深市 A 股日历，时区为北京时间（Asia/Shanghai）。频率可选每个交易日，或每周指定一个工作日。周计划遇休市时跳过该日。计划全程使用固定申请中的策略修订、参数、随机种子和 Dataset。

计划初次保存为停用。启停由本人有权限的账号提交，并核对修订号和记录审计。相同规格重提回读原记录。需要调整规格时，停用旧计划并保存一份新计划。时间与内存预算约束每次隔离尝试，由平台执行目录核对。预检使用左闭右开的本地时间窗，从计划时刻到截止时刻。

## 预检与职责

| 情形 | 预检结果 |
| --- | --- |
| 停用、非指定日、未到计划时刻或已达截止时间 | 无计算请求 |
| 固定日历缺当天记录、记录在当时尚不可知或引用失效 | 日历证据不足，无计算请求 |
| 固定日历明确标记休市 | 休市，无计算请求 |
| 执行配置或其环境摘要漂移，或超出资源预算 | 执行配置不可用，无计算请求 |
| 已开市但固定 Dataset 的区间未覆盖上一交易日、输入授权失效或公共就绪检查失败 | 输入未就绪，无计算请求 |
| 前置条件均满足 | 返回计划 ID、修订、执行配置、现有策略执行规格和固定预检摘要 |

WealthOS 保存计划、启停审计、预算以及稳定引用，使用原策略申请的授权和预检。输入日期中的上一交易日和开闭市由 WealthQuant 公共固定版本提供，就绪由公共 Dataset 检查提供。本轮预检不创建 ProgramRun、attempt 或发件箱记录。策略执行仍由原 ProgramRun 和平台 Worker 承担。

## 登记日历与复验

数据维护人员先用 WealthQuant 公共制品入口发布有来源授权的固定标准日历，再从项目受管运行根目录登记给目标账号。登记复用现有固定数据授权，适用于 `trading_calendar` 标准版本。

```sh
cd apps/api
../../infra/quant-development/.venv/bin/python -m app.cli.data_platform grant-trading-calendar \
  --owner-email RESEARCHER_EMAIL --label CALENDAR_LABEL --version-id DATA_VERSION_ID
```

TuShare 历史研究默认使用交易日日终作为 `known_at`。这种版本在同日 16:15 缺少已可知的开闭市证据。日内计划可用阶段收尾验收的采集时点发布选项，将已授权快照发布成固定日历，再用上述命令登记版本。日历须在计划截止前可知。[发布方式与真实归档复验](wealth-os-p06-closeout.md#调度日历准备)

运行 API 定向回归可使用 `apps/api` 下的开发解释器。

```sh
../../infra/quant-development/.venv/bin/python -m pytest -q tests/test_automation_plans.py tests/test_migrations.py
```

应覆盖默认停用、重复保存、并发修订冲突、只读权限、时间窗和每周频率、无可知日历、休市、输入不足及就绪。预检通过后 ProgramRun 数量应保持不变。失败时先核对计划修订、执行配置摘要、日历发布时点与 Dataset 授权，再查看 API 校验结果。

核对了 P04/P05 的 46 份前置证据，开发锁一致。API 定向回归 111 项、Web 284 项全部通过，Ruff、mypy、OpenAPI、项目门禁和 Web 生产构建通过。实际 PostgreSQL 迁移到 0145。无头 Google Chrome 使用 1440 × 900 和 390 × 844 视口。桌面用键盘完成配置、预算不足后的修正、启用与预检。窄屏回读后停用，跨账号访问受阻。数据库核对了三条人工审计及零策略派发。 [机器证据](wealth-os-automation-plans-evidence.json) [浏览器记录](evidence/os-p06-s01/browser-report.json) [开市输入不足](evidence/os-p06-s01/desktop-input_not_ready.png) [窄屏停用](evidence/os-p06-s01/mobile-disabled.png)

## 下一轮

**OS-P06-S02 调度与补跑**消费已启用计划的 ID 与修订。在实际触发发生时重验时点、日历、输入、资源预算及当前采用的模型，保存精确冻结版本。触发去重、并发、错过触发和显式补跑在该轮接入原策略申请与平台 Worker。
