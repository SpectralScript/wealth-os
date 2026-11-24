# OS-P02-S06 真实数据闭环续验

验收日期为 2026-11-23。真实数据的固定浏览、授权、冻结、构建、就绪检查和故障恢复已通过。两次真实观察的行情值一致，真实数值更正仍待取证。OS-P02-S06 和 P02 保持部分完成。完整身份、测试与制品哈希见[机器证据](wealth-os-real-data-closure-evidence.json)。

## 前置和环境

- WealthOS 在 `feat/wealth-quant-integration` 的 `79efe801a41ed778827ab2c166af87fbd868676e` 上开工，保留已有工作树变更。开工时 S05 的 131 项审阅输入和 134 项制品哈希均匹配。[前置核对记录](evidence/os-p02-s06-headless-closure/baseline.json)
- API、唯一 QuantGateway 和平台 Worker 直接使用相邻 `wealth-quant` 的 editable 源码，版本 `0.2.0`，commit `5bb0d25a77b575b91a6316d698c1b6b94fd97293`。源码摘要为 `d7c6d2268087248d9a74420c8ee04d8d52c4adc1682052837debac0131748f05`，环境为 `sha256:c727b28448feb7f6cc2472f05298c46fe6f8362e54abe232ff4b960ea8a6e440`。两份旧 wheel 仅核对历史 SHA-256。此次未构建或安装 wheel。
- 在线取样通过 WealthQuant 公共 `Workspace.raw.prepare/publish` 完成，由现有 TuShare 配置仅请求一次。平台仍通过同一离线 `data.prepare` Worker 发布固定计划，通过 `dataset.create`、`dataset.check` 保存和验证固定 Dataset。WealthOS 负责授权、宿主冻结、执行、查看与恢复。量化数据和技术制品均由 WealthQuant 公共契约读取或写入。

## 样本与观察

| 观察 | TuShare 取得时间（北京时间） | 日行情固定版本 | 配置 | Dataset |
| --- | --- | --- | --- | --- |
| A | 2026-10-24 22:48 | `sha256:d8dff7fc3f74…` | `s06_fixed_a` | `sha256:635b1248de9a…` |
| B | 2026-11-23 09:23 | `sha256:dc741d44a61d…` | `s06_fixed_b` | `sha256:481ae2e23924…` |

两次观察均为 `000001.SZ` 的真实 `daily_prices`，范围为 `[2026-09-01, 2026-10-01)`。各 21 行的证券、交易日、开高低收、前收、成交量和成交额逐项一致。B 产生新的来源快照、RawReadPlan、DataVersion 和授权引用。复权、每日指标、交易日历沿用同一组已授权固定依赖。B 入库后，在同一公共仓库明确读取 A，仍返回 A 的固定版本和查询身份。[真实刷新记录](evidence/os-p02-s06-headless-closure/real-observation.json)

Dataset 使用 `[2026-09-21, 2026-09-24)`、explicit 股票池、三项特征 `book_to_price`、`total_return_1d`、`close_to_moving_average_5d` 及冻结的标准就绪策略。A 在 WealthOS 发布 B 前已完成构建和就绪检查。B 通过页面显式选择固定版本后另行冻结，生成独立配置和 Dataset。两份 Dataset 的公开 `verify`、`readiness.require_ready` 均通过，公开逐项质量与 HTTP 投影一致。选定窗口各三行的公共 Python Query、Gateway、HTTP 和页面数据及查询身份一致。[完整版本、配置与运行身份](evidence/os-p02-s06-headless-closure/verified-chain.json)

## 浏览器和故障恢复

按用户许可使用 Playwright 驱动本机无头 Chrome 157.0.8103.79。在独立 development 的 API、Postgres、Redis 和实际 Worker 上执行，无需解锁 Mac。

| 操作 | 实际结果 |
| --- | --- |
| 打开 `/data/assets?item=cn_a_daily_bars&feature=storage`，依次选择 A、B，运行有界查询 | A、B 各显示三行，页面的字段值和查询身份与真实 HTTP 响应一致。[固定 B 预览](evidence/os-p02-s06-headless-closure/desktop-b-preview.png) |
| 打开 `/data/assets?item=cn_a_daily_bars&feature=inputs`，回读 A，明确选择 B 并冻结、构建 | A 保持原引用，B 保存为独立 Dataset。用 Enter 触发 B 的输入验证后，实际 Worker 运行成功。[B 用户操作与 Worker 结果](evidence/os-p02-s06-headless-closure/b-browser-result.json) |
| 临时移出隔离环境内 A 的受管准备归档，再检查 A | 返回 HTTP 409，页面撤销已就绪状态和验证动作，B 仍可读且就绪。新发起的 A 准备运行以 `data_archive_missing` 失败，未产生结果引用。[归档缺失页面](evidence/os-p02-s06-headless-closure/desktop-a-unavailable.png) |
| 将原目录按字节恢复，点击「恢复后重新检查」 | A 再次通过。配置快照、Dataset 引用和技术字节、原准备/构建/验证终态以及新失败终态保持原记录。[恢复页面](evidence/os-p02-s06-headless-closure/desktop-a-restored.png) [恢复断言](evidence/os-p02-s06-headless-closure/recovery.json) |
| 另一账号读检查端点，390×844 移动视口回读 B | 两条私有检查均返回 404。页面宽度保持 390px，表格可局部横向滚动。桌面为 1440×900，两视口均无意外浏览器错误。[移动截图](evidence/os-p02-s06-headless-closure/mobile-b.png) [浏览器记录](evidence/os-p02-s06-headless-closure/browser-report.json) |

定向 pytest 共 28 项通过，覆盖固定 A 与后续 B 的合成回归、Dataset 执行、就绪和依赖边界。[JUnit](evidence/os-p02-s06-headless-closure/targeted.xml) 合成更正沿用回归用途。从 `apps/api` 使用源码开发虚拟环境复跑：

```bash
../../infra/quant-development/.venv/bin/python -m pytest \
  tests/test_input_configuration.py::test存在修订B时固定A的Query与Dataset创建恢复选择保持一致 \
  tests/test_fixed_dataset_execution.py tests/test_dataset_readiness.py \
  tests/test_python_package_architecture.py
```

预期 28 项通过。若失败，先核对前置源码身份与公共契约，再按失败断言检查固定版本选择、Worker 投影和归档，保留已有终态。浏览器及归档校验用的脚本与结果一并保存。[证据清单](wealth-os-real-data-closure-evidence.json)

A、B 各自的准备目录和 Dataset 目录已按验收身份复制到本机私有归档 `var/data/wealth-quant/acceptance/os-p02-s06-20261123`。其中 229 个文件的 SHA-256 与验收目录一致，摘要见[归档清单](evidence/os-p02-s06-headless-closure/verified-chain.json)。原始市场数据保留于本机忽略目录。验收使用独立服务、数据库和测试账号，已回收。[回收记录](evidence/os-p02-s06-headless-closure/headless-cleanup.json)

## 待验边界和下一轮

真实 B 当前仅证明新的来源观察和版本隔离。S06 的最后一项需要已授权的小范围真实更正，能够通过公开 RawReadPlan/DataVersion 查到至少一项行情字段差异，再复跑 A 不变、显式选择更正版、Worker 冻结与验证、缺档失败和恢复。差异以公共 Query 结果为准。本次样本范围只覆盖当前重述的三项特征和标准就绪策略。训练标签、完整 PIT、其他股票池及非开发发布各按对应轮次验收。

下一可继续 **OS-P02-S06 真实更正补验**。拿到合格更正并关闭 P02 后，核心主线进入 **OS-P03-S01 因子目录与详情**。因子固定输入桥接在 OS-P03-S02 准入。
