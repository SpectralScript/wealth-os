"""因子只读目录与当前 WealthQuant 公共契约一致。"""

from functools import cache
from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.api.v1.auth import get_current_user
from app.application.quant_gateway import QuantGatewayDependencyError
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway
from app.main import create_app


@cache
def _专项口径代码():
    from wealth_quant.features.catalog.factor_taxonomy import _catalog_annotations

    return {item.code for _, item in _catalog_annotations()}


def _专项口径(rows):
    codes = _专项口径代码()
    return {row["coverage"]["code"]: row for row in rows if row["coverage"]["code"] in codes}


def test_因子目录与定义一致且不计算或读取市场数据(tmp_path, monkeypatch):
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data.processing.catalog import STANDARD_SPECS
    from wealth_quant.features import (
        factor_catalog_consolidations,
        factor_categories,
        factor_definition_category,
    )
    from wealth_quant.providers.tushare import TushareConfig, TushareProvider
    from wealth_quant.workspace.factors import FactorAccessor

    forbidden = Mock(side_effect=AssertionError("元数据读取不应运行评估或访问数据来源"))
    monkeypatch.setattr(TushareConfig, "resolve", forbidden)
    for operation in ("fetch_raw", "fetch_scope", "fetch_native", "fetch_snapshot"):
        monkeypatch.setattr(TushareProvider, operation, forbidden)
    monkeypatch.setattr(FactorAccessor, "evaluate", forbidden)
    monkeypatch.setattr(FactorAccessor, "values", forbidden)
    monkeypatch.setattr(FactorAccessor, "definition", property(forbidden))

    root = tmp_path / "customer-data"
    gateway = WealthQuantGateway(runtime_root=root)
    catalog = gateway.list_factors()
    assert [category.code for category in catalog.categories] == [
        category.code for category in factor_categories()
    ]
    definitions = {row.definition.name: row.definition for row in catalog.entries if row.definition}
    assert all(
        item.category.code == factor_definition_category(name).code
        for name, item in definitions.items()
    )
    with open_workspace(WorkspaceConfig(root=tmp_path / "public")) as workspace:
        availability = workspace.factors.availability()
        for name in availability:
            dependencies = workspace.features.dependencies(name)
            assert dependencies and all(
                set(dep.sources) <= STANDARD_SPECS.keys() for dep in dependencies
            )
            assert "未声明标准数据" not in (availability[name] or "")
        consolidated = factor_catalog_consolidations()
        series_fields = {
            row.definition.name for row in catalog.entries
            if row.definition is not None and row.coverage.status == "registered"
        }
        assert series_fields == availability.keys() - consolidated.keys()
        assert definitions["book_to_price"].availability_reason is None
        for name in ("parent_equity_yield", "gross_margin_from_statements_quarter"):
            assert "逐期财务原值" in definitions[name].availability_reason
        assert "独立权限" in definitions["tail_return_15m"].availability_reason
        assert {merge.previous for row in catalog.entries for merge in row.consolidated} == set(
            consolidated
        )
        for old_name in ("cumulative_share_turnover_20d", "group_leader_rotation_1d"):
            detail = gateway.describe_factor(old_name)
            assert detail is not None
            assert detail.output_column == old_name
            assert detail.consolidation is not None
            assert detail.consolidation.preferred == consolidated[old_name].preferred
        for name in ("book_to_price", "close_to_moving_average_5d"):
            detail = gateway.describe_factor(name)
            assert detail is not None
            definition = workspace.features.definition(name)
            assert detail.source_identity == catalog.source_identity
            assert detail.factor.definition_hash == str(definition.definition_hash)
            assert detail.window_length == definition.window.length
            assert detail.parameters["required_columns"] == list(
                definition.calculation.parameters["required_columns"]
            )
            assert [(f.name, f.type, f.nullable, f.unit) for f in detail.fields] == [
                (
                    f.name,
                    str(f.type),
                    f.nullable,
                    (f.metadata or {}).get(b"unit", b"").decode() or None,
                )
                for f in workspace.features.schema(name)
            ]
            assert [
                (d.column, d.sources, d.frequency, d.observation_lag_sessions)
                for d in detail.dependencies
            ] == [
                (d.source_column or d.column, d.sources, d.frequency, d.observation_lag_sessions)
                for d in workspace.features.dependencies(name)
            ]
        for name, source in (
            ("announced_holder_contraction", "shareholder_counts"),
            ("financial_report_age_days", "fundamental_metrics"),
            ("repurchase_intensity_60d", "repurchase_execution_daily"),
            ("text_sentiment_change_5d", "security_sentiment_scores"),
        ):
            detail = gateway.describe_factor(name)
            assert detail is not None
            if source in {"repurchase_execution_daily", "security_sentiment_scores"}:
                assert detail.factor.availability_reason
            else:
                assert detail.factor.availability_reason is None
            assert any(source in item.sources for item in detail.dependencies)
        for name in ("repurchase_intensity_60d", "text_sentiment_change_5d"):
            assert "经授权的固定原料" in (availability[name] or "")
        assert availability["return_on_equity"] is None
        assert availability["financial_report_age_days"] is None
        assert availability["conservative_asset_growth"] is None
        assert availability["express_core_profit_growth"] is None
        assert availability["forecast_profit_growth_midpoint"] is None
        annualized = gateway.describe_factor("linear_annualized_return_on_equity")
        assert annualized is not None
        assert any(
            item.column == "reporting_period_end" and item.sources == ("fundamental_metrics",)
            for item in annualized.dependencies
        )
    assert gateway.describe_factor("unknown_factor") is None
    assert not root.exists()
    forbidden.assert_not_called()


def test_目录与详情通过认证并按公开身份读取(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "cannot-create")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    with TestClient(app) as client:
        assert client.get("/api/v1/quant/factors").status_code == 401
        assert client.get("/api/v1/quant/factors/book_to_price").status_code == 401
        app.dependency_overrides[get_current_user] = lambda: object()
        catalog = client.get("/api/v1/quant/factors")
        assert catalog.status_code == 200
        taxonomy = {category["code"]: category for category in catalog.json()["categories"]}
        assert len(taxonomy) == 23
        assert taxonomy["F23"]["group_name"] == "基金专属特征"
        entries = catalog.json()["entries"]
        codes = _专项口径代码()
        valuation = {
            row["coverage"]["code"]: row["coverage"] for row in entries
            if row["category"]["code"] == "F01" and row["coverage"]["code"] in codes
        }
        assert len(valuation) == 13
        assert valuation["EP"]["field"] == "parent_earnings_yield"
        assert valuation["VAL_RESIDUAL"]["status"] == "fixed_cross_section"
        ebit = next(row for row in entries if row["coverage"]["code"] == "EBIT_EV")
        reason = ebit["definition"]["availability_reason"]
        assert "历史披露核验" in reason and "优先股权益" in reason
        detail = client.get(f"/api/v1/quant/factors/{ebit['factor_id']}")
        assert detail.status_code == 200
        assert detail.json()["factor"]["availability_reason"] == reason
        quality = {
            row["coverage"]["code"]: row["coverage"] for row in entries
            if row["category"]["code"] == "F02" and row["coverage"]["code"] in codes
        }
        assert set(quality) == {
            "ROE",
            "ROA",
            "ROIC",
            "GP_A",
            "GPM",
            "NPM",
            "OPM",
            "GPM_QUARTER",
            "NPM_QUARTER",
            "OPM_QUARTER",
            "ATO",
            "CASH_CONVERSION",
            "ACCRUAL",
            "CORE_PROFIT",
            "EARN_STABILITY",
            "GPM_CHANGE",
            "ROIC_CHANGE",
        }
        assert all(item["status"] == "registered" for item in quality.values())
        assert {"items", "valuation_factors", "quality_factors"}.isdisjoint(catalog.json())
        from wealth_quant.features import public_factor_catalog

        assert {row["coverage"]["code"] for row in entries} == {
            entry.coverage.code for entry in public_factor_catalog()
        }
        by_name = {row["coverage"]["field"]: row for row in entries}
        assert all(row["object_types"] for row in entries)
        for name, expected in {
            "book_to_price": ["stock"],
            "total_return_20d": ["stock", "etf"],
            "group_equal_weight_return_1d": [
                "market_board", "industry_board", "theme_board", "custom_board",
            ],
            "industry_rank_jump_5d": ["industry_board"],
            "bank_net_interest_income_growth_yoy": ["industry_board"],
            "industry_top_retention_1d": ["market_board"],
            "etf_equity_weighted_roa_ttm": ["etf"],
        }.items():
            response = client.get(f"/api/v1/quant/factors/{name}")
            assert response.status_code == 200
            detail = response.json()
            assert detail["object_types"] == by_name[name]["object_types"] == expected
            assert {asset for dep in detail["etf_dependencies"] for asset in dep["sources"]} == (
                {"fund_prices", "fund_adjustment_factors", "trading_calendar"}
                if expected == ["stock", "etf"] else set()
            )
        for name in ("book_to_price", "parent_earnings_yield", "fundamental_valuation_residual"):
            response = client.get(f"/api/v1/quant/factors/{name}")
            assert response.status_code == 200
            detail = response.json()
            assert detail["coverage"] == by_name[name]["coverage"]
            assert detail["factor"] == by_name[name]["definition"]
            assert detail["coverage"]["name"] and detail["coverage"]["formula"]
            assert all(dep["sources"] for dep in detail["dependencies"])
            assert all(
                not asset.startswith("features_")
                for dep in detail["dependencies"] for asset in dep["sources"]
            )
        definitions = [item["definition"] for item in entries if item["definition"] is not None]
        names = {item["name"] for item in definitions}
        native_names = {
            row["definition"]["name"] for row in entries
            if row["definition"] is not None and row["coverage"]["status"] == "registered"
        }
        assert len(definitions) == len(names)
        from wealth_quant.features import (
            etf_structure_factors,
            factor_catalog_consolidations,
            group_dynamics_factors,
            industry_fundamental_factors,
            leadership_rotation_factors,
            macro_cross_market_factors,
            market_regime_factors,
        )

        assert names - native_names == {
            "industry_relative_earnings_yield",
            "fundamental_valuation_residual",
        } | {
            item.field
            for item in (
                *group_dynamics_factors(),
                *leadership_rotation_factors(),
                *industry_fundamental_factors(),
                *market_regime_factors(),
                *macro_cross_market_factors(),
                *etf_structure_factors(),
            )
            if item.field is not None and item.field not in factor_catalog_consolidations()
        }
        assert native_names <= names
        assert {row["coverage"]["code"] for row in entries if row["definition"] is None} == {
            "FWD_EP",
            "PEG",
            "FWD_GROWTH",
            "F_SCORE",
            "FWD_DIV_YIELD",
            "NET_BUYBACK",
            "SHAREHOLDER_YIELD",
            "DILUTION",
            "UPGRADE_RATIO",
            "RATING_CHANGE",
            "TARGET_UPSIDE",
            "STATE_OWN",
            "BIDASK_SPREAD",
            "OFI",
            "BOOK_IMBALANCE",
            "SHORT_TRADE",
            "SEAL_DURATION",
            "NEWS_COUNT",
            "NEWS_ACCEL",
            "NEWS_SENTIMENT",
            "NEWS_NOVELTY",
            "POLICY_RELEVANCE",
            "SUPPLY_CHAIN",
            "SECTOR_DIFFUSION",
            "CAPACITY_UTIL",
            "PRODUCT_PRICE",
            "ORDER_GROWTH",
            "SUPPLY_DEMAND_GAP",
            "IND_POLICY",
            "PENETRATION",
            "MKT_CROWDING",
            "CN_INFLATION_EXPECTATION",
            "US_DOLLAR_INDEX",
            "SEMICONDUCTOR_INDEX",
            "USDCNY_SPOT",
            "MAJOR_POLICY_EVENT",
            "ETF_PREMIUM_SSE",
            "ETF_NON_EQUITY_HOLDINGS",
            "ETF_EXPENSE_OTHER",
            "ETF_QDII_TRACKING",
        }
        growth = {
            row["coverage"]["code"]: row
            for row in entries
            if row["category"]["code"] == "F03" and row["coverage"]["code"] in _专项口径代码()
        }
        assert set(growth) == {
            "REV_YOY",
            "NP_YOY",
            "CORE_NP_YOY",
            "CFO_YOY",
            "EPS_GROWTH",
            "REV_QOQ",
            "NP_QOQ",
            "REV_ACCEL",
            "NP_ACCEL",
            "REV_CAGR_1Y",
            "REV_CAGR",
            "REV_CAGR_5Y",
            "RD_GROWTH",
            "CONTRACT_GROWTH",
            "FWD_GROWTH",
        }
        assert growth["REV_YOY"]["definition"]["name"] == "revenue_growth_ttm_yoy"
        assert growth["FWD_GROWTH"]["coverage"]["status"] == "missing_dependencies"
        investment = {
            row["coverage"]["code"]: row
            for row in entries
            if row["category"]["code"] == "F04" and row["coverage"]["code"] in _专项口径代码()
        }
        assert set(investment) == {
            "ASSET_GROWTH",
            "NOA_GROWTH",
            "CAPEX_A",
            "CAPEX_GROWTH",
            "PPE_GROWTH",
            "INV_GROWTH",
            "INV_ABNORMAL",
            "AR_ABNORMAL",
            "RD_INTENSITY",
            "INCR_ROIC",
            "CIP_A",
            "INTANGIBLE_A",
        }
        assert investment["ASSET_GROWTH"]["definition"]["name"] == "asset_growth_yoy"
        assert all(row["coverage"]["status"] == "registered" for row in investment.values())
        for code, field, asset in (
            ("NOA_GROWTH", "noncurrent_exint", "financial_source_fields"),
            ("RD_INTENSITY", "rd_exp", "financial_source_fields"),
            ("INCR_ROIC", "invest_capital", "financial_source_fields"),
            ("CIP_A", "cip", "financial_balance_amounts"),
        ):
            row = investment[code]
            name = row["definition"]["name"]
            response = client.get(f"/api/v1/quant/factors/{name}")
            assert response.status_code == 200
            detail = response.json()
            assert detail["coverage"] == row["coverage"]
            assert any(
                dep["column"] == field and asset in dep["sources"] for dep in detail["dependencies"]
            )
            assert next(it for it in detail["fields"] if it["name"] == name)["unit"] == "ratio"
        for code, asset, field in (
            ("EPS_GROWTH", "financial_income_amounts", "basic_eps"),
            ("RD_GROWTH", "financial_income_amounts", "rd_exp"),
            ("CONTRACT_GROWTH", "financial_balance_amounts", "contract_liab"),
        ):
            row = growth[code]
            name = row["definition"]["name"]
            response = client.get(f"/api/v1/quant/factors/{name}")
            assert response.status_code == 200
            detail = response.json()
            assert detail["coverage"] == row["coverage"]
            assert any(
                asset in dep["sources"] and dep["column"] == field for dep in detail["dependencies"]
            )
            assert next(it for it in detail["fields"] if it["name"] == name)["unit"] == "ratio"
        f02 = {
            row["definition"]["name"]: row for row in entries if row["category"]["code"] == "F02"
        }
        disclosed = f02["return_on_equity"]["coverage"]
        assert disclosed["code"] == "RETURN_ON_EQUITY"
        assert disclosed["name"] == "披露净资产收益率"
        assert disclosed["status"] == "registered"
        assert f02[quality["ROIC"]["field"]]["coverage"] == quality["ROIC"]
        for code, source in (
            ("ROE", "financial_balance_amounts"),
            ("ROIC", "financial_source_fields"),
        ):
            row = client.get(f"/api/v1/quant/factors/{quality[code]['field']}")
            assert row.status_code == 200
            assert row.json()["factor"]["category"]["code"] == "F02"
            assert row.json()["coverage"] == quality[code]
            assert any(source in item["sources"] for item in row.json()["dependencies"])
            assert "逐期财务原值" in row.json()["factor"]["availability_reason"]
        for code, unit in (("ATO", "multiple"), ("ROIC", "ratio"), ("GP_A", "ratio")):
            field = quality[code]["field"]
            detail = client.get(f"/api/v1/quant/factors/{field}")
            assert detail.status_code == 200
            assert (
                next(item["unit"] for item in detail.json()["fields"] if item["name"] == field)
                == unit
            )
        context = client.get("/api/v1/quant/factors/fundamental_valuation_residual")
        assert context.status_code == 200
        assert context.json()["factor"]["category"]["code"] == "F01"
        assert context.json()["calculation_id"] == "fixed_f01_valuation"
        assert {"dependency_reason", "evaluation_frequency"}.isdisjoint(context.json())
        assert context.json()["coverage"] == valuation["VAL_RESIDUAL"]
        assert {
            code for code, item in valuation.items() if item["status"] == "missing_dependencies"
        } == {
            "FWD_EP",
            "PEG",
        }
        detail = client.get("/api/v1/quant/factors/book_to_price")
        assert detail.status_code == 200
        assert detail.json()["factor"]["category"] == taxonomy["F01"]
        assert detail.json()["factor"] == by_name["book_to_price"]["definition"]
        assert detail.json()["factor"]["meaning"]
        assert detail.json()["factor"]["meaning"] == detail.json()["hypothesis"]
        assert detail.json()["source_identity"] == catalog.json()["source_identity"]
        cards = client.get("/api/v1/quant/factor-research-cards")
        assert cards.status_code == 200
        market_cards = [card for card in cards.json() if card["category_code"] == "F21"]
        assert len(market_cards) == catalog.json()["research_card_counts"]["F21"] > 0
        assert any(row["category"]["code"] == "F21" for row in entries)
        assert client.get("/api/v1/quant/factors/unknown_factor").status_code == 404
        assert client.get("/api/v1/quant/factors/INVALID!").status_code == 422


def test_F05统一目录展示精确依赖与评分缺口(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors")
        assert response.status_code == 200
        health = {
            row["coverage"]["code"]: row
            for row in response.json()["entries"]
            if row["category"]["code"] == "F05" and row["coverage"]["code"] in _专项口径代码()
        }
        assert set(health) == {
            "DEBT_A",
            "INT_DEBT_A",
            "NET_GEARING",
            "CURRENT_RATIO",
            "QUICK_RATIO",
            "INTEREST_COVER",
            "CASH_DEBT",
            "CFO_DEBT",
            "SHORT_DEBT_CASH",
            "GOODWILL_EQUITY",
            "Z_SCORE",
            "F_SCORE",
            "M_SCORE",
        }
        assert health["F_SCORE"]["definition"] is None
        assert health["F_SCORE"]["coverage"]["status"] == "missing_dependencies"
        assert "可证实无发行" in health["F_SCORE"]["coverage"]["note"]
        for code, raw_field, asset, unit in (
            ("INTEREST_COVER", "fin_exp_int_exp", "financial_income_amounts", "multiple"),
            ("CASH_DEBT", "c_cash_equ_end_period", "financial_cashflow_amounts", "ratio"),
            ("Z_SCORE", "retained_earnings", "financial_source_fields", "points"),
            ("M_SCORE", "continued_net_profit", "financial_income_amounts", "points"),
        ):
            name = health[code]["definition"]["name"]
            response = client.get(f"/api/v1/quant/factors/{name}")
            assert response.status_code == 200
            detail = response.json()
            assert detail["coverage"] == health[code]["coverage"]
            assert any(
                dep["column"] == raw_field and asset in dep["sources"]
                for dep in detail["dependencies"]
            )
            assert (
                next(field["unit"] for field in detail["fields"] if field["name"] == name) == unit
            )
        assert not (tmp_path / "read-only").exists()


def test_目录与详情在依赖不可用时返回可恢复错误():
    app = create_app()
    gateway = Mock(
        list_factors=Mock(side_effect=QuantGatewayDependencyError("因子目录依赖不可用。")),
        describe_factor=Mock(side_effect=QuantGatewayDependencyError("因子目录依赖不可用。")),
    )
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        for path in ("/api/v1/quant/factors", "/api/v1/quant/factors/book_to_price"):
            result = client.get(path)
            assert result.status_code == 503
            assert result.json()["error"]["code"] == "quant_dependency_unavailable"


def test_F06统一目录展示实际回购和分红数据条件(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors")
        assert response.status_code == 200
        rows = [row for row in response.json()["entries"] if row["category"]["code"] == "F06"]
        coverage = _专项口径(rows)
        required = {
            "DIV_YIELD": {"daily_prices", "shareholder_cash_dividend_history"},
            "PAYOUT": {"financial_income_amounts", "shareholder_cash_dividend_history"},
            "DIV_GROWTH": {"shareholder_cash_dividend_history"},
            "DIV_STABILITY": {"shareholder_cash_dividend_history"},
            "BUYBACK_YIELD": {"daily_indicators", "repurchase_execution_daily"},
        }
        gaps = {"FWD_DIV_YIELD", "NET_BUYBACK", "SHAREHOLDER_YIELD", "DILUTION"}
        assert set(coverage) == set(required) | gaps
        assert all(coverage[code]["definition"] is None for code in gaps)
        assert all(coverage[code]["coverage"]["status"] == "missing_dependencies" for code in gaps)
        assert {"dividend_yield_ttm", "repurchase_intensity_60d"} <= {
            row["definition"]["name"] for row in rows if row["definition"] is not None
        }
        for code, assets in required.items():
            name = coverage[code]["definition"]["name"]
            detail = client.get(f"/api/v1/quant/factors/{name}").json()
            assert {source for dep in detail["dependencies"] for source in dep["sources"]} == assets
            assert next(field["unit"] for field in detail["fields"] if field["name"] == name) == (
                "score" if code == "DIV_STABILITY" else "ratio"
            )


def test_F07统一目录展示机构快照公告依赖及缺项(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors")
        assert response.status_code == 200
        rows = [row for row in response.json()["entries"] if row["category"]["code"] == "F07"]
        coverage = _专项口径(rows)
        analyst = "analyst_annual_forecast_snapshots"
        with_actual = {analyst, "financial_income_amounts"}
        required = {
            "EPS_REVISION": ({analyst}, "ratio"),
            "NP_REVISION": ({analyst}, "ratio"),
            "EST_DISPERSION": ({analyst}, "CNY"),
            "EARN_SURPRISE": (with_actual, "CNY/share"),
            "SUE": (with_actual, "score"),
            "REV_SURPRISE": (with_actual, "ratio"),
            "SURPRISE_AGE": (with_actual, "trading_sessions"),
            "GUIDANCE_REVISION": ({"earnings_forecasts"}, "ratio"),
        }
        gaps = {"UPGRADE_RATIO", "RATING_CHANGE", "TARGET_UPSIDE"}
        assert set(coverage) == set(required) | gaps
        assert all(coverage[code]["definition"] is None for code in gaps)
        assert all(coverage[code]["coverage"]["status"] == "missing_dependencies" for code in gaps)
        assert {"express_core_profit_growth", "forecast_profit_growth_midpoint"} <= {
            row["definition"]["name"] for row in rows if row["definition"] is not None
        }
        for code, (assets, unit) in required.items():
            name = coverage[code]["definition"]["name"]
            response = client.get(f"/api/v1/quant/factors/{name}")
            assert response.status_code == 200
            detail = response.json()
            assert {source for dep in detail["dependencies"] for source in dep["sources"]} == assets
            output_unit = next(field["unit"] for field in detail["fields"] if field["name"] == name)
            assert output_unit == unit


def test_F08统一目录展示用途标签与国有股权缺口(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors")
        assert response.status_code == 200
        rows = [row for row in response.json()["entries"] if row["category"]["code"] == "F08"]
        coverage = _专项口径(rows)
        assert set(coverage) == {
            "LOG_MV", "LOG_FLOAT_MV", "FREE_FLOAT", "NONLINEAR_SIZE", "LIST_AGE", "STATE_OWN",
            "OWN_CONCENTRATION", "INSIDER_OWN", "PLEDGE_RATIO", "HOLDER_CHANGE",
            "INTANGIBLE_CAPITAL",
        }
        assert coverage["STATE_OWN"]["definition"] is None
        assert coverage["STATE_OWN"]["coverage"]["status"] == "missing_dependencies"
        assert coverage["LOG_MV"]["definition"]["name"] == "log_market_cap"
        assert coverage["LOG_MV"]["coverage"]["usage_tags"] == ["risk", "control"]
        required = {
            "LIST_AGE": ({"securities"}, ["control"]),
            "INSIDER_OWN": ({"ownership_disclosures", "financial_share_counts"},
                            ["predictor", "control"]),
            "PLEDGE_RATIO": ({"ownership_disclosures"}, ["risk"]),
            "HOLDER_CHANGE": ({"shareholder_counts"}, ["predictor", "control"]),
            "INTANGIBLE_CAPITAL": ({"financial_source_fields"}, ["predictor", "control"]),
        }
        for code, (assets, tags) in required.items():
            entry = coverage[code]
            name = entry["definition"]["name"]
            detail = client.get(f"/api/v1/quant/factors/{name}")
            assert detail.status_code == 200
            payload = detail.json()
            assert payload["coverage"]["usage_tags"] == tags == entry["coverage"]["usage_tags"]
            assert {asset for dep in payload["dependencies"] for asset in dep["sources"]} == assets


def test_F09动量趋势统一展示业务代码标准来源和实际复权口径(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors")
        assert response.status_code == 200
        rows = [row for row in response.json()["entries"] if row["category"]["code"] == "F09"]
        coverage = _专项口径(rows)
        assert set(coverage) == {
            "MOM_N", "SKIP_MOM", "MOM_ACCEL", "EMA_BIAS", "MA_BIAS", "MA_ALIGNMENT",
            "LOG_SLOPE", "TREND_R2", "RISK_ADJ_MOM", "TREND_PERSIST", "UP_STREAK",
            "PATH_EFFICIENCY", "ADX", "MACD", "BREAKOUT", "TREND_QUALITY",
        }
        assert all(row["coverage"]["status"] == "registered" for row in coverage.values())
        assert {"trend_quality_10d", "trend_quality_60d", "macd_dif_12_26", "macd_dea_9"} <= {
            row["definition"]["name"] for row in rows if row["definition"] is not None
        }
        for code, expected_unit in (
            ("MOM_N", "ratio"),
            ("SKIP_MOM", "ratio"),
            ("MA_BIAS", "ratio"),
            ("LOG_SLOPE", "log_return_per_session"),
            ("TREND_R2", "ratio"),
            ("TREND_QUALITY", "log_return_per_session"),
            ("BREAKOUT", "ratio"),
        ):
            item = coverage[code]
            name = item["definition"]["name"]
            response = client.get(f"/api/v1/quant/factors/{name}")
            assert response.status_code == 200
            payload = response.json()
            assert payload["coverage"] == item["coverage"]
            assert payload["adjustment"] == "backward_adjusted"
            assert {src for dep in payload["dependencies"] for src in dep["sources"]} == {
                "daily_prices", "adjustment_factors",
            }
            unit = next(field["unit"] for field in payload["fields"] if field["name"] == name)
            assert unit == expected_unit
        assert coverage["MA_BIAS"]["definition"]["name"] == "close_to_moving_average_20d"
        window_template = next(
            item for item in client.get("/api/v1/quant/factors").json()["window_templates"]
            if item["key"] == "momentum"
        )
        assert window_template["default_field"] == "total_return_20d"
        assert {v["value"] for v in window_template["variants"]} >= {"2d", "5d", "30d", "250d"}
        for name in ("total_return_5d", "total_return_30d"):
            detail = client.get(f"/api/v1/quant/factors/{name}")
            assert detail.status_code == 200
            assert detail.json()["window_template"] == window_template
            assert next(f["unit"] for f in detail.json()["fields"] if f["name"] == name) == "ratio"


def test_F10反转与价格位置公开业务覆盖时间单位和标准依赖(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors")
        assert response.status_code == 200
        rows = [row for row in response.json()["entries"] if row["category"]["code"] == "F10"]
        coverage = _专项口径(rows)
        assert set(coverage) == {
            "REV_N", "LONG_REV", "MDD_N", "DRAWDOWN", "RANGE_POS", "HIGH52_DIST", "LOW_DIST",
            "PRICE_Z", "RSI", "CCI", "STOCH", "OVERSOLD_AGE", "REBOUND_SIZE",
            "RECOVERY_RATIO",
        }
        assert all(row["coverage"]["status"] == "registered" for row in coverage.values())
        assert "BB_PCT" in {item["previous_code"] for item in coverage["PRICE_Z"]["consolidated"]}
        assert {
            "long_term_reversal_504d", "maximum_drawdown_full_window_120d", "kdj_d_9_3_3",
            "kdj_j_9_3_3", "distance_from_intraday_high_250d",
        } <= {row["definition"]["name"] for row in rows if row["definition"] is not None}
        for code, row in coverage.items():
            name = row["definition"]["name"]
            response = client.get(f"/api/v1/quant/factors/{name}")
            assert response.status_code == 200
            detail = response.json()
            assert detail["coverage"] == row["coverage"]
            assert detail["adjustment"] == "backward_adjusted"
            assert {src for dep in detail["dependencies"] for src in dep["sources"]} == {
                "daily_prices", "adjustment_factors",
            }
            unit = next(field["unit"] for field in detail["fields"] if field["name"] == name)
            assert unit == {
                "PRICE_Z": "standard_deviations", "OVERSOLD_AGE": "trading_sessions",
                "RSI": "points", "CCI": "points", "STOCH": "points",
            }.get(code, "ratio")
            if code == "HIGH52_DIST":
                assert (detail["window_length"], detail["window_unit"]) == (364, "calendar_days")


def test_F11统一目录区分已登记计算与基准及停牌的固定输入要求(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors")
        assert response.status_code == 200
        rows = [row for row in response.json()["entries"] if row["category"]["code"] == "F11"]
        coverage = _专项口径(rows)
        assert set(coverage) == {
            "VOL_N", "DOWN_VOL", "UP_VOL", "BETA", "DOWN_BETA", "IVOL", "ATR", "NATR", "PARKINSON",
            "VOL_CHANGE", "VOL_OF_VOL", "MAXRET", "MINRET", "SKEW", "KURT", "ES", "JUMP",
        }
        assert all(row["coverage"]["status"] == "registered" for row in coverage.values())
        assert all(set(row["coverage"]["usage_tags"]) == {"risk", "predictor"}
                   for row in coverage.values())
        options = {item.name: item for item in gateway.describe_input_definitions().items}
        for code, row in coverage.items():
            name = row["definition"]["name"]
            response = client.get(f"/api/v1/quant/factors/{name}")
            assert response.status_code == 200
            detail = response.json()
            assert detail["coverage"] == row["coverage"]
            assert detail["adjustment"] == "backward_adjusted"
            sources = {source for dep in detail["dependencies"] for source in dep["sources"]}
            expected = {"daily_prices", "adjustment_factors"}
            if code in {"BETA", "DOWN_BETA", "IVOL"}:
                expected.add("index_prices")
                assert "基准" in options[name].declaration_reason
                assert options[name].evaluation_reason is None
            if code in {"ATR", "NATR"}:
                expected.add("suspensions")
            assert sources == expected
            unit = next(field["unit"] for field in detail["fields"] if field["name"] == name)
            assert unit == {
                "BETA": "beta", "DOWN_BETA": "beta", "ATR": "CNY/share",
                "VOL_CHANGE": "multiple", "SKEW": "dimensionless", "KURT": "dimensionless",
            }.get(code, "ratio")


def test_F12统一目录区分量额股本时点和历史报价缺口(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors")
        assert response.status_code == 200
        rows = [row for row in response.json()["entries"] if row["category"]["code"] == "F12"]
        coverage = _专项口径(rows)
        assert set(coverage) == {
            "LOG_AMOUNT", "ADV_N", "RVOL_N", "RAMOUNT_N", "TURNOVER", "TURN_MA",
            "TURN_ACCEL", "TURN_STD", "TURN_Z", "AMIHUD", "ZERO_TRADE", "VOLUME_HHI",
            "BIDASK_SPREAD", "PRICE_IMPACT",
        }
        assert coverage["TURN_MA"]["consolidated"][0]["previous_code"] == "TURN_SUM"
        missing = coverage.pop("BIDASK_SPREAD")
        assert missing["definition"] is None
        assert missing["coverage"]["status"] == "missing_dependencies"
        assert "历史买一价、卖一价及报价时间" in missing["coverage"]["note"]
        assert all(row["coverage"]["status"] == "registered" for row in coverage.values())
        options = {item.name: item for item in gateway.describe_input_definitions().items}
        for code, row in coverage.items():
            name = row["definition"]["name"]
            response = client.get(f"/api/v1/quant/factors/{name}")
            assert response.status_code == 200
            detail = response.json()
            assert detail["coverage"] == row["coverage"]
            expected = {"daily_prices"}
            if code.startswith("TURN"):
                expected.add("daily_indicators")
                assert any(dep["column"] == "float_shares" for dep in detail["dependencies"])
            if code in {"PRICE_IMPACT", "AMIHUD"}:
                expected.add("adjustment_factors")
                assert detail["adjustment"] == "backward_adjusted"
            else:
                assert detail["adjustment"] == "not_applicable"
            if code == "ZERO_TRADE":
                expected.add("suspensions")
            if code == "PRICE_IMPACT":
                expected.add("money_flows")
                assert options[name].declaration_reason is None
                flow = next(dep for dep in detail["dependencies"]
                            if dep["column"] == "net_money_flow_volume")
                assert flow["observation_lag_sessions"] == 1
            assert {src for dep in detail["dependencies"] for src in dep["sources"]} == expected
            unit = next(field["unit"] for field in detail["fields"] if field["name"] == name)
            assert unit == {
                "LOG_AMOUNT": "ln_CNY", "ADV_N": "CNY", "RVOL_N": "multiple",
                "RAMOUNT_N": "multiple", "TURN_Z": "standard_deviations",
                "AMIHUD": "1/CNY", "PRICE_IMPACT": "return_per_million_shares",
            }.get(code, "ratio")


def test_F13量价目录展示全部业务代码以及分别使用的复权口径(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors")
        assert response.status_code == 200
        rows = [row for row in response.json()["entries"] if row["category"]["code"] == "F13"]
        coverage = _专项口径(rows)
        assert set(coverage) == {
            "PV_CORR", "RV_CORR", "PV_COV", "UP_VOL_RATIO", "DOWN_VOL_RATIO", "VOL_ASYMMETRY",
            "OBV", "VPT", "MFI", "CLV", "CMF", "VOLUME_BREAKOUT", "LOWVOL_PULLBACK",
            "VWAP_BIAS", "PV_DIVERGENCE",
        }
        assert all(row["coverage"]["status"] == "registered" for row in coverage.values())
        for code, row in coverage.items():
            name = row["definition"]["name"]
            response = client.get(f"/api/v1/quant/factors/{name}")
            assert response.status_code == 200
            detail = response.json()
            assert detail["coverage"] == row["coverage"]
            sources = {source for dep in detail["dependencies"] for source in dep["sources"]}
            if code in {"CLV", "CMF", "VWAP_BIAS"}:
                assert detail["adjustment"] == "raw"
                assert sources == {"daily_prices"}
            else:
                assert detail["adjustment"] == "backward_adjusted"
                assert sources == {"daily_prices", "adjustment_factors"}
            unit = next(item["unit"] for item in detail["fields"] if item["name"] == name)
            assert unit == {
                "PV_CORR": "correlation", "RV_CORR": "correlation", "PV_COV": "dimensionless",
                "VOL_ASYMMETRY": "multiple", "OBV": "shares", "VPT": "shares", "MFI": "points",
                "PV_DIVERGENCE": "dimensionless",
            }.get(code, "ratio")
        assert coverage["OBV"]["definition"]["name"] == "obv"
        assert coverage["MFI"]["definition"]["name"] == "mfi_14d"
        assert coverage["RV_CORR"]["definition"]["name"] == "return_volume_change_correlation_20d"


def test_F14目录显示日内依赖频率和未接入的历史盘口(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors")
        assert response.status_code == 200
        rows = [row for row in response.json()["entries"] if row["category"]["code"] == "F14"]
        coverage = _专项口径(rows)
        assert set(coverage) == {
            "OVERNIGHT_RET", "INTRADAY_RET", "OPEN_GAP", "MORNING_RET", "AFTERNOON_RET",
            "TAIL_RET", "TAIL_VOLUME", "UPPER_SHADOW", "LOWER_SHADOW",
            "INTRADAY_RANGE", "REALIZED_VOL", "TRADE_IMBALANCE", "OFI", "BOOK_IMBALANCE",
            "LARGE_TRADE", "AUCTION_STRENGTH",
        }
        options = {item.name: item for item in gateway.describe_input_definitions().items}
        for asset, name in (
            ("equity_minute_bars", "tail_turnover_share_15m"),
            ("opening_auction_trades", "opening_auction_strength_20d"),
        ):
            assert asset in options[name].input_assets
            assert options[name].declaration_reason is None
        assert coverage["INTRADAY_RET"]["consolidated"][0]["previous_code"] == "BODY_RATIO"
        for code in ("OFI", "BOOK_IMBALANCE"):
            assert coverage[code]["definition"] is None
            assert coverage[code]["coverage"]["status"] == "missing_dependencies"
        for code, source in {
            "TAIL_VOLUME": "equity_minute_bars",
            "AUCTION_STRENGTH": "opening_auction_trades",
            "TRADE_IMBALANCE": "money_flows",
            "LARGE_TRADE": "money_flows",
            "INTRADAY_RANGE": "daily_prices",
        }.items():
            name = coverage[code]["definition"]["name"]
            response = client.get(f"/api/v1/quant/factors/{name}")
            assert response.status_code == 200
            detail = response.json()
            assert detail["coverage"]["status"] == "registered"
            dependencies = [dep for dep in detail["dependencies"] if source in dep["sources"]]
            assert dependencies
            assert {dep["frequency"] for dep in dependencies} == {
                "minute" if source == "equity_minute_bars" else "daily"
            }
            if source in {"equity_minute_bars", "opening_auction_trades"}:
                assert source in detail["factor"]["availability_reason"]
            unit = next(field["unit"] for field in detail["fields"] if field["name"] == name)
            assert unit == "ratio"


def test_F15目录显示资金持仓口径及卖空成交额度缺口(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors")
        assert response.status_code == 200
        rows = [row for row in response.json()["entries"] if row["category"]["code"] == "F15"]
        coverage = _专项口径(rows)
        assert set(coverage) == {
            "MARGIN_BALANCE", "MARGIN_CHANGE", "MARGIN_TRADE", "SHORT_BALANCE", "SHORT_TRADE",
            "INST_OWN", "INST_CHANGE", "FUND_OWN", "INST_CROWDING", "CONNECT_OWN", "CONNECT_CHANGE",
            "INSIDER_TRADE", "BLOCK_DISCOUNT", "HOLDER_DYNAMICS",
        }
        missing = coverage.pop("SHORT_TRADE")
        assert missing["definition"] is None
        assert missing["coverage"]["status"] == "missing_dependencies"
        assert "融券卖出量" in missing["coverage"]["note"]
        assert "2024-08-19" in coverage["CONNECT_OWN"]["coverage"]["note"]
        assert all(row["coverage"]["status"] == "registered" for row in coverage.values())
        options = {item.name: item for item in gateway.describe_input_definitions().items}
        cases = {
            "SHORT_BALANCE": {"margin_balances", "daily_indicators"},
            "INST_CHANGE": {"reported_institutional_holdings"},
            "FUND_OWN": {"reported_fund_holdings", "daily_indicators"},
            "CONNECT_OWN": {"stock_connect_holdings"},
            "BLOCK_DISCOUNT": {"block_trade_totals", "daily_prices"},
            "INSIDER_TRADE": {"shareholder_trade_disclosures", "daily_indicators"},
            "HOLDER_DYNAMICS": {"shareholder_counts"},
        }
        for code, sources in cases.items():
            name = coverage[code]["definition"]["name"]
            response = client.get(f"/api/v1/quant/factors/{name}")
            assert response.status_code == 200
            detail = response.json()
            actual = {source for dep in detail["dependencies"] for source in dep["sources"]}
            assert actual == sources
            assert options[name].declaration_reason is None
        assert coverage["HOLDER_DYNAMICS"]["definition"]["name"] == "announced_holder_contraction"


def test_F16目录保留事件编码和依赖缺口(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors")
        assert response.status_code == 200
        rows = [row for row in response.json()["entries"] if row["category"]["code"] == "F16"]
        coverage = _专项口径(rows)
        assert set(coverage) == {
            "LIMIT_UP_FREQ", "LIMIT_DOWN_FREQ", "LIMIT_STREAK", "FIRST_SEAL_TIME",
            "SEAL_DURATION", "LIMIT_BREAK_COUNT", "SEAL_RATIO", "DRAGON_EVENT", "DRAGON_NET",
            "NEWS_COUNT", "NEWS_ACCEL", "NEWS_SENTIMENT", "NEWS_NOVELTY", "EVENT_IMPORTANCE",
            "POLICY_RELEVANCE", "ANN_EVENT", "SOCIAL_ATTENTION", "EVENT_DECAY",
        }
        gaps = {"SEAL_DURATION", "NEWS_COUNT", "NEWS_ACCEL", "NEWS_SENTIMENT", "NEWS_NOVELTY",
                "POLICY_RELEVANCE"}
        assert {code for code, row in coverage.items() if row["definition"] is None} == gaps
        assert all(coverage[code]["coverage"]["status"] == "missing_dependencies" for code in gaps)
        registered = {
            code for code, row in coverage.items() if row["coverage"]["status"] == "registered"
        }
        assert registered == set(coverage) - gaps
        options = {item.name: item for item in gateway.describe_input_definitions().items}
        for code, assets, unit in (
            ("DRAGON_EVENT", {"dragon_list_disclosures"}, "boolean"),
            ("ANN_EVENT", {"announcement_day_observations"}, "category_mask"),
            ("LIMIT_UP_FREQ", {"daily_prices", "price_limits"}, "count"),
            ("SOCIAL_ATTENTION", {"stock_attention_observations"}, "ratio"),
        ):
            name = coverage[code]["definition"]["name"]
            response = client.get(f"/api/v1/quant/factors/{name}")
            assert response.status_code == 200
            detail = response.json()
            sources = {source for item in detail["dependencies"] for source in item["sources"]}
            assert sources == assets
            assert options[name].declaration_reason is None
            if code == "ANN_EVENT":
                assert "anns_d" in detail["factor"]["availability_reason"]
            field = next(field for field in detail["fields"] if field["name"] == name)
            assert field["unit"] == unit
        assert "待验证" in coverage["EVENT_IMPORTANCE"]["coverage"]["note"]


def test_F17目录展示市场行业题材和A股港股配对的标准依赖(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors")
        assert response.status_code == 200
        coverage = {
            row["coverage"]["code"]: row for row in response.json()["entries"]
            if row["category"]["code"] == "F17" and row["coverage"]["code"] in _专项口径代码()
        }
        assert set(coverage) == {
            "RS_MARKET", "RS_INDUSTRY", "RS_THEME", "IND_RET_RANK", "IND_VOL_RANK",
            "RESIDUAL_MOM", "RESIDUAL_REV", "MARKET_CORR", "INDUSTRY_CORR", "INDUSTRY_BETA",
            "LEADER_GAP", "LEADER_CORR", "LEAD_LAG", "PEER_VAL_GAP", "SUPPLY_CHAIN", "AH_PREMIUM",
        }
        assert coverage["SUPPLY_CHAIN"]["definition"] is None
        assert coverage["SUPPLY_CHAIN"]["coverage"]["status"] == "missing_dependencies"
        cases = {
            "RESIDUAL_MOM": {"daily_prices", "adjustment_factors", "industry_memberships",
                             "shenwan_industry_daily_returns", "index_prices"},
            "RS_THEME": {"daily_prices", "adjustment_factors", "concept_daily_memberships",
                         "concept_daily_returns"},
            "PEER_VAL_GAP": {"industry_memberships", "daily_indicators"},
            "AH_PREMIUM": {"ah_daily_comparisons"},
        }
        for code, expected in cases.items():
            row = coverage[code]
            assert row["coverage"]["status"] == "registered"
            name = row["definition"]["name"]
            response = client.get(f"/api/v1/quant/factors/{name}")
            assert response.status_code == 200
            detail = response.json()
            assert {asset for dep in detail["dependencies"] for asset in dep["sources"]} == expected


def test_F18目录展示十八个固定群组因子及标准成交分母(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors")
        assert response.status_code == 200
        entries = [row for row in response.json()["entries"] if row["category"]["code"] == "F18"]
        coverage = {row["coverage"]["code"]: row for row in entries}
        assert set(coverage) == {
            "GROUP_RET", "GROUP_SLOPE", "GROUP_RS", "GROUP_RANK", "BREADTH_UP", "ADV_DEC",
            "MA_BREADTH", "NEW_HIGH", "NEW_LOW", "MEDIAN_RET", "DISPERSION", "AVG_CORR",
            "EW_VW_SPREAD", "AMOUNT_SHARE", "AMOUNT_SHARE_CHG", "AMOUNT_SHARE_CHG_5D",
            "GROUP_HHI", "LIMIT_UP_RATIO",
            "GROUP_VALUATION",
        }
        assert all(row["coverage"]["status"] == "fixed_cross_section" for row in entries)
        detail = client.get("/api/v1/quant/factors/group_market_turnover_share")
        assert detail.status_code == 200
        values = detail.json()
        assert values["fields"][0]["unit"] == "ratio"
        assert set(values["parameters"]["eligible_group_types"]) == {
            "industry", "theme", "index", "custom",
        }
        assert {
            source for dep in values["dependencies"] for source in dep["sources"]
        } >= {"market_equity_turnover", "daily_prices", "suspensions", "trading_calendar"}
        variant = client.get("/api/v1/quant/factors/group_turnover_share_change_5d").json()
        assert variant["window_length"] == 6


def test_F19目录展示龙头和行业汇总口径以及产业扩散缺口(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        listing = client.get("/api/v1/quant/factors")
        assert listing.status_code == 200
        coverage = {
            row["coverage"]["code"]: row for row in listing.json()["entries"]
            if row["category"]["code"] == "F19" and row["coverage"]["code"] in _专项口径代码()
        }
        assert set(coverage) == {
            "LEADER_STRENGTH", "LEADER_PREMIUM", "LEADER_CONCENTRATION", "TOP_RETENTION",
            "LAGGARD_CATCHUP", "DIFFUSION", "DIFFUSION_20D", "SECTOR_RETENTION",
            "RANK_JUMP", "RANK_JUMP_20D", "ROTATION_SPEED", "ROTATION_CONSISTENCY",
            "SECTOR_RESONANCE", "SECTOR_DIFFUSION",
        }
        assert coverage["TOP_RETENTION"]["consolidated"][0]["previous_code"] == "LEADER_ROTATION"
        assert coverage["DIFFUSION_20D"]["consolidated"][0]["previous_code"] == "CONTRACTION_20D"
        assert coverage["SECTOR_DIFFUSION"]["definition"] is None
        assert coverage["SECTOR_DIFFUSION"]["coverage"]["status"] == "missing_dependencies"
        leader = client.get("/api/v1/quant/factors/group_leader_strength_1d").json()
        assert leader["parameters"]["leader_count"] == 5
        assert {
            asset for dependency in leader["dependencies"] for asset in dependency["sources"]
        } >= {"index_prices", "daily_prices", "adjustment_factors", "trading_calendar"}
        rotation = client.get("/api/v1/quant/factors/industry_rotation_speed_5d").json()
        assert rotation["parameters"]["output_scope"] == "industry_market"
        assert rotation["parameters"]["membership_sources"] == {"industry": "industry_memberships"}
        assert {key for key in rotation["parameters"]["eligible_group_types"]} == {"industry"}



def test_F20目录展示标准数据行业扩展包和产业数据缺口(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        listing = client.get("/api/v1/quant/factors")
        assert listing.status_code == 200
        coverage = {
            row["coverage"]["code"]: row for row in listing.json()["entries"]
            if row["category"]["code"] == "F20" and row["coverage"]["code"] in _专项口径代码()
        }
        assert set(coverage) == {
            "IND_REV_GROWTH", "IND_PROFIT_GROWTH", "IND_PROFIT_SCALED", "IND_EARN_BREADTH",
            "IND_REVISION", "IND_VAL_PCT", "IND_INVENTORY", "IND_INVENTORY_LEVEL",
            "IND_INVENTORY_ACCEL", "CAPACITY_UTIL", "PRODUCT_PRICE", "ORDER_GROWTH",
            "IND_CAPEX", "SUPPLY_DEMAND_GAP", "IND_POLICY", "PENETRATION",
            "PROSPERITY_DIFFUSION", "IND_CONTRACT_LIAB", "IND_RD_INTENSITY", "BANK_NII_GROWTH",
        }
        for code in (
            "CAPACITY_UTIL", "PRODUCT_PRICE", "ORDER_GROWTH",
            "SUPPLY_DEMAND_GAP", "IND_POLICY", "PENETRATION",
        ):
            assert coverage[code]["definition"] is None
            assert coverage[code]["coverage"]["status"] == "missing_dependencies"
            assert coverage[code]["coverage"]["note"]
        growth = client.get("/api/v1/quant/factors/industry_revenue_growth_yoy").json()
        assert growth["parameters"]["default_statement_use"] == "verified"
        assert set(growth["parameters"]["eligible_group_types"]) == {
            "industry", "theme", "index", "custom"
        }
        assert {source for dep in growth["dependencies"] for source in dep["sources"]} == {
            "financial_income_amounts", "trading_calendar",
            "industry_memberships", "concept_daily_memberships", "index_weight_snapshots",
        }
        bank = client.get("/api/v1/quant/factors/bank_net_interest_income_growth_yoy").json()
        assert bank["parameters"]["eligible_group_types"] == ["industry"]
        assert bank["parameters"]["industry_codes"] == ["801780.SI"]
        assert bank["parameters"]["industry_packs"][0]["行业"] == "银行"



def test_F21市场因子目录展示固定指数口径标准依赖及持仓覆盖缺口(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        listing = client.get("/api/v1/quant/factors")
        assert listing.status_code == 200
        coverage = {
            row["coverage"]["code"]: row for row in listing.json()["entries"]
            if row["category"]["code"] == "F21" and row["coverage"]["code"] in _专项口径代码()
        }
        assert {
            "MKT_TREND", "MKT_BREADTH", "MKT_EXTREME", "MKT_LIQUIDITY", "MKT_VOL",
            "MKT_DRAWDOWN", "RISK_DIFFUSION", "MKT_DISPERSION", "MKT_CORRELATION",
            "SIZE_SPREAD", "GROWTH_VALUE", "DIV_GROWTH_SPREAD", "VOL_SPREAD",
            "SENTIMENT_TEMP", "LIMIT_PREMIUM", "LEADER_FEEDBACK", "RISK_APPETITE", "MKT_CROWDING",
        } <= coverage.keys()
        assert coverage["MKT_CROWDING"]["definition"] is None
        assert coverage["MKT_CROWDING"]["coverage"]["status"] == "missing_dependencies"
        assert coverage["MKT_CROWDING_TURNOVER"]["definition"] is not None
        market = client.get("/api/v1/quant/factors/market_index_momentum_20d").json()
        assert market["parameters"]["entity_id"] == "__market__"
        assert market["parameters"]["benchmark"] == "000985.CSI"
        assert market["parameters"]["eligible_group_types"] == ["market"]
        assert market["factor"]["availability_reason"] is None
        assert {source for dep in market["dependencies"] for source in dep["sources"]} == {
            "index_prices", "trading_calendar",
        }
        assert all(dep["frequency"] == "daily" for dep in market["dependencies"])
        style = client.get("/api/v1/quant/factors/market_dividend_growth_spread_20d").json()
        assert style["parameters"]["style_indices"] == ["000922.CSI", "000918.CSI"]
        appetite = client.get("/api/v1/quant/factors/market_risk_appetite_score").json()
        assert appetite["fields"][0]["unit"] == "score"
        assert appetite["parameters"]["percentile_history"] == 60



def test_F22目录展示宏观发布证据开盘时点和海外行情缺口(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        listing = client.get("/api/v1/quant/factors")
        assert listing.status_code == 200
        coverage = {
            row["coverage"]["code"]: row for row in listing.json()["entries"]
            if row["category"]["code"] == "F22" and row["coverage"]["code"] in _专项口径代码()
        }
        assert {"GDP_YOY", "CREDIT_IMPULSE", "CROSS_MARKET_STOCK_BETA", "VIX",
                "EQUITY_BOND_YIELD_GAP", "GOLD_RETURN", "SHIBOR_7D"} <= coverage.keys()
        assert coverage["VIX"]["definition"]["availability_reason"] is None
        assert coverage["VIX"]["coverage"]["status"] == "fixed_cross_section"
        gdp = client.get("/api/v1/quant/factors/macro_cn_gdp_real_growth_yoy").json()
        assert gdp["parameters"]["decision_time"] == "09:30 Asia/Shanghai"
        assert {source for item in gdp["dependencies"] for source in item["sources"]} == {
            "macro_release_vintages", "trading_calendar",
        }
        nasdaq = client.get("/api/v1/quant/factors/macro_nasdaq_return_1d").json()
        assert nasdaq["parameters"]["series_ids"] == ["IXIC"]
        assert nasdaq["parameters"]["output_scope"] == "market"
        assert {source for item in nasdaq["dependencies"] for source in item["sources"]} == {
            "cross_market_observations", "trading_calendar",
        }
        stock = client.get("/api/v1/quant/factors/macro_spx_to_stock_beta_60d").json()
        assert stock["parameters"]["output_scope"] == "security"


def test_F23目录展示ETF因子来源及同步报价缺口(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        listing = client.get("/api/v1/quant/factors")
        assert listing.status_code == 200
        coverage = {
            row["coverage"]["code"]: row for row in listing.json()["entries"]
            if row["category"]["code"] == "F23" and row["coverage"]["code"] in _专项口径代码()
        }
        assert {
            "ETF_AUM", "ETF_SHARE_CHG", "ETF_FLOW", "ETF_FLOW_RATIO", "ETF_FLOW_ACCEL",
            "ETF_PREMIUM", "ETF_PREMIUM_Z", "TRACK_DIFF", "TRACK_ERROR", "ETF_EXPENSE",
            "ETF_HHI", "ETF_TOP10", "ETF_BREADTH", "ETF_QUALITY", "ETF_VALUE", "ETF_PEER_RS",
        } <= coverage.keys()
        assert coverage["ETF_PREMIUM_SSE"]["definition"] is None
        assert coverage["ETF_NON_EQUITY_HOLDINGS"]["coverage"]["status"] == "missing_dependencies"
        flow = client.get("/api/v1/quant/factors/etf_estimated_flow_1d").json()
        assert flow["parameters"]["universe"] == "etf"
        assert flow["fields"][0]["unit"] == "CNY"
        assert {name for dep in flow["dependencies"] for name in dep["sources"]} == {
            "fund_net_asset_values", "etf_daily_sizes", "fund_adjustment_factors",
            "etf_product_snapshots", "trading_calendar",
        }
        holdings = client.get("/api/v1/quant/factors/etf_equity_holdings_hhi").json()
        assert holdings["parameters"]["holding_lag_sessions"] == 1
        assert any(
            item["frequency"] == "quarterly" and "etf_equity_portfolio_snapshots" in item["sources"]
            for item in holdings["dependencies"]
        )
        iopv = client.get("/api/v1/quant/factors/etf_iopv_premium").json()
        assert iopv["parameters"]["exchange"] == "SZ"


def test回归斜率元数据复用固定定义并分别表达研究状态(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors/log_price_slope_20d")
        assert response.status_code == 200, response.text
        detail = response.json()
    metadata = detail["metadata"]
    assert metadata["factor_id"] == "security.momentum.log_price_slope"
    assert metadata["candidate_horizons"] == [3, 5, 10, 20]
    assert metadata["expected_direction"] == "conditional"
    assert metadata["research_status"] == "draft"
    assert metadata["input_missing_policies"] == ["propagate"]
    assert detail["hypothesis"]
    assert detail["coverage"]["status"] == "registered"


def test基础因子ID通过窗口查询固定计算口径(tmp_path):
    app = create_app()
    gateway = WealthQuantGateway(runtime_root=tmp_path / "read-only")
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    app.dependency_overrides[get_current_user] = lambda: object()
    with TestClient(app) as client:
        response = client.get("/api/v1/quant/factors/security.momentum.return?window=5d")
        assert response.status_code == 200, response.text
        detail = response.json()
        assert detail["metadata"]["factor_id"] == "security.momentum.return"
        assert detail["factor"]["name"] == "total_return_5d"
        invalid = client.get("/api/v1/quant/factors/security.momentum.return?window=99d")
        assert invalid.status_code == 422
        transformed = client.get(
            "/api/v1/quant/factors/security.size.market_cap?value_transform=log1p"
        )
        assert transformed.status_code == 200
        assert transformed.json()["factor"]["name"] == "total_market_value__log1p"
