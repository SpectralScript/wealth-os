"""宿主只管理容量、权限和公共引用；技术文件由候选库 writer/reader 维护。"""

from __future__ import annotations

import fcntl
import json
import os
import stat
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID

from app.application.program_runs import ExecutionRecord
from app.domain.execution_identity import canonical
from app.domain.factor_execution import RESULT_CONTRACT
from app.domain.fixed_backtest import OPERATION as BACKTEST_OPERATION
from app.domain.fixed_backtest import RESULT_CONTRACT as BACKTEST_CONTRACT
from app.domain.fixed_backtest import backtest_result_view
from app.domain.model_baseline import OPERATION as BASELINE_OPERATION
from app.domain.model_baseline import RESULT_CONTRACT as BASELINE_CONTRACT
from app.domain.model_baseline import baseline_result_view
from app.domain.model_validation import OPERATION as VALIDATION_OPERATION
from app.domain.model_validation import RESULT_CONTRACT as VALIDATION_CONTRACT
from app.domain.strategy_runs import OPERATION as STRATEGY_OPERATION
from app.domain.strategy_runs import RESULT_CONTRACT as STRATEGY_CONTRACT
from app.domain.strategy_runs import strategy_result_view
from app.infrastructure.program_runs.isolation import DockerSandbox, IsolationUnavailable

MAX_BYTES = 32768


class ResultUnavailable(ValueError):
    """结果缺失、损坏或存储不可用。"""

    def __init__(self, message: str, *, isolation: dict[str, Any] | None = None):
        super().__init__(message)
        self.isolation = isolation


class ResultTooLarge(ValueError):
    """结果超过本次有界读取预算。"""


class ResultPort(Protocol):
    def save(
        self, record: ExecutionRecord, result: dict[str, Any], pulse: Callable[[], None]
    ) -> dict[str, Any]: ...
    def read(self, record: ExecutionRecord, *, max_bytes: int) -> dict[str, Any]: ...
    def recover(
        self, record: ExecutionRecord, pulse: Callable[[], None]
    ) -> tuple[dict[str, Any], dict[str, Any]] | None: ...


def result_contract(record: ExecutionRecord) -> str:
    if record.run.runner.name == VALIDATION_OPERATION:
        return VALIDATION_CONTRACT
    if record.run.runner.name == BASELINE_OPERATION:
        return BASELINE_CONTRACT
    if record.run.runner.name == BACKTEST_OPERATION:
        return BACKTEST_CONTRACT
    if record.run.runner.name == STRATEGY_OPERATION:
        return STRATEGY_CONTRACT
    return (
        RESULT_CONTRACT if record.run.runner.name == "factor.evaluate" else "wealth-os.risk-dto/v1"
    )


def result_projection(record: ExecutionRecord, value: dict[str, Any]) -> dict[str, Any]:
    if record.run.runner.name == BASELINE_OPERATION:
        return baseline_result_view(value)
    if record.run.runner.name == BACKTEST_OPERATION:
        return backtest_result_view(value)
    return strategy_result_view(value) if record.run.runner.name == STRATEGY_OPERATION else value


def summary(reference: dict[str, Any] | None) -> dict[str, Any] | None:
    if reference is None:
        return None
    return {
        key: reference[key]
        for key in ("artifact_hash", "manifest_hash", "kind", "media_type", "byte_count")
    }


class ManagedResults:
    def __init__(self, root: Path | None):
        self.root = root

    def directory(self, record: ExecutionRecord, *, create: bool) -> Path:
        return self.run_directory(record.run.run_id, create=create)

    def run_directory(self, run_id: str, *, create: bool) -> Path:
        if self.root is None or str(UUID(run_id)) != run_id:
            raise ResultUnavailable("结果存储未配置或运行身份无效。")
        if not self.root.is_absolute():
            raise ResultUnavailable("结果存储必须使用受管绝对目录。")
        root = self.root.absolute()
        if any(path.is_symlink() for path in (root, *root.parents)):
            raise ResultUnavailable("结果目录不能包含符号链接。")
        if create:
            root.mkdir(parents=True, exist_ok=True, mode=0o700)

        if root.stat().st_mode & 0o077:
            raise ResultUnavailable("结果根目录须仅允许宿主用户访问。")
        directory = root / run_id
        store = directory / "store"
        if directory.is_symlink() or store.is_symlink():
            raise ResultUnavailable("结果目录不能包含符号链接。")
        if create:
            descriptor = os.open(
                root / ".admission.lock",
                os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK,
                0o600,
            )
            try:
                if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                    raise ResultUnavailable("存储容量锁不是普通文件。")
                deadline = time.monotonic() + 2
                while True:
                    try:
                        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        if time.monotonic() >= deadline:
                            raise ResultUnavailable("存储容量检查繁忙，请稍后重试。") from None
                        time.sleep(0.01)
                count = 0
                for entry in root.iterdir():
                    if entry.name == ".admission.lock":
                        continue
                    count += 1
                    if count >= 256 and not directory.exists():
                        raise ResultUnavailable("结果存储已达到保留容量，请由管理员归档。")
                    if count > 256:
                        raise ResultUnavailable("结果存储容量异常。")
                directory.mkdir(exist_ok=True, mode=0o700)
            finally:
                os.close(descriptor)
            store.mkdir(exist_ok=True, mode=0o777)
            # 上级仅宿主用户可遍历，叶目录借给容器 UID；其它运行从未挂载此叶目录。
            os.chmod(store, 0o777)
        if directory.stat().st_mode & 0o077:
            raise ResultUnavailable("运行结果上级目录权限过宽。")
        if not store.is_dir():
            raise ResultUnavailable("结果存储已失效。")
        self.preflight(store)
        return directory

    @staticmethod
    def preflight(store: Path) -> None:
        pending = [store]
        count = total = 0
        while pending:
            path = pending.pop()
            mode = path.lstat().st_mode
            count += 1
            if count > 32 or stat.S_ISLNK(mode):
                raise ResultUnavailable("结果目录类型或条目数不符合受管边界。")
            if stat.S_ISDIR(mode):
                for child in path.iterdir():
                    if count + len(pending) >= 32:
                        raise ResultUnavailable("结果目录条目数超限。")
                    pending.append(child)
            elif stat.S_ISREG(mode):
                size = path.stat().st_size
                total += size
                if size > MAX_BYTES or total > 4 * MAX_BYTES:
                    raise ResultTooLarge("结果文件超出受管读取预算。")
            else:
                raise ResultUnavailable("结果目录含非普通文件。")

    def save(
        self, record: ExecutionRecord, result: dict[str, Any], pulse: Callable[[], None]
    ) -> dict[str, Any]:
        try:
            directory = self.directory(record, create=True)
            response = DockerSandbox(
                storage=directory / "store",
                artifact_request={
                    "action": "save",
                    "value": result,
                    "created_at": record.run.created_at.isoformat(),
                    "metadata": {
                        "contract": result_contract(record),
                        "run_id": record.run.run_id,
                        "input_hash": record.run.input_snapshots[0].content_hash,
                        "environment_hash": record.run.environment_hash,
                    },
                },
            ).execute(record, pulse)
            reference = response.get("artifact_reference")
            if not isinstance(reference, dict):
                raise ResultUnavailable(
                    "公共结果 writer 未完成保存。", isolation=response.get("isolation")
                )
            self.preflight(directory / "store")
            receipt = canonical(
                {
                    "run_id": record.run.run_id,
                    "request_hash": record.request_hash,
                    "reference": reference,
                }
            )
            receipt_path = directory / "receipt.json"
            if receipt_path.exists() or receipt_path.is_symlink():
                self.receipt_check(receipt_path)
            if receipt_path.exists():
                if receipt_path.stat().st_size > 8192 or receipt_path.read_text() != receipt:
                    raise ResultUnavailable("结果接收凭据与已有运行不一致。")
            else:
                with receipt_path.open("x") as stream:
                    stream.write(receipt)
                    stream.flush()
                    os.fsync(stream.fileno())
            return reference
        except (OSError, ValueError) as error:
            if isinstance(error, ResultUnavailable):
                raise
            raise ResultUnavailable("结果保存未完成，请核对宿主存储。") from error

    @staticmethod
    def receipt_check(path: Path) -> None:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > 8192:
            raise ResultUnavailable("结果接收凭据不是有界普通文件。")

    def read(self, record: ExecutionRecord, *, max_bytes: int) -> dict[str, Any]:
        return self._read(record, max_bytes=max_bytes, pulse=lambda: None)

    def _read(
        self, record: ExecutionRecord, *, max_bytes: int, pulse: Callable[[], None]
    ) -> dict[str, Any]:
        reference = record.result_reference
        if reference is None:
            raise ResultUnavailable("该运行没有已登记的长期结果。")
        size = reference.get("byte_count")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise ResultUnavailable("结果引用的容量字段无效。")
        if size > min(max_bytes, MAX_BYTES):
            raise ResultTooLarge("结果超过本次读取预算。")
        try:
            directory = self.directory(record, create=False)
            receipt = directory / "receipt.json"
            self.receipt_check(receipt)
            expected = {
                "run_id": record.run.run_id,
                "request_hash": record.request_hash,
                "reference": reference,
            }
            if json.loads(receipt.read_text()) != expected:
                raise ResultUnavailable("结果接收凭据与运行不一致。")
            from app.application.quant_gateway import (
                QuantGatewayDependencyError,
                QuantGatewayError,
                QuantGatewayIncompatibleError,
            )
            from app.infrastructure.program_runs.process import validate_record_response
            from app.infrastructure.wealth_quant.dependencies import get_quant_gateway

            # 已授权的结果 DTO 只借当前公共 reader 验真；不重跑计算、不改历史环境或技术字节。
            try:
                gateway = get_quant_gateway()
                if record.run.runner.name == VALIDATION_OPERATION:
                    read = gateway.read_model_validation
                elif record.run.runner.name == BASELINE_OPERATION:
                    read = gateway.read_model_baseline
                elif record.run.runner.name == BACKTEST_OPERATION:
                    read = gateway.read_fixed_backtest
                elif record.run.runner.name == STRATEGY_OPERATION:
                    read = gateway.read_strategy_result
                elif record.run.runner.name == "factor.evaluate":
                    read = gateway.read_factor_result
                else:
                    read = gateway.read_risk_result
                result = dict(read(reference, store_root=directory / "store"))
                validate_record_response({"result": result}, record)
            except (QuantGatewayDependencyError, QuantGatewayIncompatibleError) as error:
                raise IsolationUnavailable(
                    "公共结果读取环境未就绪，请核对源码身份与依赖。"
                ) from error
            except QuantGatewayError as error:
                raise ResultUnavailable("公共结果读取未通过完整性校验。") from error
            return result
        except (OSError, ValueError) as error:
            if isinstance(error, (ResultUnavailable, ResultTooLarge)):
                raise
            raise ResultUnavailable("结果已失效或未通过完整性校验。") from error

    def recover(
        self, record: ExecutionRecord, pulse: Callable[[], None]
    ) -> tuple[dict[str, Any], dict[str, Any]] | None:
        """只恢复匹配的宿主凭据；公共 reader 校验字节，不扫描或重建技术 manifest。"""
        if self.root is None:
            raise IsolationUnavailable("长期结果存储未配置，不能判断结果是否存在。")
        try:
            if not self.root.is_absolute() or any(
                path.is_symlink() for path in (self.root, *self.root.parents)
            ):
                raise ResultUnavailable("恢复存储路径不符合受管边界。")
            if not self.root.exists() or not (self.root / record.run.run_id).exists():
                if record.result_reference is not None:
                    raise ResultUnavailable("已登记结果的存储缺失。")
                return None
            candidate_path = self.root / record.run.run_id
            if (
                not (candidate_path / "store").exists()
                and not candidate_path.is_symlink()
                and candidate_path.is_dir()
                and not any(candidate_path.iterdir())
                and not self.root.stat().st_mode & 0o077
                and not candidate_path.stat().st_mode & 0o077
                and record.result_reference is None
            ):
                return None
            directory = self.directory(record, create=False)
            receipt = directory / "receipt.json"
            if not receipt.exists() and not receipt.is_symlink():
                if record.result_reference is not None or any((directory / "store").iterdir()):
                    raise ResultUnavailable("发现没有接收凭据的孤儿对象，拒绝自动归属。")
                return None
            self.receipt_check(receipt)
            value = json.loads(receipt.read_text())
            if (
                not isinstance(value, dict)
                or set(value) != {"run_id", "request_hash", "reference"}
                or value["run_id"] != record.run.run_id
                or value["request_hash"] != record.request_hash
                or not isinstance(value["reference"], dict)
                or record.result_reference is not None
                and value["reference"] != record.result_reference
            ):
                raise ResultUnavailable("孤儿接收凭据不属于当前冻结请求。")
            from dataclasses import replace

            candidate = replace(record, result_reference=value["reference"])
            return value["reference"], self._read(candidate, max_bytes=MAX_BYTES, pulse=pulse)
        except (OSError, ValueError) as error:
            if isinstance(error, (ResultUnavailable, ResultTooLarge)):
                raise
            raise ResultUnavailable("孤儿接收凭据或结果不可用。") from error
