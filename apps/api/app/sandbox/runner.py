from __future__ import annotations

import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from app.backtesting.python_runner import (
    run_python_backtest_from_snapshot,
    run_python_parameter_scan_from_snapshot,
)
from app.jobs.types import JobType
from app.sandbox.protocol import SandboxResearchInput, SandboxResearchOutput
from app.schemas.backtest import (
    PythonBacktestCreateRequest,
    PythonBacktestParameterScanRead,
    PythonBacktestParameterScanRequest,
    PythonBacktestRunRead,
    PythonStrategyValidationRead,
    PythonStrategyValidationRequest,
    PythonVectorizedParameterScanRead,
    PythonVectorizedParameterScanRequest,
    QlibWorkflowCreateRequest,
    QlibWorkflowRead,
)

MAX_CAPTURED_LOG_CHARACTERS = 256 * 1024


class BoundedTextBuffer:
    """仅保留有限策略输出，避免 print 循环耗尽沙箱内存。"""

    def __init__(self, limit: int = MAX_CAPTURED_LOG_CHARACTERS) -> None:
        self.limit = limit
        self.parts: list[str] = []
        self.character_count = 0
        self.truncated = False

    def write(self, value: str) -> int:
        available = self.limit - self.character_count
        if available > 0:
            captured = value[:available]
            self.parts.append(captured)
            self.character_count += len(captured)
        if len(value) > max(available, 0):
            self.truncated = True
        return len(value)

    def flush(self) -> None:
        return None

    def getvalue(self) -> str:
        value = "".join(self.parts)
        if self.truncated:
            return f"{value}\n[日志已截断，最多保留 {self.limit} 个字符]\n"
        return value


def run_sandbox_request(request: SandboxResearchInput) -> SandboxResearchOutput:
    stdout_buffer = BoundedTextBuffer()
    stderr_buffer = BoundedTextBuffer()
    with (
        redirect_stdout(stdout_buffer),
        redirect_stderr(stderr_buffer),
    ):
        output = _execute_sandbox_request(request)
    return output.model_copy(
        update={
            "stdout_log": stdout_buffer.getvalue(),
            "stderr_log": stderr_buffer.getvalue(),
        }
    )


def _execute_sandbox_request(
    request: SandboxResearchInput,
) -> SandboxResearchOutput:
    snapshot = request.to_snapshot()
    try:
        if request.job_type == JobType.PYTHON_BACKTEST:
            payload = PythonBacktestCreateRequest.model_validate(request.payload)
            backtest_result = run_python_backtest_from_snapshot(
                name=payload.name,
                code=payload.code,
                market=payload.market,
                symbols=payload.symbols,
                start_date=payload.start_date,
                end_date=payload.end_date,
                initial_cash=payload.initial_cash,
                data_items=payload.data_items,
                parameters=payload.parameters,
                snapshot=snapshot,
            )
            serialized = PythonBacktestRunRead.model_validate(backtest_result).model_dump(
                mode="json"
            )
        elif request.job_type == JobType.PYTHON_PARAMETER_SCAN:
            payload = PythonBacktestParameterScanRequest.model_validate(request.payload)
            scan_result = run_python_parameter_scan_from_snapshot(
                name=payload.name,
                code=payload.code,
                market=payload.market,
                symbols=payload.symbols,
                start_date=payload.start_date,
                end_date=payload.end_date,
                initial_cash=payload.initial_cash,
                data_items=payload.data_items,
                parameters=payload.parameters,
                parameter_grid=payload.parameter_grid,
                sort_metric=payload.sort_metric,
                snapshot=snapshot,
            )
            serialized = PythonBacktestParameterScanRead.model_validate(scan_result).model_dump(
                mode="json"
            )
        elif request.job_type == JobType.PYTHON_VECTORIZED_SCAN:
            from app.backtesting.vectorized_scan import (
                run_python_vectorized_parameter_scan_from_snapshot,
            )

            payload = PythonVectorizedParameterScanRequest.model_validate(request.payload)
            vectorized_scan_result = run_python_vectorized_parameter_scan_from_snapshot(
                name=payload.name,
                code=payload.code,
                market=payload.market,
                symbols=payload.symbols,
                start_date=payload.start_date,
                end_date=payload.end_date,
                initial_cash=payload.initial_cash,
                data_items=payload.data_items,
                parameters=payload.parameters,
                parameter_grid=payload.parameter_grid,
                sort_metric=payload.sort_metric,
                shortlist_size=payload.shortlist_size,
                snapshot=snapshot,
            )
            serialized = PythonVectorizedParameterScanRead.model_validate(
                vectorized_scan_result
            ).model_dump(mode="json")
        elif request.job_type == JobType.PYTHON_STRATEGY_VALIDATION:
            from app.backtesting.strategy_validation import (
                run_python_strategy_validation_from_snapshot,
            )

            payload = PythonStrategyValidationRequest.model_validate(request.payload)
            validation_result = run_python_strategy_validation_from_snapshot(
                name=payload.name,
                code=payload.code,
                market=payload.market,
                symbols=payload.symbols,
                start_date=payload.start_date,
                end_date=payload.end_date,
                initial_cash=payload.initial_cash,
                data_items=payload.data_items,
                parameters=payload.parameters,
                parameter_grid=payload.parameter_grid,
                sort_metric=payload.sort_metric,
                training_days=payload.training_days,
                test_days=payload.test_days,
                step_days=payload.step_days,
                minimum_folds=payload.minimum_folds,
                anchored_training=payload.anchored_training,
                cost_multipliers=payload.cost_multipliers,
                snapshot=snapshot,
            )
            serialized = PythonStrategyValidationRead.model_validate(validation_result).model_dump(
                mode="json"
            )
        elif request.job_type == JobType.QLIB_WORKFLOW:
            from app.research.qlib_workflow import (
                run_qlib_workflow_from_snapshot,
            )

            qlib_payload = QlibWorkflowCreateRequest.model_validate(request.payload)
            workflow_result = run_qlib_workflow_from_snapshot(
                request=qlib_payload,
                snapshot=snapshot,
            )
            serialized = QlibWorkflowRead.model_validate(workflow_result).model_dump(mode="json")
        else:
            raise ValueError(f"不支持的研究任务类型：{request.job_type}")
        return SandboxResearchOutput(status="succeeded", result=serialized)
    except (SyntaxError, ValueError) as exc:
        return SandboxResearchOutput(
            status="failed",
            error_code="invalid_research_input",
            error_message=str(exc) or "研究任务输入无效。",
        )
    except Exception as exc:
        return SandboxResearchOutput(
            status="failed",
            error_code="research_execution_failed",
            error_message=str(exc) or "研究任务执行失败。",
        )


def main() -> int:
    if len(sys.argv) != 3:
        return 2
    input_bytes = sys.stdin.buffer.read() if sys.argv[1] == "-" else Path(sys.argv[1]).read_bytes()
    request = SandboxResearchInput.model_validate_json(input_bytes)
    output = run_sandbox_request(request)
    encoded_output = output.model_dump_json()
    if sys.argv[2] == "-":
        sys.stdout.write(encoded_output)
        sys.stdout.flush()
    else:
        Path(sys.argv[2]).write_text(encoded_output, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
