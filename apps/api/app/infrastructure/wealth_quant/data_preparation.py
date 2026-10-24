"""调用公共 RawReadPlan 与标准发布；宿主日志只记录冻结计划引用。"""

from __future__ import annotations

import json
import os
import re
import stat
from datetime import date
from pathlib import Path
from typing import Any

from app.application.quant_gateway import QuantGatewayArtifactError, QuantGatewayInputError
from app.domain.risk_execution import canonical


def workspace_root(root: Path, key: str) -> Path:
    if not key:
        return root
    if not re.fullmatch(r"[0-9a-f]{64}", key):
        raise QuantGatewayInputError("受管准备目录身份无效。")
    selected = root / "preparations" / key
    if any(p.is_symlink() for p in (selected, *selected.parents)):
        raise QuantGatewayArtifactError("受管准备目录不能包含符号链接。")
    return selected


def preflight(root: Path) -> None:
    """遍历宿主目录项并 fail closed；不解释库文件名、索引或 manifest。"""
    pending = [root]
    count = total = 0
    while pending:
        path = pending.pop()
        info = path.lstat()
        count += 1
        if count > 256 or stat.S_ISLNK(info.st_mode):
            raise QuantGatewayArtifactError("准备目录条目数或类型超出受管边界。")
        if stat.S_ISDIR(info.st_mode):
            for child in path.iterdir():
                if count + len(pending) >= 256:
                    raise QuantGatewayArtifactError("准备目录条目数超过 256。")
                pending.append(child)
        elif stat.S_ISREG(info.st_mode):
            total += info.st_size
            if info.st_size > 8 * 1024 * 1024 or total > 16 * 1024 * 1024:
                raise QuantGatewayArtifactError("准备目录超过 16 MiB 受管预算。")
        else:
            raise QuantGatewayArtifactError("准备目录包含非普通文件。")


def prepare(root: Path, values: dict[str, Any], identity: str) -> dict[str, object]:
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.artifacts import ArtifactKind, ArtifactRef
    from wealth_quant.data import RawDataRequest, RawReadPlan

    from app.infrastructure.wealth_quant.fixed_data import describe

    if values["execution_environment_id"] != identity:
        raise QuantGatewayInputError("准备输入与量化源码环境不一致。")
    selected = workspace_root(root, values["workspace_key"])
    if not selected.is_dir():
        raise QuantGatewayInputError("未提供该范围的受管原始归档，不能发起在线采集。")
    preflight(selected)
    plan_path = selected / "preparation-plan.json"
    request = RawDataRequest(
        "daily_prices",
        tuple(values["symbols"]),
        date.fromisoformat(values["start"]),
        date.fromisoformat(values["end"]),
    )
    binding = {"workspace_key": values["workspace_key"], "execution_environment_id": identity}
    config = WorkspaceConfig(
        root=selected, raw_maximum_age=None, environment={"execution_environment_id": identity}
    )
    with open_workspace(config) as opened:
        if plan_path.exists():
            if plan_path.stat().st_size > 2048:
                raise QuantGatewayArtifactError("准备计划接收凭据超过预算。")
            saved = json.loads(plan_path.read_text())
            if saved.get("binding") != binding or set(saved) != {
                "binding",
                "plan_id",
                "plan_artifact",
            }:
                raise QuantGatewayArtifactError("准备计划接收凭据不属于当前冻结输入。")
            reference = ArtifactRef.from_dict(saved["plan_artifact"])
            if reference.byte_count > 16384 or reference.kind != ArtifactKind.DIAGNOSTICS:
                raise QuantGatewayArtifactError("冻结计划制品超过恢复预算。")
            frozen = RawReadPlan.from_value(json.loads(opened.artifacts.read_bytes(reference)))
            if str(frozen.plan_id) != saved["plan_id"]:
                raise QuantGatewayArtifactError("冻结计划身份不一致。")
            plan = opened.raw.read_plan(frozen.plan_id)
        else:
            try:
                plan = opened.raw.prepare(request, mode="cache_only")
            except LookupError as error:
                raise QuantGatewayInputError(
                    "原始归档未覆盖该证券或月份；请先提供受管归档后提交新任务。"
                ) from error
            packet = canonical(plan.to_canonical_value()).encode()
            if len(packet) > 16384:
                raise QuantGatewayArtifactError("冻结计划超过 16 KiB 恢复预算。")
            reference = opened.artifacts.put_bytes(
                ArtifactKind.DIAGNOSTICS,
                packet,
                media_type="application/json",
                created_at=min(s.record.observed_at for s in plan.slices),
                metadata={"contract": "wealth-os.preparation-plan/v1", **binding},
            )
            # 受管日志只保存公共制品引用；计划正文由公共 writer/reader 编解码和验真。
            saved = canonical(
                {
                    "binding": binding,
                    "plan_id": str(plan.plan_id),
                    "plan_artifact": {
                        "artifact_hash": str(reference.artifact_hash),
                        "manifest_hash": str(reference.manifest_hash),
                        "kind": reference.kind.value,
                        "media_type": reference.media_type,
                        "byte_count": reference.byte_count,
                        "locator": reference.locator,
                    },
                }
            )
            temporary = plan_path.with_suffix(".pending")
            with temporary.open("w") as stream:
                stream.write(saved)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(plan_path)
            descriptor = os.open(selected, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        plan = opened.raw.read_plan(plan.plan_id)
        if plan.request != request or len(plan.slices) > 2:
            raise QuantGatewayArtifactError("固定原始计划与准备请求范围不一致或超出预算。")
        publication = opened.raw.publish(plan)
        version_id = str(publication.version.version_id)
        detail = describe(opened.data, version_id, identity)
        if (
            detail.data_name != "daily_prices"
            or detail.kind != "standard"
            or detail.history_mode != "current_restated"
            or detail.physical_rows > 62
            or detail.encoded_bytes > 8 * 1024 * 1024
            or detail.partition_count > 2
            or set(detail.source_names) != {"tushare"}
        ):
            raise QuantGatewayArtifactError("公共准备结果未满足本轮数据与资源契约。")
    preflight(selected)
    return {
        "contract": "wealth-os.data-preparation/v1",
        "workspace_key": values["workspace_key"],
        "plan_id": str(plan.plan_id),
        "version_id": version_id,
        "data_name": "daily_prices",
        "history_mode": detail.history_mode,
        "source_identity": identity,
        "physical_rows": detail.physical_rows,
    }
