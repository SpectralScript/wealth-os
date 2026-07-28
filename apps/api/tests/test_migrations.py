import os
import sqlite3
import subprocess
import sys
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1]


def run_alembic(database_path: Path, *arguments: str) -> None:
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database_path}"
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=API_ROOT,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr


def test_empty_database_upgrade_and_recent_migrations_round_trip(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "migration.sqlite"

    run_alembic(database_path, "upgrade", "head")
    run_alembic(database_path, "downgrade", "20260718_0021")
    run_alembic(database_path, "upgrade", "head")

    with sqlite3.connect(database_path) as connection:
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        research_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(research_runs)")
        }
        backtest_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(backtest_runs)")
        }
        research_foreign_keys = {
            row[3] for row in connection.execute("PRAGMA foreign_key_list(research_runs)")
        }
        backtest_foreign_keys = {
            row[3] for row in connection.execute("PRAGMA foreign_key_list(backtest_runs)")
        }
        instrument_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(instruments)")
        }
        market_columns = {row[1] for row in connection.execute("PRAGMA table_info(markets)")}
        identifier_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(instrument_identifiers)")
        }
        corporate_action_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(corporate_actions)")
        }
        linked_market_data_columns = {
            table_name: {row[1] for row in connection.execute(f"PRAGMA table_info({table_name})")}
            for table_name in ("daily_bars", "adjustment_factors", "finance_basic")
        }
        trading_identity_columns = {
            table_name: {row[1] for row in connection.execute(f"PRAGMA table_info({table_name})")}
            for table_name in ("order_plans", "orders", "trades", "positions")
        }
        rebalance_tables = {
            table_name
            for (table_name,) in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
            if table_name
            in {
                "rebalance_adjustments",
                "target_strategy_contributions",
                "target_portfolios",
                "target_positions",
                "rebalance_proposals",
                "rebalance_legs",
            }
        }
        execution_state_tables = {
            table_name
            for (table_name,) in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
            if table_name == "instrument_trading_statuses"
        }
        broker_execution_tables = {
            table_name
            for (table_name,) in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
            if table_name
            in {
                "broker_order_events",
                "broker_account_bindings",
                "reconciliation_issues",
                "reconciliation_runs",
            }
        }
        broker_account_binding_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(broker_account_bindings)")
        }
        reconciliation_run_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(reconciliation_runs)")
        }
        risk_snapshot_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(risk_snapshots)")
        }
        cash_movement_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(cash_movements)")
        }
        performance_daily_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(performance_daily)")
        }
        position_lot_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(position_lots)")
        }
        trade_lot_allocation_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(trade_lot_allocations)")
        }
        broker_credential_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(broker_credentials)")
        }
        policy_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(investment_policies)")
        }
        target_policy_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(target_portfolios)")
        }
        target_position_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(target_positions)")
        }
        classification_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(instrument_classifications)")
        }
        factor_exposure_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(factor_exposure_records)")
        }
        target_factor_exposure_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(target_position_factor_exposures)")
        }
        factor_model_release_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(factor_model_releases)")
        }
        proposal_policy_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(rebalance_proposals)")
        }
        rebalance_leg_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(rebalance_legs)")
        }
        risk_budget_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(risk_budgets)")
        }
        order_columns = {row[1] for row in connection.execute("PRAGMA table_info(orders)")}
        order_plan_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(order_plans)")
        }
        trade_columns = {row[1] for row in connection.execute("PRAGMA table_info(trades)")}
        broker_admission_tables = {
            table_name
            for (table_name,) in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
            if table_name
            in {
                "broker_shadow_observations",
                "broker_live_admissions",
            }
        }
        ledger_snapshot_columns = {
            table_name: {row[1] for row in connection.execute(f"PRAGMA table_info({table_name})")}
            for table_name in (
                "portfolio_ledger_snapshots",
                "account_ledger_snapshots",
                "position_ledger_snapshots",
                "position_lot_ledger_snapshots",
            )
        }
        fx_rate_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(fx_rate_records)")
        }
        fx_rate_ledger_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(fx_rate_ledger_snapshots)")
        }
        strategy_columns = {row[1] for row in connection.execute("PRAGMA table_info(strategies)")}
        strategy_indexes = {row[1] for row in connection.execute("PRAGMA index_list(strategies)")}
        strategy_promotion_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(strategy_version_promotions)")
        }
        strategy_version_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(strategy_versions)")
        }
        strategy_health_scan_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(strategy_health_scan_runs)")
        }
        strategy_health_check_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(strategy_health_checks)")
        }
        strategy_health_alert_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(strategy_health_alert_deliveries)")
        }
        gics_import_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(gics_classification_imports)")
        }
        etf_holding_snapshot_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(etf_holding_snapshots)")
        }
        etf_holding_component_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(etf_holding_components)")
        }
        fx_conversion_plan_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(fx_conversion_plans)")
        }
        fx_conversion_execution_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(fx_conversion_executions)")
        }
        fx_conversion_submission_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(fx_conversion_submissions)")
        }
        fx_conversion_broker_event_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(fx_conversion_broker_events)")
        }
        rebalance_fx_requirement_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(rebalance_fx_requirements)")
        }
        portfolio_optimization_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(portfolio_optimization_runs)")
        }
        corporate_action_ledger_columns = {
            table_name: {
                row[1]
                for row in connection.execute(
                    f"PRAGMA table_info({table_name})"
                )
            }
            for table_name in (
                "corporate_action_entitlements",
                "corporate_action_ledger_events",
                "corporate_action_lot_allocations",
                "corporate_action_broker_settlements",
            )
        }
        broker_statement_import_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(broker_statement_imports)")
        }
        broker_statement_entry_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(broker_statement_entries)")
        }
        instrument_lifecycle_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(instrument_lifecycle_event_applications)"
            )
        }
        source_document_archive_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(source_document_archives)")
        }
        source_document_extraction_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(source_document_extractions)")
        }
        canonical_partition_input_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(canonical_partition_inputs)")
        }
        data_job_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(data_jobs)")
        }

    assert revision == ("20260724_0092",)
    assert "pipeline_run_id" in data_job_columns
    assert {
        "id",
        "partition_id",
        "raw_object_id",
        "sequence",
    } <= canonical_partition_input_columns
    assert {
        "source_document_id",
        "evidence_record_id",
        "job_id",
        "status",
        "source_url",
        "storage_backend",
        "bucket",
        "object_key",
        "media_type",
        "size_bytes",
        "sha256",
        "fetched_at",
        "attempt_count",
        "next_attempt_at",
        "last_error",
    } <= source_document_archive_columns
    assert {
        "archive_id",
        "job_id",
        "parser_code",
        "parser_version",
        "status",
        "page_count",
        "char_count",
        "text_sha256",
        "text_content",
        "truncated",
        "requires_ocr",
        "extracted_at",
        "attempt_count",
        "next_attempt_at",
        "last_error",
    } <= source_document_extraction_columns
    assert "country_code" in market_columns
    assert "occurred_at" in cash_movement_columns
    assert {
        "user_id",
        "portfolio_id",
        "account_id",
        "corporate_action_id",
        "instrument_id",
        "record_date",
        "ex_date",
        "payable_date",
        "share_delivery_date",
        "execution_mode",
        "status",
        "quantity_basis",
        "gross_cash_amount",
        "estimated_tax_amount",
        "net_cash_amount",
        "share_quantity",
        "price_adjustment_policy",
        "input_hash",
        "evidence",
    } <= corporate_action_ledger_columns["corporate_action_entitlements"]
    assert {
        "entitlement_id",
        "event_type",
        "effective_date",
        "quantity_delta",
        "cash_delta",
        "input_hash",
        "evidence",
        "applied_at",
    } <= corporate_action_ledger_columns["corporate_action_ledger_events"]
    assert {
        "event_id",
        "position_lot_id",
        "quantity_delta",
        "before_original_quantity",
        "after_original_quantity",
        "before_remaining_quantity",
        "after_remaining_quantity",
        "before_unit_cost",
        "after_unit_cost",
        "cost_basis_released",
        "cash_proceeds",
        "realized_pnl",
        "evidence",
    } <= corporate_action_ledger_columns["corporate_action_lot_allocations"]
    assert {
        "entitlement_id",
        "statement_import_id",
        "statement_entry_id",
        "external_event_id",
        "actual_gross_cash",
        "actual_tax",
        "actual_cash_in_lieu",
        "actual_net_cash",
        "actual_share_quantity",
        "match_status",
        "review_status",
        "differences",
        "evidence",
    } <= corporate_action_ledger_columns["corporate_action_broker_settlements"]
    assert "corporate_action_count" in broker_statement_import_columns
    assert (
        "materialized_corporate_action_settlement_id"
        in broker_statement_entry_columns
    )
    assert {
        "corporate_action_id",
        "instrument_id",
        "event_type",
        "effective_date",
        "status",
        "input_hash",
        "attempt_count",
        "last_error",
        "evidence",
        "applied_at",
    } <= instrument_lifecycle_columns
    assert {
        "user_id",
        "portfolio_id",
        "source_target_portfolio_id",
        "risk_snapshot_id",
        "investment_policy_id",
        "risk_budget_id",
        "adopted_target_portfolio_id",
        "as_of",
        "objective",
        "model_version",
        "solver",
        "solver_status",
        "status",
        "decision_status",
        "review_version",
        "cash_target_weight",
        "max_turnover",
        "max_asset_weight",
        "l2_gamma",
        "account_ids",
        "constraints",
        "input_snapshot",
        "candidate_weights",
        "metrics",
        "diagnostics",
        "input_hash",
        "idempotency_key",
        "decision_reason",
        "decided_at",
    } <= portfolio_optimization_columns
    assert "owner_user_id" in strategy_columns
    assert "uq_strategies_builtin_code" in strategy_indexes
    assert {
        "owner_user_id",
        "strategy_version_id",
        "exploration_research_run_id",
        "validation_research_run_id",
        "validation_review_version",
        "status",
        "policy_version",
        "code_hash",
        "evidence",
        "promoted_at",
        "promoted_by_user_id",
        "revoked_at",
        "revocation_reason",
    } <= strategy_promotion_columns
    assert {
        "lifecycle_status",
        "lifecycle_version",
        "lifecycle_reason",
        "lifecycle_updated_at",
        "lifecycle_updated_by_user_id",
        "health_status",
        "health_policy_version",
        "health_findings",
        "health_checked_at",
    } <= strategy_version_columns
    assert {
        "policy_version",
        "scheduled_for",
        "status",
        "scanned_count",
        "healthy_count",
        "attention_count",
        "blocked_count",
        "auto_paused_count",
        "started_at",
        "finished_at",
        "error_message",
    } <= strategy_health_scan_columns
    assert {
        "scan_run_id",
        "owner_user_id",
        "strategy_version_id",
        "policy_version",
        "trigger",
        "status",
        "findings",
        "lifecycle_status_before",
        "lifecycle_status_after",
        "lifecycle_version",
        "auto_action",
        "checked_on",
        "checked_at",
    } <= strategy_health_check_columns
    assert {
        "scan_run_id",
        "event_type",
        "status",
        "consecutive_failure_count",
        "failure_threshold",
        "payload",
        "payload_hash",
        "endpoint_fingerprint",
        "attempt_count",
        "max_attempts",
        "next_attempt_at",
        "last_attempt_at",
        "delivered_at",
        "response_status",
        "error_message",
    } <= strategy_health_alert_columns
    assert {
        "imported_by_user_id",
        "provider_code",
        "source_package",
        "scheme_version",
        "source_reference",
        "source_file_name",
        "file_hash",
        "as_of",
        "delivery_at",
        "status",
        "row_count",
        "resolved_instrument_count",
        "inserted_record_count",
        "reused_record_count",
        "findings",
        "created_at",
    } <= gics_import_columns
    assert {
        "imported_by_user_id",
        "etf_instrument_id",
        "provider_code",
        "source_type",
        "source_reference",
        "source_document_id",
        "source_file_name",
        "file_hash",
        "as_of",
        "published_at",
        "status",
        "row_count",
        "resolved_component_count",
        "total_weight",
        "resolved_weight_coverage",
        "lookthrough_eligible",
        "findings",
        "created_at",
    } <= etf_holding_snapshot_columns
    assert {
        "snapshot_id",
        "instrument_id",
        "row_number",
        "component_type",
        "identifier_type",
        "identifier_value",
        "holding_name",
        "quantity",
        "weight",
        "market_value",
        "currency",
        "source_record_id",
        "cash_substitution_flag",
        "creation_cash_amount",
        "redemption_cash_amount",
        "source_hash",
        "created_at",
    } <= etf_holding_component_columns
    assert {
        "user_id",
        "portfolio_id",
        "source_account_id",
        "destination_account_id",
        "source_currency",
        "destination_currency",
        "sell_amount",
        "reference_rate",
        "spread_bps",
        "estimated_execution_rate",
        "fee_amount",
        "estimated_source_debit",
        "estimated_destination_credit",
        "fx_rate_record_id",
        "pricing_date",
        "quote_expires_at",
        "cost_policy_version",
        "execution_mode",
        "rate_evidence",
        "status",
        "review_version",
        "idempotency_key",
        "input_hash",
        "rebalance_proposal_id",
        "rebalance_fx_requirement_id",
    } <= fx_conversion_plan_columns
    assert {
        "plan_id",
        "user_id",
        "settlement_date",
        "execution_mode",
        "sell_amount",
        "execution_rate",
        "fee_amount",
        "source_debit",
        "destination_credit",
        "source_cash_movement_id",
        "destination_cash_movement_id",
        "idempotency_key",
        "settlement_evidence",
    } <= fx_conversion_execution_columns
    assert {
        "plan_id",
        "user_id",
        "connection_id",
        "source_binding_id",
        "destination_binding_id",
        "external_account_id",
        "broker_type",
        "environment",
        "client_order_id",
        "idempotency_key",
        "request_hash",
        "request_payload",
        "reserved_source_cash",
        "reservation_status",
        "status",
        "broker_order_id",
        "broker_status",
        "confirmation_id",
        "confirmation_message",
        "baseline_ledger",
        "latest_ledger",
        "execution_evidence",
        "broker_response",
        "error",
        "submitted_at",
        "confirmed_at",
        "last_checked_at",
        "settled_at",
        "reservation_released_at",
    } <= fx_conversion_submission_columns
    assert {
        "submission_id",
        "user_id",
        "source_event_id",
        "event_type",
        "payload_hash",
        "evidence",
        "occurred_at",
        "received_at",
        "applied_at",
    } <= fx_conversion_broker_event_columns
    assert {
        "proposal_id",
        "source_account_id",
        "destination_account_id",
        "source_currency",
        "destination_currency",
        "required_destination_amount",
        "estimated_source_sell_amount",
        "reference_rate",
        "fx_rate_record_id",
        "status",
        "fx_conversion_plan_id",
        "evidence",
    } <= rebalance_fx_requirement_columns
    assert "base_currency" in proposal_policy_columns
    assert {
        "review_version",
        "review_note",
        "reviewed_at",
        "reviewed_by_user_id",
        "quality_status",
        "quality_findings",
        "quality_policy_version",
        "quality_policy_snapshot",
        "dataset_snapshot_id",
        "dataset_release_id",
        "dataset_read_mode",
        "dataset_query_summary",
    } <= research_columns
    assert {"dataset_snapshot_id", "dataset_release_id"} <= research_foreign_keys
    assert "owner_user_id" in backtest_columns
    assert {"listed_on", "delisted_on"} <= instrument_columns
    assert {
        "instrument_id",
        "identifier_type",
        "value",
        "valid_from",
        "valid_to",
        "known_at",
        "ingested_at",
    } <= identifier_columns
    assert {
        "instrument_id",
        "action_type",
        "source_hash",
        "effective_at",
        "known_at",
        "ingested_at",
        "terms",
    } <= corporate_action_columns
    assert all("instrument_id" in columns for columns in linked_market_data_columns.values())
    assert all("instrument_id" in columns for columns in trading_identity_columns.values())
    assert rebalance_tables == {
        "rebalance_adjustments",
        "target_strategy_contributions",
        "target_portfolios",
        "target_positions",
        "rebalance_proposals",
        "rebalance_legs",
    }
    assert {
        "allowed_markets",
        "min_cash_weight",
        "max_cash_weight",
        "max_position_weight",
        "max_turnover",
        "min_trade_weight",
        "transaction_costs",
        "benchmark_instrument_id",
        "benchmark_market",
        "benchmark_symbol",
    } <= policy_columns
    assert {
        "snapshot_date",
        "input_hash",
        "generation",
        "account_count",
        "position_count",
        "lot_count",
        "fx_rate_count",
        "data_lineage",
    } <= ledger_snapshot_columns["portfolio_ledger_snapshots"]
    assert {
        "ledger_snapshot_id",
        "source_account_id",
        "cash_balance",
        "available_cash",
        "fx_rate",
        "previous_fx_rate",
        "fx_rate_record_id",
        "previous_fx_rate_record_id",
        "cash_balance_base",
        "available_cash_base",
        "source_updated_at",
    } <= ledger_snapshot_columns["account_ledger_snapshots"]
    assert {
        "ledger_snapshot_id",
        "account_snapshot_id",
        "source_position_id",
        "instrument_id",
        "quantity",
        "average_cost",
        "currency",
        "fx_rate",
        "previous_fx_rate",
        "fx_rate_record_id",
        "previous_fx_rate_record_id",
        "market_value_base",
    } <= ledger_snapshot_columns["position_ledger_snapshots"]
    assert {
        "ledger_snapshot_id",
        "account_snapshot_id",
        "source_position_lot_id",
        "instrument_id",
        "remaining_quantity",
        "remaining_cost_basis",
        "source_type",
    } <= ledger_snapshot_columns["position_lot_ledger_snapshots"]
    assert {
        "provider_id",
        "base_currency",
        "quote_currency",
        "rate_date",
        "rate",
        "source_reference",
        "source_hash",
        "known_at",
        "ingested_at",
    } <= fx_rate_columns
    assert {
        "ledger_snapshot_id",
        "currency",
        "base_currency",
        "current_rate",
        "previous_rate",
        "current_record_id",
        "previous_record_id",
        "current_rate_date",
        "previous_rate_date",
        "conversion_method",
    } <= fx_rate_ledger_columns
    assert "investment_policy_id" in target_policy_columns
    assert "risk_budget_id" in target_policy_columns
    assert {
        "currency",
        "industry",
        "industry_classification_scheme",
        "industry_classification_record_id",
        "industry_exposures",
        "industry_lookthrough",
    } <= target_position_columns
    assert {
        "instrument_id",
        "scheme",
        "level",
        "code",
        "name",
        "provider_code",
        "scheme_version",
        "source_reference",
        "source_record_id",
        "source_hash",
        "valid_from",
        "valid_to",
        "known_at",
        "ingested_at",
    } <= classification_columns
    assert {
        "provider_id",
        "instrument_id",
        "factor_code",
        "model_code",
        "as_of",
        "exposure",
        "observation_count",
        "source_hash",
        "known_at",
        "ingested_at",
        "data_lineage",
        "factor_model_release_id",
    } <= factor_exposure_columns
    assert {
        "owner_user_id",
        "research_run_id",
        "artifact_id",
        "model_code",
        "name",
        "version",
        "status",
        "as_of",
        "known_at",
        "normalization",
        "factor_definitions",
        "history_start",
        "exposure_date_count",
        "universe_size",
        "factor_risk_status",
        "factor_return_model_version",
        "factor_covariance_model_version",
        "factor_return_observation_count",
        "factor_returns",
        "annualized_expected_returns",
        "annualized_factor_volatility",
        "factor_covariance",
        "factor_correlation",
        "regression_weight_scheme",
        "categorical_control_statuses",
        "categorical_control_schemes",
        "industry_control_status",
        "industry_classification_scheme",
        "specific_risk_model_version",
        "specific_risk_status",
        "annualized_specific_volatility",
        "specific_risk_observation_counts",
        "factor_risk_findings",
        "source_hash",
        "published_at",
    } <= factor_model_release_columns
    assert {
        "factor_categorical_control_statuses",
        "factor_categorical_control_schemes",
    } <= risk_snapshot_columns
    assert {
        "target_position_id",
        "factor_exposure_record_id",
        "factor_code",
        "model_code",
        "exposure",
    } <= target_factor_exposure_columns
    assert "investment_policy_id" in proposal_policy_columns
    assert {
        "risk_budget_id",
        "current_stress_loss",
        "target_stress_loss",
        "max_position_stress_contribution",
    } <= proposal_policy_columns
    assert {"rejection_reason", "rejected_at"} <= proposal_policy_columns
    assert {
        "estimated_fee_amount",
        "estimated_slippage_amount",
        "estimated_net_cash_change",
        "account_ids",
        "dataset_snapshot_id",
        "dataset_release_id",
        "dataset_read_mode",
        "dataset_query_summary",
        "market_state_dataset_refs",
    } <= proposal_policy_columns
    assert {
        "estimated_execution_price",
        "estimated_fee",
        "estimated_fee_breakdown",
        "estimated_slippage",
        "estimated_net_cash_effect",
        "execution_constraints",
        "recommended_quantity",
        "recommendation_status",
        "recommendation_reason",
        "account_id",
        "currency",
        "fx_rate",
    } <= rebalance_leg_columns
    assert {
        "enforce_covariance_risk",
        "max_annualized_volatility",
        "max_daily_var_ratio",
        "max_concentration_hhi",
        "enforce_exposure_limits",
        "max_industry_weight",
        "max_currency_weight",
        "industry_classification_scheme",
        "enforce_factor_limits",
        "factor_model_code",
        "factor_exposure_max_age_days",
        "factor_limits",
        "enforce_liquidity",
        "liquidity_lookback_days",
        "max_daily_participation",
        "max_position_exit_days",
        "max_portfolio_stress_loss",
        "max_position_stress_contribution",
        "market_shocks",
    } <= risk_budget_columns
    assert {
        "reserved_cash",
        "reserved_quantity",
        "reservation_status",
        "reserved_at",
        "reservation_released_at",
        "filled_quantity",
        "remaining_quantity",
        "average_fill_price",
        "submission_market_snapshot",
        "submission_checked_at",
        "environment",
        "broker_order_id",
        "broker_status",
        "broker_last_event_at",
        "cancel_requested_at",
        "cancel_request_reason",
        "broker_cancel_request_id",
    } <= order_columns
    assert execution_state_tables == {"instrument_trading_statuses"}
    assert broker_execution_tables == {
        "broker_account_bindings",
        "broker_order_events",
        "reconciliation_issues",
        "reconciliation_runs",
    }
    assert broker_admission_tables == {
        "broker_shadow_observations",
        "broker_live_admissions",
    }
    assert {
        "connection_id",
        "portfolio_id",
        "account_id",
        "external_account_id",
        "status",
        "reconciliation_interval_minutes",
        "snapshot_max_age_minutes",
        "latest_snapshot",
        "snapshot_as_of",
        "snapshot_received_at",
        "last_reconciled_at",
        "next_reconcile_at",
        "last_reconciliation_run_id",
        "last_error",
    } <= broker_account_binding_columns
    assert "binding_id" in reconciliation_run_columns
    assert {
        "portfolio_id",
        "target_portfolio_id",
        "as_of",
        "window_start",
        "window_end",
        "lookback_days",
        "minimum_observations",
        "observation_count",
        "model_version",
        "status",
        "input_hash",
        "dataset_snapshot_id",
        "dataset_release_id",
        "dataset_read_mode",
        "dataset_query_summary",
        "total_equity",
        "annualized_volatility",
        "daily_var_95",
        "daily_expected_shortfall_95",
        "concentration_hhi",
        "factor_model_release_id",
        "factor_model_code",
        "factor_risk_status",
        "factor_regression_weight_scheme",
        "factor_industry_control_status",
        "factor_industry_classification_scheme",
        "factor_return_observation_count",
        "factor_annualized_volatility",
        "factor_reference_annualized_volatility",
        "factor_explained_variance_ratio",
        "specific_risk_model_version",
        "specific_risk_status",
        "specific_annualized_volatility",
        "modeled_annualized_volatility",
        "modeled_explained_variance_ratio",
        "portfolio_factor_exposures",
        "factor_contributions",
        "specific_contributions",
        "factor_covariance",
        "factor_correlation",
        "holdings",
        "contributions",
        "covariance",
        "correlation",
        "historical_tail_risk",
        "forward_scenario_risk",
        "findings",
        "data_lineage",
    } <= risk_snapshot_columns
    assert {
        "status",
        "model_version",
        "input_hash",
        "dataset_snapshot_id",
        "dataset_release_id",
        "dataset_read_mode",
        "dataset_query_summary",
        "generation",
        "data_lineage",
        "updated_at",
    } <= performance_daily_columns
    assert {
        "portfolio_id",
        "account_id",
        "instrument_id",
        "opened_by_trade_id",
        "source_type",
        "source_id",
        "strategy_id",
        "strategy_version_id",
        "strategy_run_id",
        "original_quantity",
        "remaining_quantity",
        "unit_cost",
        "original_cost_basis",
        "remaining_cost_basis",
        "currency",
        "status",
        "provenance",
    } <= position_lot_columns
    assert {
        "trade_id",
        "position_lot_id",
        "allocation_type",
        "quantity",
        "cost_basis",
        "proceeds",
        "fee",
        "realized_pnl",
        "provenance",
    } <= trade_lot_allocation_columns
    assert {
        "encrypted_secret_ref",
        "encryption_version",
        "key_version",
        "secret_version",
        "rotated_at",
        "rewrapped_at",
        "last_used_at",
    } <= broker_credential_columns
    assert {
        "cost_model_version",
        "cost_profile",
        "estimated_execution_price",
        "estimated_gross_amount",
        "estimated_commission",
        "estimated_tax",
        "estimated_fee",
        "estimated_fee_breakdown",
        "estimated_slippage",
        "estimated_net_cash_effect",
        "ownership_allocation",
        "planned_account_id",
        "dataset_snapshot_id",
        "dataset_release_id",
        "dataset_read_mode",
        "dataset_query_summary",
        "market_state_dataset_refs",
    } <= order_plan_columns
    assert {
        "reference_price",
        "gross_amount",
        "commission",
        "tax",
        "fee_breakdown",
        "slippage",
        "net_cash_effect",
        "cost_model_version",
    } <= trade_columns
    assert {
        "source_hash",
        "known_at",
        "ingested_at",
    } <= linked_market_data_columns["adjustment_factors"]
    assert "reviewed_by_user_id" in research_foreign_keys
    assert "owner_user_id" in backtest_foreign_keys
