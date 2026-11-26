# WealthQuant 候选执行环境

> S10 源码迁移已完成开发范围验收。本页保留原轮次/旧装配说明，当前调用、读取和启用方式见[源码运行时验收](wealth-os-source-runtime.md)；不沿用本页旧 wheel 身份证明源码兼容。


类型：宿主环境装配与消费契约
核验日期：2026-09-21
范围：OS-P01-S02；隔离环境已验收，正式发布准入关闭

本文件衔接 [S01 消费盘点](wealth-quant-consumption-inventory.md)，轮次顺序仍以[唯一开发计划](wealth-os-development-plan.md)为准。[机器证据](wealth-quant-environment-evidence.json)冻结实际输入摘要、两个平台的环境身份、样本输出和负例结果。它不是发布授权，也不是第二份路线图。

## 固定输入与边界

| 输入 | 固定值或处理 |
| --- | --- |
| 前置证据 | S01 清单重新校验通过；分支 `feat/wealth-quant-integration`，HEAD `f723bade2607c464e4944a7b5c11e0b829c1db8c`；继承的未提交变更保留 |
| 候选 wheel | `wealth_quant-0.2.0-py3-none-any.whl`；SHA-256 `b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1` |
| Python | CPython 3.12.11；记录实际解释器二进制摘要和 SOABI |
| 核心依赖闭包 | `wealth-quant==0.2.0`、`filelock==3.32.3`、`pyarrow==25.0.1`；无 extras，无额外传递依赖 |
| 锁文件 | [requirements.lock](../../infra/quant-candidate/requirements.lock)；每项精确版本及 wheel hash，安装只读本地 wheelhouse，拒绝源码构建 |
| 环境规格 | [environment.json](../../infra/quant-candidate/environment.json)；固定下载 URL、各平台 wheel、操作及目录策略 |
| Linux 镜像 | [Dockerfile](../../infra/quant-candidate/Dockerfile) 固定官方 Python 索引 `sha256:519591d6871b7bc437060736b9f7456b8731f1499a57e22e6c285135ae657bf7`；amd64/arm64 子摘要另在规格内记录 |
| 已验收平台 | macOS arm64 独立 venv；Linux arm64 非 root、无网络、只读镜像与临时存储容器 |
| Linux amd64 | wheel/base manifest 输入已锁定，未实际安装或运行；仅阻断对应 amd64 发布画像，不冒充跨架构验收 |
| 当前应用 | API/Worker 的 `pyproject.toml`、`uv.lock`、vendor、唯一 Gateway 和 Celery 派发均未切换 |

没有安装 Qlib、vectorbt、来源或优化 extras；没有创建 Workspace、技术 Run、数据库、HTTP 服务或新的 Worker。候选 profile 是实验环境，不是可选生产后端。

## 宿主装配与受控入口

[装配命令](../../scripts/prepare_quant_candidate_environment.py)要求显式提供实际 wheel 和仓库之外的全新目标目录。已存在目录拒绝覆盖。先校验候选 hash，再下载或复制锁定的依赖 wheel；逐个验证摘要后通过 `uv pip sync --no-index --no-build --require-hashes` 安装到新 `.venv`。失败目录保留供定位，重试使用新目录，不能把半成品声明为 ready。

环境布局：

```text
候选根目录/
  environment.json / requirements.lock / identity.json
  check.py / sample.py / risk.json / Dockerfile
  wheels/                  # 固定制品，离线重建输入
  .venv/                   # 只安装三个核心包
  storage/artifacts/       # OS 提供目录，库公共 writer 使用
  storage/work/            # 宿主临时工作目录
  storage/logs/            # 宿主日志预留目录
  readiness.json           # 本机装配检查结果
```

`storage` 的三个子目录必须存在、可写、在候选根目录内且互不包含；解析后的符号链接不能越界。当前只支持本地存储，不配置生产挂载或对象存储。目录校验是装配约束，不能代替 S06 的进程、磁盘和租户隔离。

[就绪检查](../../apps/api/app/infrastructure/wealth_quant/environment.py)属于唯一 WealthQuant adapter 区域，但尚未接入生产 Gateway。它不装配 FastAPI/Celery，也不实现任何量化算法。

- 唯一受控操作键为 `risk.calculate`；不接受任意模块、函数或用户源码入口。
- 导入前检查规格/身份、精确 Python/平台、隔离解释器位置、完整包集合、版本、安装 RECORD 文件 hash 和目录可写性；有错误就不运行公共 API。
- 导入后仅核对该操作的公共符号；`--sample` 复用 S01 直接调用与公共 writer 黄金样本。
- `environment_id` 是规格、锁、校验器、样本、Dockerfile 与目标平台的摘要；`execution_environment_id` 再绑定实际 Python 二进制和 SOABI。安装路径不参与身份，迁移路径不能伪装成环境内容变化。
- 身份用于追踪已固定输入；它不是签名或远程证明。S04/S05 仍需把预期环境身份固定到请求并与 Worker 实际环境比对。
- 风险样本无需凭证。装配后的子进程仅注入候选 HOME/TMPDIR、最小 PATH/LANG，以 `-I -B` 执行；不继承应用配置、PYTHONPATH、TuShare token 或云凭证。未来来源操作须另设凭证引用白名单，不接受请求正文中的 secret。
- 样本持久化使用库的 `LocalArtifactStore`；本轮临时保存和回读后清理，不产生长期业务结果。S07 才实现长期结果引用、权限、容量与保留政策。

错误码包括 `python_mismatch`、`dependency_missing:*`、`dependency_version_mismatch:*`、`package_integrity_mismatch:*`、`environment_identity_mismatch`、`operation_unsupported`、`storage_unavailable`。失败返回结构化 `blocked` 和非零退出码；成功仅返回 `ready_for_candidate_validation`，`release_admitted` 始终为 false。

## 重建与验收入口

从仓库根目录运行；装配器本身也要求 Python 3.12.11。当前使用 uv 0.9.16 完成安装，uv 是宿主工具，不进入候选包集合。

```bash
apps/api/.venv/bin/python scripts/prepare_quant_candidate_environment.py \
  --destination /tmp/wealth-os-quant-s02-macos \
  --wheel ../wealth-quant/dist/wealth_quant-0.2.0-py3-none-any.whl

# 不访问包索引，使用上次已验证的 wheelhouse 重建到新目录。
apps/api/.venv/bin/python scripts/prepare_quant_candidate_environment.py \
  --destination /tmp/wealth-os-quant-s02-rebuilt \
  --wheel ../wealth-quant/dist/wealth_quant-0.2.0-py3-none-any.whl \
  --offline --wheelhouse /tmp/wealth-os-quant-s02-macos/wheels

/tmp/wealth-os-quant-s02-rebuilt/.venv/bin/python -I -B \
  /tmp/wealth-os-quant-s02-rebuilt/check.py \
  --root /tmp/wealth-os-quant-s02-rebuilt --sample
```

Linux arm64 使用独立构建上下文，不能复制 macOS venv：

```bash
apps/api/.venv/bin/python scripts/prepare_quant_candidate_environment.py \
  --destination /tmp/wealth-os-quant-s02-linux \
  --wheel ../wealth-quant/dist/wealth_quant-0.2.0-py3-none-any.whl \
  --target linux-aarch64 --stage-only

docker build --platform linux/arm64 -t wealth-os-quant-candidate:s02-arm64 \
  /tmp/wealth-os-quant-s02-linux

docker run --rm --network none --read-only \
  --tmpfs /candidate/storage:rw,uid=10001,gid=10001,mode=700 \
  --entrypoint /bin/sh wealth-os-quant-candidate:s02-arm64 \
  -c 'mkdir -p /candidate/storage/artifacts /candidate/storage/work /candidate/storage/logs && exec /candidate/.venv/bin/python -I -B /candidate/check.py --root /candidate --sample'
```

镜像未推送，也未接入现有 Compose。部署时不能以这个临时镜像替代完整 API/Worker 镜像；S10 才原子切换现有服务的依赖和镜像。

定向测试从 `apps/api` 执行：

```bash
.venv/bin/python -m pytest tests/test_quant_candidate_environment.py \
  tests/test_quant_candidate_probe.py tests/test_quant_consumption_inventory.py \
  tests/test_python_package_architecture.py -o addopts='' -q
.venv/bin/mypy app/infrastructure/wealth_quant/environment.py
.venv/bin/ruff check .
```

测试覆盖版本/平台不符、缺依赖、安装文件损坏、错误 wheel、目录越界/符号链接、凭证不继承、输入和锁漂移。真实临时环境另外完成未知操作、错误 Python/包版本、缺包元数据、文件损坏和缺失目录注入，均被阻断并在恢复后重新通过样本；实际结果见机器证据。不要对正在使用的环境执行故障注入。

## 验收结论与 S03 输入

macOS 与 Linux arm64 的风险结果及公共制品 hash 完全一致，补齐 S01 的 G11 核心依赖缺口。同一冻结输入在全新 macOS 目录离线重建后，两级环境身份和完整样本输出完全一致。39 项定向测试、类型和静态检查通过；S01 清单及旧版独立发布门禁仍通过，旧候选导入预检仍按预期阻断。统一 policy 在既有 M6.15 相邻证据漂移处失败，历史证据未更改。未做完整 API/Web 回归或浏览器验收，本轮没有 UI 变更。

S03 可以开始，输入精确限定为：

1. 本环境规格、完整 lock、两个平台的 `execution_environment_id` 与固定候选 hash；重建后先重跑检查，不能只相信旧 `readiness.json`。
2. `risk.calculate` 对应公共 `calculate_portfolio_risk`，S01 风险 fixture 及完整输出；显式日协方差、年化 252、权重与错误映射。
3. 在唯一 Gateway 内完成类型/错误映射与无副作用导入；纯计算不创建 Workspace。需要 I/O 时另按公开资源契约管理生命周期。
4. 增加真实 wheel 的直接调用/Gateway 等价测试；现有量化路由、Worker 与 API 的 a6 运行依赖在 S10 前保持未发布切换状态。
5. S04 再增加作业规格和环境身份快照，S05 再派发，S06 再实现运行资源限制；本轮的就绪检查不代表这些已经完成。

外部 G01 独立发布证明仍阻断 S10；G02 历史制品和各领域兼容缺口按 S01 原轮次验收。已固定的 Linux amd64 输入仍需在相应发布画像实际运行，不能借用 arm64 证据。不存在需要 WealthQuant 提供服务端运行时或平台调度器的新增要求。
