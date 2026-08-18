# WealthQuant M6.7 Gateway 与 Worker

状态：已完成
最后核验：2026-08-18
适用边界：WealthOS 对 WealthQuant `public/v1` 的平台适配与异步执行

## 结论

WealthOS 已将唯一 `QuantGateway` 扩展到数据、Experiment/ResearchRun、模型、Artifact、Qlib、回测、
风险和组合能力，并把 Snapshot 构建、模型训练、native Qlib workflow、事件回测四类耗时调用放入
独立 Celery Worker；风险与组合保持短同步计算。FastAPI 只做认证、授权、
参数接收、任务创建和结果投影，不在请求进程内执行长计算。

本阶段不改变旧业务 API 的事实 owner 和能力路由；现有页面/用例何时从 legacy 切到新 Gateway，仍须按
M6.4 的单能力 shadow、证据和显式授权执行。M6.7 只建立可切换的平台基础设施，不借 Worker 接线自动
采用模型，也不开放券商写入。

## 依赖与运行根

- WealthOS 精确锁定 `wealth-quant==0.1.0a3`，制品为
  `apps/api/vendor/wealth_quant-0.1.0a3-py3-none-any.whl`；
- wheel SHA-256 为
  `5591d569bc6a6b8cf649d81a1744559102907899599bb8fd09dcce525c9f0185`；
- API 与 Research Worker 通过 `WEALTH_QUANT_RUNTIME_ROOT` 使用同一持久卷；默认容器路径为
  `/var/lib/wealthquant/runtime`；
- `WEALTH_QUANT_QLIB_PROVIDER_URI` 未配置或 Qlib optional dependency 不可用时，仅 Qlib 原生任务
  失败关闭，其它平台和量化能力不受影响；
- WealthOS 只在 `app/infrastructure/wealth_quant` 导入 `wealth_quant`，application/service/worker
  依赖平台 DTO 与 `QuantGateway` Protocol。

## Gateway 能力面

| 能力组 | 同步 Gateway 操作 | 执行位置 |
| --- | --- | --- |
| 兼容 | package/API/schema/capability/optional dependency 预检 | API/Worker 进程内短调用 |
| 数据 | 有界 catalog、manifest 摘要、有界分区读取 | API/Worker 进程内只读 |
| 数据构建 | canonical `SnapshotWriteRequest` 提交 Parquet + manifest | Worker |
| Experiment/Run | 定义 Experiment，读取、列出、比较不可变 ResearchRun | API/Worker 进程内短调用 |
| Artifact | 检查 manifest、读取安全 JSON Artifact | API/Worker 进程内有界读取 |
| 模型 | 固定 L4 上训练 Ridge、保留全量试验、可选登记 candidate | Worker |
| Qlib | 固定 L4 普通记录调用受控 executor，结果转安全 JSON Artifact | Worker |
| 回测/风险/组合 | event/vectorbt、协方差/因子风险、确定性/CVXPY 优化 | 现有同步 Gateway；业务接线仍按能力门禁 |

Gateway 不返回 WealthQuant、pandas、Qlib 或存储实现对象；平台结果只包含稳定 identity、数值、普通
mapping 和受管 Artifact reference。Artifact 导出路径、任意 callback、pickle/joblib 和自动模型采用均
不进入平台端口。

## Worker 语义

新增任务类型：

- `quant_data_build`；
- `quant_model_train`；
- `quant_qlib_workflow`。
- `quant_backtest`。

四类任务统一派发到 `wealth_os.quant.execute`，与旧源码研究沙箱任务分开命名，但继续复用平台
`JobRun/JobStep` 生命周期：

1. `owner + job_type + Idempotency-Key` 与 canonical payload hash 防止重复提交；
2. claim 时登记 attempt、step、heartbeat；执行前后均检查取消和 attempt ownership；
3. Celery 使用 `acks_late`、soft/hard time limit、单 worker prefetch；stale heartbeat 在剩余尝试内
   requeue，超过 `max_attempts` 后 `timed_out`；
4. 恢复时重新执行同一 canonical 请求，依靠 WQ 的 Snapshot manifest、ResearchRun 和 Artifact
   内容身份实现幂等收敛；成功结果保存对应 `checkpoint.kind/identity/content_hash`；
5. optional dependency、不兼容、输入、领域执行和 Worker 未知失败分别映射为稳定平台 error code；
6. 取消同时写入数据库并 revoke Celery task；WQ 原生任务不会错误调用旧研究 sandbox gateway 的取消
   接口。

当前底层模型训练和 Qlib adapter 是进程内库调用，无法在单个数值算子内部协作式轮询取消；硬取消由
Celery 终止 Worker 子进程，恢复依靠上述内容身份。后续若引入分布式训练，应在 QuantGateway adapter
内部实现远端 execution handle，而不是把第三方任务对象泄漏给 application 层。

## 验证与回滚

已固定的验证包括：

- WQ Snapshot/ModelTrainingRequest 的安全 JSON `from_dict` 契约与独立全量测试；
- Gateway 的 a3 兼容预检、Snapshot 构建/catalog/有界读取、Experiment、Qlib 安全结果和 Artifact
  检查/读取；
- Worker 幂等终态、内容检查点、stale retry、optional dependency 错误映射、事件回测载荷和专用任务路由；
- 架构测试继续禁止非 adapter 目录导入 WealthQuant；
- Compose 配置确保 API/Worker 共享 runtime 持久卷。

回滚时恢复 `0.1.0a1` wheel、对应 lock 和旧镜像，并停止派发四类新任务；不得把 a3 已写入的
manifest/ResearchRun/Artifact 反向覆盖或转换为旧事实。因为当前仅有 development，回滚不包含任何
production/staging 数据操作；首次非开发部署前仍须重做 M6.1 只读盘点。
