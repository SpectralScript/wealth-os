"""从公共目录投影宿主可选择的输入及各项声明限制。"""

from dataclasses import asdict
from tempfile import TemporaryDirectory

from app.application.quant_gateway import (
    QuantInputDefinition,
    QuantInputDefinitions,
    QuantSourceField,
)
from app.domain.data_preparation import PREPARATION_ASSETS
from app.infrastructure.wealth_quant.factor_catalog import window_templates

DEFAULT_LABELS = (
    "forward_adjusted_return_1d", "forward_adjusted_return_5d", "forward_volatility_5d",
)
UNIVERSES = ("explicit", "research", "deployable")


def definitions(identity: str) -> QuantInputDefinitions:
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.datasets import ReadinessPolicy
    from wealth_quant.features.catalog.universe_definitions import universe_dependencies
    from wealth_quant.modeling import prediction_research_catalog
    from wealth_quant.providers.tushare import TushareConfig

    labels = tuple(dict.fromkeys((
        *DEFAULT_LABELS,
        *(label for family in prediction_research_catalog() for task in family.tasks
          if task.stage == "baseline" for label in task.labels),
    )))
    # 这里只检查宿主已接入的 TuShare 声明。精确版本及授权在冻结时核验。
    providers = {"tushare": TushareConfig().create_provider()}
    with TemporaryDirectory(prefix="wealth-os-definitions-") as root:
        with open_workspace(WorkspaceConfig(root=root), providers=providers) as opened:
            values = opened.features.availability(require_fixed_versions=False)
            result = []
            for kind, names, reasons in (
                ("universes", UNIVERSES, opened.universes.availability()),
                ("features", tuple(sorted(values)), values),
                ("labels", labels, opened.labels.availability()),
            ):
                namespace = getattr(opened, kind)
                for name in names:
                    definition = namespace.definition(name)
                    reason = reasons[name]
                    if kind == "features":
                        try:
                            assets = tuple(
                                sorted(
                                    {
                                        asset
                                        for binding in opened.features.dependencies(name)
                                        for asset in binding.sources
                                    }
                                )
                            )
                        except LookupError:
                            assets = tuple(
                                sorted({item.source_asset for item in definition.inputs})
                            )
                    elif kind == "universes":
                        assets = universe_dependencies(name)
                    else:
                        assets = opened.labels.standard_dependencies(name)
                    unprepared = sorted(set(assets) - PREPARATION_ASSETS)
                    if kind == "features" and reason is None and unprepared:
                        reason = "宿主尚未接入固定来源：" + "、".join(unprepared)
                    elif kind == "features" and reason is None and "index_prices" in assets:
                        reason = "需使用已在 WealthQuant 选定基准、固定指数日线并生成的 Dataset。"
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
                                for f in namespace.schema(name)
                            ),
                            declaration_reason=reason,
                            input_assets=assets,
                        )
                    )
    return QuantInputDefinitions(
        identity,
        tuple(result),
        {
            "standard": asdict(ReadinessPolicy()),
            "complete_history": asdict(ReadinessPolicy(require_complete_history=True)),
        },
        window_templates(),
    )
