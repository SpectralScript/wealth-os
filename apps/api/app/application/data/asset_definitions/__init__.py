"""当前数据资产定义及其部署入口。"""

from app.application.data.asset_definitions.g6_extended_assets import (
    SPECS as SUPPORTING_ASSET_SPECS,
)
from app.application.data.asset_definitions.g6_extended_assets import (
    SUPPORTING_ASSET_KEYS,
    asset_arrow_schema,
    build_extended_asset_definition,
    build_extended_check_registry,
    build_extended_quality_policy,
    build_extended_source_selection_policy,
    build_extended_transform_registry,
    is_production_tradable,
    register_supporting_asset_definitions,
    resolve_point_in_time,
)
from app.application.data.asset_definitions.r01_universe import (
    CN_A_UNIVERSE_ASSET_KEY,
    build_cn_a_universe_asset_definition,
    register_cn_a_universe_asset_definition,
)

__all__ = (
    "CN_A_UNIVERSE_ASSET_KEY",
    "SUPPORTING_ASSET_KEYS",
    "SUPPORTING_ASSET_SPECS",
    "build_cn_a_universe_asset_definition",
    "asset_arrow_schema",
    "build_extended_asset_definition",
    "build_extended_check_registry",
    "build_extended_quality_policy",
    "build_extended_source_selection_policy",
    "build_extended_transform_registry",
    "is_production_tradable",
    "register_supporting_asset_definitions",
    "register_cn_a_universe_asset_definition",
    "resolve_point_in_time",
)
