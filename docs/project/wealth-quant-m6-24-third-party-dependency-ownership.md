# WealthQuant M6.24 第三方依赖归属收口

状态：已完成
完成日期：2026-08-20
适用范围：WealthOS 消费面与固定 `wealth-quant==0.1.0a6` 发布制品

## 结论

第三方依赖由实际持有 adapter 和错误契约的工程声明。WealthOS 不再直接声明 AKShare、Tushare 或
量化数值框架；来源、优化和 Qlib 运行时分别通过固定 WealthQuant wheel 的 `sources-cn`、
`optimization` 与 `qlib` extra 安装。依赖方向保持 `wealth-os -> wealth-quant`，锁文件中出现传递
依赖不代表 WealthOS 取得该库的 adapter 所有权。

## 归属矩阵

| 依赖组 | 声明 owner | WealthOS 安装入口 | 边界 |
| --- | --- | --- | --- |
| `akshare`、`tushare` | WealthQuant `sources-cn` | `quant-sources-cn` | 来源调用、字段转换、错误和结果契约归 WealthQuant |
| `numpy`、`cvxpy`、`PyPortfolioOpt` | WealthQuant `optimization` | `quant-optimization` | 数值估计、优化和约束复核归 WealthQuant |
| `pandas`、`pyqlib`、兼容依赖 | WealthQuant `qlib` | `quant-qlib`，仅支持架构 | Qlib 初始化、模型调用和安全结果转换归 WealthQuant |
| `pyarrow` | WealthQuant core | 基础 `wealth-quant` | Snapshot、Parquet 和表类型不得成为 WealthOS 公共契约 |
| `boto3` | 两工程各自 adapter | WealthOS 基础依赖；WealthQuant `object-store` | 平台制品存储/迁移盘点与量化对象存储是两个独立 adapter，不共享配置或错误类型 |
| `pypdf` | WealthOS | WealthOS 基础依赖 | PDF Worker 属于平台内容处理，不进入 WealthQuant |

## 安装与工具边界

- API CI、development 镜像和 production 镜像显式安装 `quant-sources-cn` 与
  `quant-optimization`；AMD64 测试环境另装 `quant-qlib`。
- WealthOS 不增加 AKShare、Tushare、NumPy、CVXPY、Qlib 等直接版本约束；版本范围由 WealthQuant
  发布制品控制，WealthOS 只固定 WealthQuant 版本。
- `scripts/generate_akshare_api_catalog.py` 与 `scripts/generate_tushare_api_catalog.py` 是离线产品目录
  生成工具，可在已安装 `quant-sources-cn` 的维护环境中反射第三方包元数据；它们不得被 API、Worker
  或业务服务导入，也不得承担来源读取。
- `boto3` 同时出现在两个工程时，按调用 adapter 区分归属；不得把 WealthOS credential、bucket 或
  migration inventory 传入 WealthQuant。

## 禁止回退门禁

`scripts/verify_wealth_os_m6_24_dependency_ownership.py` 持续验证：

1. WealthOS 基础依赖和 lock direct edge 不含量化第三方 distribution；
2. 三个 `quant-*` extra 精确指向固定 `wealth-quant==0.1.0a6` 对应 extra；
3. API 与测试不得直接 import 量化第三方模块；
4. vendored wheel 必须发布 `sources-cn` 及 AKShare/Tushare 元数据；
5. CI、development 和 production 安装面不能漏装来源 extra；
6. `boto3`、`pypdf` 继续由存在真实平台消费者的 WealthOS 直接声明。

本批次不修改 WealthQuant 公共 API、业务数据、数据库、运行容器或外部环境。
