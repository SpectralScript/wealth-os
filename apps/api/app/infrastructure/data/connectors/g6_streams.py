"""G6 受控交付 StreamDefinition；字段与资产侧通过契约测试对账。"""

from __future__ import annotations

from app.domain.data import (
    CapabilityCode,
    ConnectorCode,
    ConnectorImplementationRef,
    SourceConnector,
    StreamDefinition,
    StreamKey,
)
from app.infrastructure.data.connectors.controlled_json import (
    ControlledJsonStreamSpec,
    controlled_json_connector_definition,
    controlled_json_stream_definition,
)

CN_A_MARKET_CALENDAR_STREAM_SPEC = ControlledJsonStreamSpec(
    connector_code=ConnectorCode("cn_market_calendar_registry"),
    connector_revision=1,
    connector_version="1.0.0",
    implementation_ref=ConnectorImplementationRef("cn_market_calendar_delivery_connector"),
    stream_id="38000000-0000-5000-8000-000000000001",
    stream_key=StreamKey("market_sessions"),
    stream_revision=1,
    capability_code=CapabilityCode("market_calendar_session_rule"),
    fields=(
        "market",
        "session_date",
        "session_type",
        "opens_at",
        "closes_at",
        "settlement_date",
        "rule_code",
        "rule_value",
        "rule_effective_from",
        "rule_effective_to",
        "known_at",
    ),
    max_delivery_bytes=16 * 1024 * 1024,
    license_purposes=("research", "backtest", "risk", "performance", "trading"),
)


def _spec(
    *,
    number: int,
    connector: str,
    stream: str,
    capability: str,
    fields: tuple[str, ...],
    allow_empty: bool = False,
) -> ControlledJsonStreamSpec:
    return ControlledJsonStreamSpec(
        connector_code=ConnectorCode(connector),
        connector_revision=1,
        connector_version="1.0.0",
        implementation_ref=ConnectorImplementationRef(f"{connector}_delivery_connector"),
        stream_id=f"6{number:02d}00000-0000-5000-8000-000000000001",
        stream_key=StreamKey(stream),
        stream_revision=1,
        capability_code=CapabilityCode(capability),
        fields=fields,
        max_delivery_bytes=64 * 1024 * 1024,
        license_purposes=("research", "backtest", "risk", "performance", "trading"),
        allow_empty=allow_empty,
    )


G6_EXTENDED_STREAM_SPECS: tuple[ControlledJsonStreamSpec, ...] = (
    _spec(
        number=39,
        connector="cn_trading_status_registry",
        stream="trading_status",
        capability="instrument_trading_status",
        fields=("instrument_id", "session_date", "status", "reason", "known_at"),
    ),
    _spec(
        number=40,
        connector="cn_adjustment_factor_registry",
        stream="adjustment_factors",
        capability="price_adjustment_factor",
        fields=(
            "instrument_id",
            "effective_date",
            "raw_factor",
            "qfq_factor",
            "hfq_factor",
            "known_at",
        ),
    ),
    _spec(
        number=41,
        connector="cn_corporate_action_registry",
        stream="corporate_actions",
        capability="corporate_action_event",
        fields=(
            "action_id",
            "instrument_id",
            "event_type",
            "ex_date",
            "record_date",
            "pay_date",
            "cash_amount",
            "ratio",
            "known_at",
        ),
        allow_empty=True,
    ),
    *tuple(
        _spec(
            number=number,
            connector="cn_financial_statement_registry",
            stream=stream,
            capability=f"financial_statement_{stream}",
            fields=(
                "instrument_id",
                "period_end",
                "statement_type",
                "line_item",
                "value",
                "currency",
                "published_at",
                "known_at",
            ),
        )
        for number, stream in (
            (47, "income_statement"),
            (48, "balance_sheet"),
            (49, "cash_flow_statement"),
        )
    ),
    _spec(
        number=43,
        connector="fx_rate_registry",
        stream="fx_rates",
        capability="fx_rate",
        fields=(
            "currency_pair",
            "base_currency",
            "quote_currency",
            "rate",
            "rate_at",
            "known_at",
        ),
    ),
    _spec(
        number=50,
        connector="interest_rate_registry",
        stream="interest_rates",
        capability="interest_rate_curve",
        fields=(
            "curve_code",
            "currency",
            "tenor",
            "rate",
            "rate_at",
            "day_count",
            "known_at",
        ),
    ),
    _spec(
        number=44,
        connector="licensed_gics_file_registry",
        stream="gics_classifications",
        capability="licensed_gics_classification",
        fields=(
            "instrument_id",
            "gics_code",
            "classification_level",
            "classification_name",
            "valid_from",
            "valid_to",
            "file_hash",
            "license_ref",
            "known_at",
        ),
    ),
    _spec(
        number=45,
        connector="etf_holding_registry",
        stream="etf_holdings",
        capability="etf_holding_snapshot",
        fields=(
            "etf_instrument_id",
            "component_instrument_id",
            "disclosure_date",
            "weight",
            "quantity",
            "market_value",
            "currency",
            "known_at",
        ),
    ),
    _spec(
        number=46,
        connector="trusted_document_registry",
        stream="documents",
        capability="document_event_archive",
        fields=(
            "document_id",
            "instrument_id",
            "event_type",
            "title",
            "source_url",
            "archive_hash",
            "body_access",
            "occurred_at",
            "published_at",
            "known_at",
        ),
    ),
)

G6_EXTENDED_STREAM_SPECS_BY_KEY = {spec.stream_key.value: spec for spec in G6_EXTENDED_STREAM_SPECS}


def g6_extended_connector_definitions() -> tuple[SourceConnector, ...]:
    grouped: dict[ConnectorCode, list[ControlledJsonStreamSpec]] = {}
    for spec in G6_EXTENDED_STREAM_SPECS:
        grouped.setdefault(spec.connector_code, []).append(spec)
    definitions: list[SourceConnector] = []
    for specs in grouped.values():
        base = controlled_json_connector_definition(specs[0])
        definitions.append(
            SourceConnector(
                code=base.code,
                revision=base.revision,
                implementation_ref=base.implementation_ref,
                connector_version=base.connector_version,
                capability_schema={
                    "$schema": "https://json-schema.org/draft/2020-12/schema",
                    "type": "object",
                    "properties": {
                        spec.capability_code.value: {
                            "type": "object",
                            "properties": {},
                            "additionalProperties": False,
                        }
                        for spec in specs
                    },
                    "additionalProperties": False,
                },
                config_schema=base.config_schema,
                credential_schema=base.credential_schema,
                status=base.status,
            )
        )
    return tuple(definitions)


def g6_extended_stream_definitions() -> tuple[StreamDefinition, ...]:
    return tuple(controlled_json_stream_definition(spec) for spec in G6_EXTENDED_STREAM_SPECS)


def cn_a_market_calendar_connector_definition() -> SourceConnector:
    return controlled_json_connector_definition(CN_A_MARKET_CALENDAR_STREAM_SPEC)


def cn_a_market_calendar_stream_definition() -> StreamDefinition:
    return controlled_json_stream_definition(CN_A_MARKET_CALENDAR_STREAM_SPEC)
