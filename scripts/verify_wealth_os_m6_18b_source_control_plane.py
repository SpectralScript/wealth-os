#!/usr/bin/env python3
"""校验 M6.18B：来源控制面已从旧 L1—L4 执行面拆出。"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_CONTROL = ROOT / "apps/api/app/application/source_control.py"
MODEL = ROOT / "apps/api/app/models/source_control.py"
DEPENDENCIES = ROOT / "apps/api/app/api/dependencies/data_platform.py"
ROUTER = ROOT / "apps/api/app/api/v1/data_platform.py"
WORKER = ROOT / "apps/api/app/workers/data/composition.py"
TASK = ROOT / "apps/api/app/workers/data_platform_tasks.py"
GATEWAY_PORT = ROOT / "apps/api/app/application/quant_gateway.py"
GATEWAY_ADAPTER = ROOT / "apps/api/app/infrastructure/wealth_quant/gateway.py"
MIGRATION = ROOT / "apps/api/alembic/versions/20260819_0126_source_control_plane.py"
DOCUMENT = ROOT / "docs/project/wealth-quant-m6-18b-source-control-plane.md"

OLD_RUNTIME_MARKERS = (
    "ConnectorSourceProbeGateway",
    "SourceHealthService",
    "build_local_source_probe_gateway",
    "build_production_source_probe_gateway",
    "ensure_supported_source_definitions",
)


def main() -> int:
    errors: list[str] = []
    required = (
        SOURCE_CONTROL,
        MODEL,
        DEPENDENCIES,
        ROUTER,
        WORKER,
        TASK,
        GATEWAY_PORT,
        GATEWAY_ADAPTER,
        MIGRATION,
        DOCUMENT,
    )
    for path in required:
        if not path.is_file():
            errors.append(f"缺少 M6.18B 文件：{path.relative_to(ROOT)}。")
    if errors:
        return _fail(errors)

    model = MODEL.read_text(encoding="utf-8")
    for marker in (
        "class SourceControlConnection(Base)",
        "class SourceControlHealthObservation(Base)",
        "class SourceControlAuditEvent(Base)",
    ):
        if marker not in model:
            errors.append(f"来源控制面模型缺少：{marker}。")
    if "DataPlatformBase" in model or "wealth_data" in model:
        errors.append("来源控制面仍绑定旧 wealth_data metadata/schema。")

    service = SOURCE_CONTROL.read_text(encoding="utf-8")
    if "class SourceControlService" not in service:
        errors.append("缺少独立 SourceControlService。")
    if "from app.infrastructure.data" in service:
        errors.append("SourceControlService 不得导入旧数据平台基础设施。")
    for forbidden in (
        "StreamDefinitionModel",
        "SourceStreamModel",
        "SourceHealthCheckModel",
        "MaterializationDefinitionModel",
        "SourceSelectionPolicyModel",
    ):
        if forbidden in service:
            errors.append(f"来源控制面重新消费旧执行/数据事实：{forbidden}。")

    dependencies = DEPENDENCIES.read_text(encoding="utf-8")
    worker = WORKER.read_text(encoding="utf-8")
    for path, source in ((DEPENDENCIES, dependencies), (WORKER, worker)):
        for marker in OLD_RUNTIME_MARKERS:
            if marker in source:
                errors.append(
                    f"生产组合根重新装配旧来源执行链：{path.relative_to(ROOT)}:{marker}。"
                )
    if "SqlAlchemyDataPlatformUnitOfWork" in worker:
        errors.append("来源健康 Worker 重新装配旧 DataPlatform UOW。")
    if "get_source_control_service" not in dependencies:
        errors.append("FastAPI 组合根没有独立来源控制面。")
    if "SourceControlService(" not in worker:
        errors.append("Data Worker 没有使用独立来源控制面。")

    router = ROUTER.read_text(encoding="utf-8")
    source_route_region = router[router.find('"/source-connectors"') :]
    if "Depends(get_source_control_service)" not in source_route_region:
        errors.append("来源 API 没有切换到 SourceControlService。")

    port = GATEWAY_PORT.read_text(encoding="utf-8")
    adapter = GATEWAY_ADAPTER.read_text(encoding="utf-8")
    for marker in (
        "class QuantSourceProbeRequest",
        "class QuantSourceProbeResult",
        "def probe_source",
    ):
        if marker not in port:
            errors.append(f"QuantGateway 缺少来源探测契约：{marker}。")
    # S10 已退役 a6 实现；P02 迁移公开契约前，不允许静默恢复读取或来源执行。
    tree = ast.parse(adapter)
    gateway = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "WealthQuantGateway"
    )
    operation = next(
        node
        for node in gateway.body
        if isinstance(node, ast.FunctionDef) and node.name == "probe_source"
    )
    body = operation.body
    blocked = (
        len(body) == 1
        and isinstance(body[0], ast.Raise)
        and isinstance(body[0].exc, ast.Call)
        and isinstance(body[0].exc.func, ast.Name)
        and body[0].exc.func.id == "QuantGatewayIncompatibleError"
    )
    if not blocked:
        errors.append("probe_source 尚未按 P02 公开契约准入，必须在任何库调用前明确拒绝。")

    task = TASK.read_text(encoding="utf-8")
    if "wealth_os.source_control.check_source_health" not in task:
        errors.append("健康任务没有使用 WealthOS 来源控制面命名。")
    if "wealth_quant.data_platform.check_source_health" in task:
        errors.append("旧的伪 WealthQuant Data Worker 任务名重新出现。")

    migration = MIGRATION.read_text(encoding="utf-8")
    for table in (
        "source_control_connections",
        "source_control_health_observations",
        "source_control_audit_events",
    ):
        if table not in migration:
            errors.append(f"来源控制面迁移缺少表：{table}。")

    if errors:
        return _fail(errors)
    print(
        "WealthOS M6.18B 门禁通过：来源配置、凭证引用、启停、健康投影与审计"
        "已独立保留，来源控制面保留，未迁移的来源探测在 Gateway 失败关闭。"
    )
    return 0


def _fail(errors: list[str]) -> int:
    print("WealthOS M6.18B 门禁失败：", file=sys.stderr)
    for error in errors:
        print(f"- {error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
