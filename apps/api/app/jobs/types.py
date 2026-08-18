from enum import StrEnum


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"


class JobType(StrEnum):
    DATA_SYNC = "data_sync"
    # 仅用于历史 JobRun 查询/反序列化；Dispatcher 和 API 均禁止新建这些任务。
    PYTHON_BACKTEST = "python_backtest"
    PYTHON_PARAMETER_SCAN = "python_parameter_scan"
    PYTHON_VECTORIZED_SCAN = "python_vectorized_scan"
    PYTHON_STRATEGY_VALIDATION = "python_strategy_validation"
    QUANT_DATA_BUILD = "quant_data_build"
    QUANT_MODEL_TRAIN = "quant_model_train"
    QUANT_QLIB_WORKFLOW = "quant_qlib_workflow"
    QUANT_BACKTEST = "quant_backtest"


NATIVE_QUANT_JOB_TYPES = frozenset(
    {
        JobType.QUANT_DATA_BUILD,
        JobType.QUANT_MODEL_TRAIN,
        JobType.QUANT_QLIB_WORKFLOW,
        JobType.QUANT_BACKTEST,
    }
)


TERMINAL_JOB_STATUSES = frozenset(
    {
        JobStatus.SUCCEEDED,
        JobStatus.FAILED,
        JobStatus.CANCELLED,
        JobStatus.TIMED_OUT,
    }
)
