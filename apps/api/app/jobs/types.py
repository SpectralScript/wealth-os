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
    PYTHON_BACKTEST = "python_backtest"
    PYTHON_PARAMETER_SCAN = "python_parameter_scan"
    PYTHON_VECTORIZED_SCAN = "python_vectorized_scan"
    PYTHON_STRATEGY_VALIDATION = "python_strategy_validation"
    QLIB_WORKFLOW = "qlib_workflow"


TERMINAL_JOB_STATUSES = frozenset(
    {
        JobStatus.SUCCEEDED,
        JobStatus.FAILED,
        JobStatus.CANCELLED,
        JobStatus.TIMED_OUT,
    }
)
