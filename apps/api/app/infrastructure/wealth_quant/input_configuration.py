"""输入定义的有限公共目录；仅投影元数据，不装配或计算研究数据。"""

from dataclasses import asdict
from tempfile import TemporaryDirectory

from app.application.quant_gateway import (
    QuantInputDefinition,
    QuantInputDefinitions,
    QuantSourceField,
)

FEATURES = ("total_return_1d", "close_to_moving_average_5d", "book_to_price")
LABELS = ("forward_adjusted_return_1d", "forward_adjusted_return_5d", "forward_volatility_5d")
UNIVERSES = ("explicit", "research", "deployable")


def definitions(identity: str) -> QuantInputDefinitions:
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.datasets import ReadinessPolicy
    from wealth_quant.features.catalog.universe_definitions import universe_dependencies

    # 定义查询不接触用户技术目录；库的资源工厂仅在临时目录装配本地存储。
    with TemporaryDirectory(prefix="wealth-os-definitions-") as root:
        with open_workspace(WorkspaceConfig(root=root)) as opened:
            result = []
            for kind, names in (
                ("universes", UNIVERSES),
                ("features", FEATURES),
                ("labels", LABELS),
            ):
                namespace = getattr(opened, kind)
                availability = namespace.availability()
                for name in names:
                    definition = namespace.definition(name)
                    schema = namespace.schema(name)
                    result.append(
                        QuantInputDefinition(
                            kind=kind,
                            name=name,
                            definition_hash=str(definition.definition_hash),
                            description=definition.description,
                            fields=tuple(
                                QuantSourceField(
                                    f.name,
                                    str(f.type),
                                    f.nullable,
                                    (f.metadata or {}).get(b"unit", b"").decode() or None,
                                )
                                for f in schema
                            ),
                            declaration_reason=availability[name],
                            input_assets=(
                                universe_dependencies(name)
                                if kind == "universes"
                                else tuple(
                                    sorted(
                                        {
                                            source
                                            for binding in namespace.dependencies(name)
                                            for source in binding.sources
                                        }
                                    )
                                )
                                if kind == "features"
                                else namespace.standard_dependencies(name)
                            ),
                        )
                    )
    return QuantInputDefinitions(
        identity,
        tuple(result),
        {
            "standard": asdict(ReadinessPolicy()),
            "complete_history": asdict(ReadinessPolicy(require_complete_history=True)),
        },
    )
