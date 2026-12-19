"""读取管理员安装的单模块策略制品。HTTP 只消费验真的安装回执。"""

from __future__ import annotations

import errno
import hashlib
import importlib.util
import inspect
import os
import re
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import FunctionType

from pydantic import ValidationError

from app.application.quant_gateway import QuantGateway, QuantGatewayError
from app.domain.execution_identity import content_hash
from app.domain.strategy_versions import (
    StrategyPackage,
    StrategyPackageError,
    StrategyPackageMissing,
    StrategyReceipt,
)
from app.infrastructure.wealth_quant.source import verify_source_runtime

SOURCE_LIMIT = 256 * 1024
RECEIPT_LIMIT = 16 * 1024
CATALOG_LIMIT = 64
RELEASE_NAME = re.compile(r"[0-9a-f]{64}")
SOURCE = "strategy.py"
RECEIPT = "installed.json"


@contextmanager
def _directory(path: Path | str, *, parent: int | None = None) -> Iterator[int]:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        if os.fstat(descriptor).st_mode & 0o022:
            raise StrategyPackageError("策略目录须仅向受信任的装配用户开放写入。")
        yield descriptor
    finally:
        os.close(descriptor)


def _read(path: Path | str, limit: int, *, parent: int | None = None) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(descriptor, "rb") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise StrategyPackageError("策略文件类型或大小超出受管限制。")
        result = file.read(limit + 1)
    if len(result) > limit:
        raise StrategyPackageError("策略文件大小超出受管限制。")
    return result


def _verify_source(package: StrategyPackage, source: bytes) -> None:
    if package.source_hash != "sha256:" + hashlib.sha256(source).hexdigest():
        raise StrategyPackageError("策略源码摘要与安装清单不同。")


@contextmanager
def _checked_entry(
    package: StrategyPackage, source: bytes, *, scratch: Path | None = None
) -> Iterator[FunctionType]:
    _verify_source(package, source)
    # 私有副本避免哈希验证与 Python 导入之间重新打开可替换的原文件。
    with TemporaryDirectory(prefix="wealth-os-strategy-entry-", dir=scratch) as workspace:
        fixed_file = Path(workspace) / SOURCE
        fixed_file.write_bytes(source)
        module_name = "_wealth_os_strategy_" + package.source_hash.removeprefix("sha256:")
        try:
            spec = importlib.util.spec_from_file_location(module_name, fixed_file)
            if spec is None or spec.loader is None:
                raise ValueError("缺少 Python 源码加载器。")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            entry = vars(module).get(package.entry)
            if (
                not isinstance(entry, FunctionType)
                or entry.__module__ != module_name
                or Path(entry.__code__.co_filename) != fixed_file
                or inspect.iscoroutinefunction(entry)
                or inspect.isgeneratorfunction(entry)
                or inspect.isasyncgenfunction(entry)
            ):
                raise ValueError("入口须为该模块的同步函数。")
            arguments = tuple(inspect.signature(entry).parameters.values())
            if len(arguments) != 1 or arguments[0].kind not in {
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
            }:
                raise ValueError("入口须接受一个位置参数 context。")
        except (Exception, SystemExit) as error:
            raise StrategyPackageError("策略模块或同步入口无法加载。") from error
        yield entry


def _bind(gateway: QuantGateway, package: StrategyPackage, entry: FunctionType) -> StrategyReceipt:
    try:
        source_identity, reference = gateway.bind_strategy_entry(
            entry,
            name=package.name,
            version=package.version,
            parameters=package.parameter_defaults,
            package_hash="sha256:" + content_hash(package.model_dump(mode="json")),
        )
        return StrategyReceipt.model_validate(
            {
                "package": package,
                "reference": dict(reference),
                "source_identity": source_identity,
            }
        )
    except (QuantGatewayError, ValueError) as error:
        raise StrategyPackageError("策略入口无法绑定到当前 WealthQuant 源码环境。") from error


def current_source_identity() -> str:
    try:
        return str(verify_source_runtime()["execution_environment_id"])
    except (OSError, ImportError, ValueError, KeyError) as error:
        raise StrategyPackageError("当前 WealthQuant 源码环境不可用，请核对开发装配。") from error


class StrategyPackages:
    def __init__(self, root: Path | None):
        self.root = root

    def _root(self) -> Path:
        root = self.root
        if root is None or not root.is_absolute() or root == Path(root.anchor):
            raise StrategyPackageError("请配置受管策略制品的绝对目录。")
        if root.resolve() != root or any(path.is_symlink() for path in (root, *root.parents)):
            raise StrategyPackageError("受管策略目录不得经过符号链接。")
        return root

    def _release(self, artifact_id: str) -> tuple[StrategyReceipt, bytes]:
        name = artifact_id.removeprefix("sha256:")
        if not artifact_id.startswith("sha256:") or not RELEASE_NAME.fullmatch(name):
            raise StrategyPackageMissing("未找到该受管策略制品。")
        try:
            with _directory(self._root()) as root, _directory(name, parent=root) as package:
                receipt = StrategyReceipt.model_validate_json(
                    _read(RECEIPT, RECEIPT_LIMIT, parent=package)
                )
                source = _read(SOURCE, SOURCE_LIMIT, parent=package)
        except FileNotFoundError as error:
            raise StrategyPackageMissing("受管策略制品或安装回执缺失。") from error
        except (OSError, ValidationError) as error:
            raise StrategyPackageError("受管策略制品或安装回执无法验真。") from error
        if (
            receipt.artifact_id != artifact_id
            or receipt.reference.name != receipt.package.name
            or receipt.reference.version != receipt.package.version
        ):
            raise StrategyPackageError("策略制品与安装回执身份不同。")
        _verify_source(receipt.package, source)
        return receipt, source

    def inspect(self, artifact_id: str) -> StrategyReceipt:
        return self._release(artifact_id)[0]

    def discover(self) -> tuple[dict[str, StrategyReceipt], int]:
        if self.root is None:
            return {}, 0
        try:
            with _directory(self._root()) as root, os.scandir(root) as entries:
                names = []
                for item in entries:
                    if RELEASE_NAME.fullmatch(item.name):
                        names.append(item.name)
                    if len(names) > CATALOG_LIMIT:
                        raise StrategyPackageError(
                            "受管策略目录超过 64 个制品，请先归档未使用的版本。"
                        )
        except OSError as error:
            raise StrategyPackageError("受管策略目录暂不可读，请核对挂载及权限。") from error
        installed: dict[str, StrategyReceipt] = {}
        rejected = 0
        for name in sorted(names):
            identifier = "sha256:" + name
            try:
                installed[identifier] = self.inspect(identifier)
            except StrategyPackageError:
                rejected += 1
        return installed, rejected

    def install(self, gateway: QuantGateway, manifest: Path, source_file: Path) -> StrategyReceipt:
        root = self._root()
        try:
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            with _directory(root):
                pass
            package = StrategyPackage.model_validate_json(_read(manifest, RECEIPT_LIMIT))
            source = _read(source_file, SOURCE_LIMIT)
        except (OSError, ValidationError) as error:
            raise StrategyPackageError("策略安装清单或源码不可读取。") from error
        current_source_identity()
        with _checked_entry(package, source) as entry:
            receipt = _bind(gateway, package, entry)
        name = receipt.artifact_id.removeprefix("sha256:")
        with TemporaryDirectory(dir=root, prefix=".install-") as staging:
            fixed = Path(staging) / name
            fixed.mkdir(mode=0o700)
            (fixed / SOURCE).write_bytes(source)
            (fixed / RECEIPT).write_text(receipt.model_dump_json() + "\n", encoding="utf-8")
            try:
                fixed.rename(root / name)
            except OSError as error:
                if error.errno not in {errno.EEXIST, errno.ENOTEMPTY}:
                    raise
                if self.inspect(receipt.artifact_id) != receipt:
                    raise StrategyPackageError("已有同标识的安装回执与本次内容不符。") from error
        return receipt

    @contextmanager
    def load(
        self,
        gateway: QuantGateway,
        receipt: StrategyReceipt,
        *,
        scratch: Path | None = None,
        rebind_runtime: bool = False,
    ) -> Iterator[FunctionType]:
        current, source = self._release(receipt.artifact_id)
        if current != receipt or receipt.source_identity != current_source_identity():
            raise StrategyPackageError("策略制品与登记时的回执不同。")
        with _checked_entry(current.package, source, scratch=scratch) as entry:
            bound = _bind(gateway, current.package, entry)
            registered = receipt.reference
            actual = bound.reference
            # 隔离子进程已核验 P01 环境；库的策略身份另外记录本机解释器和平台。
            if bound != receipt and (
                not rebind_runtime
                or bound.source_identity != receipt.source_identity
                or actual.implementation_hash != registered.implementation_hash
                or actual.configuration_hash != registered.configuration_hash
            ):
                raise StrategyPackageError("策略代码入口或执行环境与登记身份不同。")
            yield entry

    @contextmanager
    def stage(self, receipt: StrategyReceipt) -> Iterator[Path]:
        current, source = self._release(receipt.artifact_id)
        if current != receipt:
            raise StrategyPackageError("待借用策略制品与申请回执不同。")
        with TemporaryDirectory(prefix="wealth-os-strategy-mount-") as directory:
            mount = Path(directory).resolve() / "packages"
            package = mount / receipt.artifact_id.removeprefix("sha256:")
            package.mkdir(mode=0o755, parents=True)
            mount.chmod(0o755)
            package.chmod(0o755)
            for name, body in ((SOURCE, source), (RECEIPT, current.model_dump_json().encode())):
                file = package / name
                file.write_bytes(body)
                file.chmod(0o644)
            yield mount
