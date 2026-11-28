// 此文件由后端 OpenAPI 自动生成，请勿手工编辑。
// 在 apps/api 目录运行：uv run python -m app.openapi_typescript --write

export type OpenApiSchemas = {
  "AdjustmentAlternative": {
    constraints: Array<OpenApiSchemas["AdjustmentConstraint"]>;
    failure_hash?: string | null;
    native?: OpenApiSchemas["AdjustmentNative"] | null;
    reason?: string | null;
    reason_code?: string | null;
    request_hash: string;
    scenario: "minimum_variance" | "limited_turnover";
  };
  "AdjustmentConstraint": {
    code: string;
    label: string;
    maximum: number | null;
    minimum: number | null;
    passed: boolean;
    value: number;
  };
  "AdjustmentEvidence": {
    baseline_volatility: number;
    checkpoint_id: string;
    exposures: Array<OpenApiSchemas["RiskExposure"]>;
    limits: OpenApiSchemas["RiskLimits-Output"];
    risk_exception_expires_at: string | null;
    risk_exception_id: string | null;
    risk_id: string;
    risk_result_hash: string;
    risk_run_id: string;
    risk_run_input_hash: string;
    total_equity: string;
    valuation_hash: string;
    valuation_id: string;
    valued_at: string;
  };
  "AdjustmentNative": {
    annualized_volatility: number;
    cost_hash: string;
    estimated_cost: string;
    objective_value: number;
    optimization_hash: string;
    optimizer: string;
    traded_notional: string;
    turnover: number;
    weights: Record<string, number>;
  };
  "AdjustmentPolicy-Input": {
    cash_ceiling: number | string;
    limited_turnover_ceiling: number | string;
    linear_cost_bps: number | string;
    turnover_ceiling: number | string;
  };
  "AdjustmentPolicy-Output": {
    cash_ceiling: string;
    limited_turnover_ceiling: string;
    linear_cost_bps: string;
    turnover_ceiling: string;
  };
  "AdjustmentProposalCreate": {
    account_id: string;
    policy: OpenApiSchemas["AdjustmentPolicy-Input"];
    portfolio_id: string;
    risk_id: string;
    risk_result_hash: string;
  };
  "AdjustmentProposalList": {
    items: Array<OpenApiSchemas["AdjustmentProposalSummary"]>;
    next_cursor?: string | null;
  };
  "AdjustmentProposalRead": {
    created_at: string;
    eligibility: "current" | "risk_unavailable" | "exception_inactive";
    evidence: OpenApiSchemas["AdjustmentEvidence"];
    id: string;
    input_hash: string;
    policy: OpenApiSchemas["AdjustmentPolicy-Output"];
    result?: OpenApiSchemas["AdjustmentResult"] | null;
    result_hash?: string | null;
    risk_id: string;
    run_id: string;
    run_status: OpenApiSchemas["ProgramRunStatus"];
    source_identity: string;
    valuation_id: string;
    volatility_blocked: Array<"minimum_variance" | "limited_turnover">;
  };
  "AdjustmentProposalSummary": {
    created_at: string;
    id: string;
    risk_id: string;
    run_id: string;
    valuation_id: string;
  };
  "AdjustmentResult": {
    alternatives: Array<OpenApiSchemas["AdjustmentAlternative"]>;
    contract?: "wealth-os.adjustment-result/v1";
    input_hash: string;
  };
  "ApiErrorDetailRead": {
    category: string;
    code: string;
    diagnostics?: Record<string, unknown>;
    message: string;
    request_id?: string | null;
    retryable: boolean;
    suggestion: string;
    title: string;
  };
  "ArtifactReferenceRead": {
    artifact_id: string;
    content_hash: string;
    created_at: string;
    kind: string;
    media_type: string;
    size_bytes: number;
    uri: string;
    verified: boolean;
  };
  "AutomationAvailability": {
    enabled: boolean;
    revision: number;
  };
  "AutomationBudget": {
    memory_mb: number;
    wall_seconds: number;
  };
  "AutomationCalculationRequest": {
    plan_id: string;
    profile_id: string;
    revision: number;
    snapshot_hash: string;
    strategy_plan: OpenApiSchemas["StrategyExecutionPlan"];
  };
  "AutomationNotice": {
    id: string;
    kind: "data_stale" | "input_not_ready" | "missed" | "consecutive_failures" | "result_unavailable";
    message: string;
    occurred_at: string;
    occurrence_id: string;
    reason_code: string;
    run_id?: string | null;
    scheduled_date: string;
  };
  "AutomationNotices": {
    items: Array<OpenApiSchemas["AutomationNotice"]>;
    latest_timing?: OpenApiSchemas["AutomationTiming"] | null;
  };
  "AutomationOccurrencePage": {
    items: Array<OpenApiSchemas["AutomationOccurrenceRead"]>;
    next_before: string | null;
  };
  "AutomationOccurrenceRead": {
    calendar_query_hash: string | null;
    deadline_at: string;
    execution_revision: number | null;
    id: string;
    message: string;
    missed_at: string | null;
    missed_outcome: string | null;
    mode: "scheduled" | "backfill" | null;
    observed_at: string;
    outcome: string;
    phase: "waiting" | "skipped" | "missed" | "submitted";
    plan_revision: number;
    run_id: string | null;
    scheduled_at: string;
    scheduled_date: string;
    submitted_at: string | null;
  };
  "AutomationPlanPage": {
    items: Array<OpenApiSchemas["AutomationPlanRead"]>;
    next_cursor: string | null;
  };
  "AutomationPlanRead": {
    application_hash: string;
    created_at: string;
    enabled: boolean;
    id: string;
    revision: number;
    spec: OpenApiSchemas["AutomationPlanSpec"];
    spec_hash: string;
    strategy_version_id: string;
  };
  "AutomationPlanSpec": {
    application_id: string;
    budget: OpenApiSchemas["AutomationBudget"];
    calendar_id: "sse_a_share" | "szse_a_share";
    calendar_reference_id: string;
    calendar_version_id: string;
    deadline: string;
    frequency: "trading_daily" | "weekly";
    input_policy?: "fixed_require_previous_session";
    name: string;
    profile_id: string;
    scheduled_time: string;
    timezone?: "Asia/Shanghai";
    weekday?: number | null;
  };
  "AutomationPreview": {
    at: string;
    calendar_query_hash?: string | null;
    deadline_at: string;
    message: string;
    outcome: "disabled" | "off_schedule" | "before_window" | "deadline_passed" | "calendar_unavailable" | "market_closed" | "environment_unavailable" | "data_stale" | "input_not_ready" | "ready";
    request?: OpenApiSchemas["AutomationCalculationRequest"] | null;
    scheduled_at: string;
  };
  "AutomationPreviewRequest": {
    at: string;
  };
  "AutomationTiming": {
    execution_ms: number;
    mode: "scheduled" | "backfill";
    queue_ms: number;
    run_id: string;
    scheduled_date: string;
    trigger_delay_ms: number;
  };
  "BacktestDrawdownEpisode": {
    peak_date: string | null;
    recovery_date: string | null;
    trough_date: string;
  };
  "BacktestExecutionEvidence": {
    cancelled_remainder_quantity?: number | null;
    cash_affordable_quantity?: number | null;
    cash_after: string;
    cash_before: string;
    eligible_quantity: number;
    event_hash: string;
    execution_scenario_hash?: string | null;
    fee_lines?: Array<OpenApiSchemas["BacktestFeeLine"]> | null;
    gross_amount: string | null;
    intended_execute_on?: string | null;
    minimum_order_quantity?: number | null;
    order_quantity_step?: number | null;
    position_after: number;
    position_before: number;
    resolved_policy_hash?: string | null;
    rule_book_hash?: string | null;
    rule_hash?: string | null;
    sellable_quantity?: number | null;
    sequence: number;
    slippage_bps?: string | null;
    volume_cap_quantity?: number | null;
  };
  "BacktestFeeLine": {
    amount: string;
    category: string;
    fee_code: string;
    fee_hash: string;
  };
  "BacktestFillRow": {
    asset_id: string;
    commission: string;
    evidence: OpenApiSchemas["BacktestExecutionEvidence"] | null;
    filled_quantity: number;
    kind: "fill";
    market_row_identity: string | null;
    order_id: string;
    price: string | null;
    reason: string | null;
    requested_quantity: number;
    side: "buy" | "sell";
    signal_id: string | null;
    status: "filled" | "partial" | "blocked";
    tax: string;
    trade_date: string;
  };
  "BacktestLedgerRow": {
    asset_id: string | null;
    cash_delta: string;
    event_hash: string | null;
    event_type: string;
    kind: "ledger";
    quantity_delta: number;
    reference_id: string;
    sequence: number;
    trade_date: string;
  };
  "BacktestOverviewPoint": {
    return_rate: string;
    total_equity: string;
    trade_date: string;
  };
  "BacktestPosition": {
    asset_id: string;
    closing_price: string;
    quantity: number;
  };
  "BacktestRiskSummary": {
    annualized_volatility: string;
    drawdown_episode: OpenApiSchemas["BacktestDrawdownEpisode"] | null;
    observation_count: number;
    periods_per_year: number;
    policy_hash: string;
    report_hash: string;
  };
  "BacktestSessionRow": {
    cash_delta: string;
    closing_cash: string;
    kind: "session";
    ledger_entry_hash: string;
    market_value: string;
    opening_cash: string;
    positions: Array<OpenApiSchemas["BacktestPosition"]>;
    reconciliation_hash: string;
    total_equity: string;
    trade_date: string;
  };
  "BenchmarkPoint": {
    close: string;
    known_at: string;
    query_hash: string;
    symbol: string;
    trade_date: string;
  };
  "BreadthBenchmarkPointRead": {
    changes: Record<string, OpenApiSchemas["BreadthExtremesChangeRead"]>;
    close: number | null;
    return_ratio: number | null;
    trade_date: string;
  };
  "BreadthExtremesChangeRead": {
    high_change: number;
    low_change: number;
    observations: Array<"advance_narrowing" | "decline_narrowing" | "polarization">;
  };
  "BreadthExtremesRead": {
    balance: number;
    eligible: number;
    high_count: number;
    high_ratio: number;
    low_count: number;
    low_ratio: number;
  };
  "BreadthShareRead": {
    count: number;
    eligible: number;
    ratio: number;
  };
  "BrokerAccountBindingRead": {
    account_id: string;
    connection_id: string;
    created_at: string;
    external_account_id: string;
    id: string;
    last_error: string | null;
    last_reconciled_at: string | null;
    last_reconciliation_run_id: string | null;
    next_reconcile_at: string;
    portfolio_id: string;
    reconciliation_interval_minutes: number;
    snapshot_as_of: string | null;
    snapshot_max_age_minutes: number;
    snapshot_received_at: string | null;
    status: string;
    updated_at: string;
    user_id: string;
  };
  "BrokerConnectionRead": {
    broker_type: string;
    capabilities: Record<string, unknown>;
    created_at: string;
    display_name: string;
    environment: string;
    id: string;
    last_synced_at: string | null;
    status: string;
    updated_at: string;
  };
  "BrokerOrderEventCreate": {
    broker_status: string;
    commission?: number | string;
    cumulative_filled_quantity?: number | string;
    currency: string;
    event_id: string;
    event_type: "accepted" | "status" | "partial_fill" | "filled" | "canceled" | "rejected";
    execution_id?: string | null;
    fill_price?: number | string | null;
    last_fill_quantity?: number | string;
    occurred_at: string;
    raw_payload?: Record<string, unknown>;
    tax?: number | string;
  };
  "BrokerOrderEventRead": {
    applied_at: string | null;
    apply_error: string | null;
    apply_status: string;
    broker_order_id: string;
    broker_status: string;
    broker_type: string;
    commission: string;
    created_at: string;
    cumulative_filled_quantity: string;
    currency: string;
    environment: string;
    event_id: string;
    event_type: string;
    execution_id: string | null;
    fill_price: string | null;
    id: string;
    last_fill_quantity: string;
    occurred_at: string;
    order_id: string;
    payload_hash: string;
    raw_payload: Record<string, unknown>;
    received_at: string;
    tax: string;
  };
  "BrokerSafetySwitchRead": {
    activated_at: string | null;
    broker_type: string;
    created_at: string;
    deactivated_at: string | null;
    environment: string;
    id: string;
    is_active: boolean;
    portfolio_id: string | null;
    reason: string | null;
    scope_id: string;
    scope_type: string;
    switch_code: string;
    updated_at: string;
  };
  "BrokerStatementEntryRead": {
    created_at: string;
    findings: Array<Record<string, unknown>>;
    id: string;
    materialized_cash_movement_id: string | null;
    materialized_corporate_action_settlement_id: string | null;
    materialized_order_id: string | null;
    materialized_order_plan_id: string | null;
    materialized_trade_id: string | null;
    normalized_data: Record<string, unknown>;
    raw_data: Record<string, unknown>;
    record_date: string;
    record_type: string;
    row_number: number;
    source_row_hash: string;
  };
  "BrokerStatementImportCreate": {
    account_id: string;
    broker_type: string;
    csv_content: string;
    environment?: string;
    external_account_id?: string | null;
    idempotency_key: string;
    portfolio_id: string;
    source_file_name: string;
    source_format?: "wealthquant-broker-history-csv-v1";
  };
  "BrokerStatementImportDecision": {
    expected_review_version: number;
    reason: string;
  };
  "BrokerStatementImportDetailRead": {
    account_id: string;
    applied_snapshot_ids: Array<string>;
    broker_type: string;
    cash_flow_count: number;
    corporate_action_count: number;
    created_at: string;
    currency: string;
    decided_at: string | null;
    decision_reason: string | null;
    entries: Array<OpenApiSchemas["BrokerStatementEntryRead"]>;
    environment: string;
    external_account_id: string | null;
    findings: Array<Record<string, unknown>>;
    id: string;
    idempotency_key: string;
    period_end: string | null;
    period_start: string | null;
    portfolio_id: string;
    review_version: number;
    row_count: number;
    snapshot_count: number;
    source_file_name: string;
    source_format: string;
    source_sha256: string;
    status: string;
    summary: Record<string, unknown>;
    trade_count: number;
    updated_at: string;
    user_id: string;
  };
  "BrokerStatementImportRead": {
    account_id: string;
    applied_snapshot_ids: Array<string>;
    broker_type: string;
    cash_flow_count: number;
    corporate_action_count: number;
    created_at: string;
    currency: string;
    decided_at: string | null;
    decision_reason: string | null;
    environment: string;
    external_account_id: string | null;
    findings: Array<Record<string, unknown>>;
    id: string;
    idempotency_key: string;
    period_end: string | null;
    period_start: string | null;
    portfolio_id: string;
    review_version: number;
    row_count: number;
    snapshot_count: number;
    source_file_name: string;
    source_format: string;
    source_sha256: string;
    status: string;
    summary: Record<string, unknown>;
    trade_count: number;
    updated_at: string;
    user_id: string;
  };
  "BrokerStatementTemplateRead": {
    csv_content: string;
    file_name: string;
    instructions: Array<string>;
    source_format: string;
  };
  "BrokerStatusRead": {
    account_bindings?: Array<OpenApiSchemas["BrokerAccountBindingRead"]>;
    connections: Array<OpenApiSchemas["BrokerConnectionRead"]>;
    emergency_stop_active: boolean;
    live_trading_enabled: boolean;
    safety_switches: Array<OpenApiSchemas["BrokerSafetySwitchRead"]>;
  };
  "CancelExecutionRequest": {
    expected_version: number;
    reason: string;
    request_id: string;
  };
  "CancelRequestRead": {
    actor_ref: string;
    reason: string;
    request_id: string;
    requested_at: string;
  };
  "CohortReturnRead": {
    eligible: number;
    formed: number;
    locked: number;
    mean: number | null;
    mean_excluding_locked: number | null;
    median: number | null;
    opening_mean: number | null;
    positive_ratio: number | null;
    severe_loss_ratio: number | null;
  };
  "ComponentHealth": {
    display_name: string;
    message: string;
    name: string;
    status: OpenApiSchemas["HealthStatus"];
    status_text: string;
  };
  "CorporateActionBrokerSettlementRead": {
    actual_cash_in_lieu: string;
    actual_gross_cash: string;
    actual_net_cash: string;
    actual_share_quantity: string;
    actual_tax: string;
    broker_type: string;
    created_at: string;
    currency: string;
    differences: Array<Record<string, unknown>>;
    evidence: Record<string, unknown>;
    external_event_id: string;
    id: string;
    match_status: string;
    materialized_cash_movement_id: string | null;
    resolution_note: string | null;
    resolved_at: string | null;
    review_status: string;
    review_version: number;
    settlement_date: string;
    statement_entry_id: string;
    statement_import_id: string;
    updated_at: string;
  };
  "CorporateActionBrokerSettlementResolve": {
    expected_review_version: number;
    reason: string;
    resolution: "accepted_actual" | "broker_correction_pending";
  };
  "CorporateActionEntitlementRead": {
    account_id: string;
    accrued_at: string | null;
    action_type: string;
    broker_settlements?: Array<OpenApiSchemas["CorporateActionBrokerSettlementRead"]>;
    corporate_action_id: string;
    created_at: string;
    currency: string;
    estimated_tax_amount: string;
    events?: Array<OpenApiSchemas["CorporateActionLedgerEventRead"]>;
    evidence: Record<string, unknown>;
    ex_date: string;
    execution_mode: string;
    gross_cash_amount: string;
    id: string;
    input_hash: string;
    instrument_id: string;
    net_cash_amount: string;
    payable_date: string | null;
    portfolio_id: string;
    price_adjustment_policy: string;
    provider_code: string;
    quantity_basis: string;
    record_date: string;
    settled_at: string | null;
    share_delivery_date: string | null;
    share_quantity: string;
    source_event_id: string;
    source_hash: string;
    status: string;
    terms: Record<string, unknown>;
    updated_at: string;
  };
  "CorporateActionLedgerEventRead": {
    applied_at: string | null;
    cash_delta: string;
    created_at: string;
    effective_date: string;
    event_type: string;
    evidence: Record<string, unknown>;
    id: string;
    input_hash: string;
    lot_allocations?: Array<OpenApiSchemas["CorporateActionLotAllocationRead"]>;
    quantity_delta: string;
  };
  "CorporateActionLotAllocationRead": {
    after_original_quantity: string;
    after_remaining_quantity: string;
    after_unit_cost: string;
    before_original_quantity: string;
    before_remaining_quantity: string;
    before_unit_cost: string;
    cash_proceeds: string;
    cost_basis_released: string;
    evidence: Record<string, unknown>;
    id: string;
    position_lot_id: string;
    quantity_delta: string;
    realized_pnl: string;
  };
  "CorporateActionProcessRequest": {
    as_of: string;
  };
  "CorporateActionRead": {
    action_type: string;
    effective_at: string;
    ex_date: string;
    id: string;
    ingested_at: string;
    instrument_id: string;
    known_at: string;
    payable_date: string | null;
    provider_code: string;
    record_date: string | null;
    source_event_id: string;
    source_hash: string;
    status: string;
    terms: Record<string, unknown>;
  };
  "CorporateActionSymbolChangeCreate": {
    confirm_authoritative_terms: true;
    current_symbol: string;
    effective_date: string;
    market: string;
    new_symbol: string;
    source_authority: string;
    source_document_id: string;
    source_published_at: string;
    source_reference: string;
  };
  "CorporateActionTerminalSettlementCreate": {
    action_reason: "cash_merger" | "compulsory_redemption" | "delisting_cash_settlement";
    confirm_authoritative_terms: true;
    currency: string;
    effective_date: string;
    gross_cash_per_share: number | string;
    market: string;
    net_cash_per_share: number | string;
    record_date: string;
    settlement_date: string;
    source_authority: string;
    source_document_id: string;
    source_published_at: string;
    source_reference: string;
    symbol: string;
  };
  "DailyBarRead": {
    amount: string;
    close: string;
    high: string;
    id: string;
    instrument_id: string | null;
    low: string;
    market: string;
    open: string;
    symbol: string;
    trade_date: string;
    volume: number;
  };
  "DailyReviewCreate": {
    action_items?: Array<string> | null;
    discipline_score?: number | null;
    key_decisions?: Array<string> | null;
    market_summary?: string | null;
    mood_score?: number | null;
    portfolio_id: string;
    review_date: string;
  };
  "DailyReviewRead": {
    action_items: Array<string>;
    created_at: string;
    discipline_score: number | null;
    id: string;
    key_decisions: Array<string>;
    market_summary: string | null;
    mood_score: number | null;
    portfolio_id: string;
    review_date: string;
    updated_at: string;
    user_id: string;
  };
  "DashboardActionRead": {
    action_label: string;
    description: string;
    href: string;
    label: string;
    title: string;
    tone: "neutral" | "ok" | "degraded" | "failed";
  };
  "DashboardDataSummaryRead": {
    action_href: string;
    configured_item_count: number;
    data_item_count: number;
    datasets?: Array<OpenApiSchemas["DashboardDatasetRead"]>;
    degraded_dataset_count: number;
    failed_dataset_count: number;
    open_quality_issue_count: number;
    ready_dataset_count: number;
    running_job_count: number;
  };
  "DashboardDatasetRead": {
    code: string;
    latest_data_at: string | null;
    name: string;
    open_quality_issue_count: number;
    status: string;
    status_reason: string;
  };
  "DashboardProjectionRead": {
    as_of: string;
    data: OpenApiSchemas["DashboardDataSummaryRead"];
    findings?: Array<string>;
    priority_items: Array<OpenApiSchemas["DashboardActionRead"]>;
    research: OpenApiSchemas["DashboardResearchSummaryRead"];
    review: OpenApiSchemas["DashboardReviewSummaryRead"] | null;
    settings: OpenApiSchemas["DashboardSettingsSummaryRead"];
    trading: OpenApiSchemas["DashboardTradingSummaryRead"];
    verdict: OpenApiSchemas["DashboardVerdictRead"];
    workflow: OpenApiSchemas["DashboardWorkflowRead"];
  };
  "DashboardResearchSummaryRead": {
    completed_quant_job_count: number;
    instrument_count: number;
    market_count: number;
    quant_action_href?: string;
    quant_job_count: number;
    running_quant_job_count: number;
    watchlist_item_count: number;
  };
  "DashboardReviewSummaryRead": {
    daily_review_count: number;
    open_action_item_count: number;
    portfolio_id: string;
    total_return_rate: string;
    trade_count: number;
    trade_review_count: number;
  };
  "DashboardSettingsSummaryRead": {
    broker_connection_count: number;
    emergency_stop_active: boolean;
    live_trading_enabled: boolean;
    system_issue_count: number;
  };
  "DashboardTradingSummaryRead": {
    portfolio_summary: OpenApiSchemas["PortfolioSummaryRead"] | null;
    positions?: Array<OpenApiSchemas["PositionRead"]>;
    risk_summary?: Record<string, number>;
    summary: OpenApiSchemas["TradingOverviewSummaryRead"];
    timeline?: Array<OpenApiSchemas["TradingTimelineItemRead"]>;
  };
  "DashboardVerdictRead": {
    description: string;
    label: string;
    tone: "neutral" | "ok" | "degraded" | "failed";
  };
  "DashboardWorkflowRead": {
    completed_count: number;
    current_step: OpenApiSchemas["DashboardWorkflowStepRead"] | null;
    steps: Array<OpenApiSchemas["DashboardWorkflowStepRead"]>;
    total_count: number;
  };
  "DashboardWorkflowStepRead": {
    action_label?: string | null;
    action_type?: "link" | "portfolio-setup";
    description: string;
    evidence: string;
    href: string;
    icon_key: "data" | "ledger" | "research" | "risk" | "execution" | "review";
    is_current?: boolean;
    key: string;
    status: "completed" | "action" | "waiting" | "blocked";
    status_label: string;
    title: string;
  };
  "DataPlatformErrorDetail": {
    category: string;
    code: string;
    diagnostics?: Record<string, unknown>;
    message: string;
    request_id?: string | null;
    retryable: boolean;
    suggestion: string;
    title: string;
  };
  "DataPlatformErrorResponse": {
    detail: OpenApiSchemas["DataPlatformErrorDetail"];
    error: OpenApiSchemas["DataPlatformErrorDetail"];
  };
  "DataPreparationCreate": {
    end: string;
    environment_profile_id: string;
    fixed_dataset_id?: string | null;
    fixed_versions?: Record<string, string> | null;
    observation_profile?: "history" | "cross_section" | null;
    plan_ids?: Record<string, string> | null;
    shared?: boolean;
    source_id: string;
    start: string;
    symbols: Array<string>;
  };
  "DataPreparationOptionsRead": {
    can_submit: boolean;
    mode?: string;
    sources: Array<OpenApiSchemas["DataPreparationSourceRead"]>;
  };
  "DataPreparationSourceRead": {
    id: string;
    name: string;
    revision: number;
  };
  "DataSourceCatalogRead": {
    allowed_actions: Array<string>;
    source: OpenApiSchemas["DataSourceRead"];
  };
  "DataSourceConfiguration": {
    compliance_policy?: Record<string, unknown>;
    config?: Record<string, unknown>;
    connector_revision: number;
    credential_ref?: string | null;
    credentials?: Record<string, string> | null;
    enabled?: boolean;
    environment: string;
    expected_lock_version?: number | null;
    health_check_interval_seconds?: number;
    name: string;
    quota_policy?: Record<string, unknown>;
  };
  "DataSourceEnabledUpdate": {
    enabled: boolean;
    expected_lock_version: number;
  };
  "DataSourcePageRead": {
    items: Array<OpenApiSchemas["DataSourceCatalogRead"]>;
    next_cursor: string | null;
    total: number;
  };
  "DataSourceRead": {
    compliance_policy: Record<string, unknown>;
    config: Record<string, unknown>;
    connector_code: string;
    connector_revision: number;
    created_by: string;
    credential_configured: boolean;
    enabled: boolean;
    environment: string;
    health_check_interval_seconds: number;
    health_status: string;
    id: string;
    last_checked_at: string | null;
    lock_version: number;
    name: string;
    quota_policy: Record<string, unknown>;
    source_key: string;
    updated_by: string;
  };
  "DatasetChoice": {
    configuration_id: string;
    dataset_id: string;
  };
  "DatasetComponentRead": {
    component: string;
    rows: number;
    version_ids: Array<string>;
  };
  "DatasetInputVersion": {
    data_name: string;
    reference_id: string;
    version_id: string;
  };
  "DatasetInspectionRead": {
    components: Array<OpenApiSchemas["DatasetComponentRead"]>;
    dataset_id: string;
    end: string;
    features: Array<string>;
    history_mode: string;
    label_samples: Array<Record<string, unknown>>;
    labels: Array<string>;
    policy: Record<string, unknown>;
    readiness: OpenApiSchemas["InputReadinessRead"];
    snapshot_id: string;
    source_identity: string;
    sources: Array<OpenApiSchemas["InputLineageSourceRead"]>;
    start: string;
    symbols: Array<string>;
    versions: Array<OpenApiSchemas["InputLineageVersionRead"]>;
  };
  "DatasetMaterializationRead": {
    reused: boolean;
    run_id: string;
    status: string;
  };
  "DecisionCreate": {
    account_id: string;
    evidence_hash: string;
    outcome: "approved" | "rejected" | "deferred";
    portfolio_id: string;
    proposal_id: string;
    quant_run_id?: string | null;
    reason: string;
    replaces_id?: string | null;
    research_conclusion_id?: string | null;
    research_project_id?: string | null;
    scenario?: "minimum_variance" | "limited_turnover" | null;
  };
  "DecisionEvidence": {
    account_id: string;
    approvable_scenarios: Array<"minimum_variance" | "limited_turnover">;
    contract?: "wealth-os.decision-evidence/v1";
    portfolio_id: string;
    proposal: OpenApiSchemas["AdjustmentProposalRead"];
    quant?: OpenApiSchemas["DecisionQuantEvidence"] | null;
    research?: OpenApiSchemas["DecisionResearchEvidence"] | null;
  };
  "DecisionPage": {
    items: Array<OpenApiSchemas["DecisionSummary"]>;
    next_cursor?: string | null;
  };
  "DecisionPreview": {
    evidence: OpenApiSchemas["DecisionEvidence"];
    evidence_hash: string;
  };
  "DecisionQuantEvidence": {
    artifact_hash: string;
    known_at: string;
    operation: "factor.evaluate" | "strategy.run" | "backtest.fixed";
    run_id: string;
  };
  "DecisionRead": {
    confirmed_at: string;
    confirmed_by: string;
    evidence: OpenApiSchemas["DecisionEvidence"];
    evidence_hash: string;
    id: string;
    lifecycle: "current" | "withdrawn" | "superseded";
    outcome: "approved" | "rejected" | "deferred";
    proposal_id: string;
    reason: string;
    replaced_by_id?: string | null;
    replaces_id: string | null;
    retired_at?: string | null;
    retired_by?: string | null;
    scenario: "minimum_variance" | "limited_turnover" | null;
    withdrawal_reason?: string | null;
  };
  "DecisionResearchEvidence": {
    conclusion: OpenApiSchemas["ResearchConclusionDetail"];
    project_id: string;
    project_title: string;
  };
  "DecisionSources": {
    account_id: string;
    portfolio_id: string;
    proposal_id: string;
    quant_run_id?: string | null;
    research_conclusion_id?: string | null;
    research_project_id?: string | null;
  };
  "DecisionSummary": {
    confirmed_at: string;
    id: string;
    lifecycle: "current" | "withdrawn" | "superseded";
    outcome: "approved" | "rejected" | "deferred";
    proposal_id: string;
    replaces_id: string | null;
    scenario: "minimum_variance" | "limited_turnover" | null;
  };
  "DecisionWithdraw": {
    evidence_hash: string;
    reason: string;
  };
  "EqualWeightPointRead": {
    close: number;
    constituents: number;
    previous_close: number;
    return_ratio: number;
    suspended: number;
    trade_date: string;
    trend?: OpenApiSchemas["MarketTrendPointRead"] | null;
  };
  "ExchangeRead": {
    code: string;
    id: string;
    name: string;
  };
  "ExecutionEnvironmentRead": {
    dependency_lock_sha256?: string | null;
    dependency_mode?: "source" | "historical_wheel";
    dispatch_enabled: boolean;
    execution_enabled: boolean;
    execution_environment_id: string;
    operation?: "risk.calculate" | "portfolio.adjust" | "data.prepare" | "dataset.create" | "dataset.check" | "factor.evaluate" | "strategy.run" | "backtest.fixed" | "model.baseline" | "model.validate";
    platform: string;
    profile_id: string;
    python: string;
    result_storage_available: boolean;
    source_commit?: string | null;
    source_tree_sha256?: string | null;
    wealth_quant_version: string;
    wheel_sha256?: string | null;
  };
  "ExperimentDatasetOption": {
    dataset_id: string;
    id: string;
    labels: Array<string>;
    name: string;
  };
  "ExperimentDatasetPage": {
    items: Array<OpenApiSchemas["ExperimentDatasetOption"]>;
    next_cursor: string | null;
  };
  "ExperimentPartition": {
    end: string;
    sample_count: number;
    start: string;
  };
  "ExperimentWindows": {
    embargo_sessions: number;
    purge_sessions: number;
    test_sessions: number;
    training_sessions: number;
    validation_sessions: number;
  };
  "ExternalAccountCreate": {
    currency: "CNY" | "HKD" | "USD";
    name: string;
  };
  "ExternalPortfolioCreate": {
    account: OpenApiSchemas["ExternalAccountCreate"];
    base_currency: "CNY" | "HKD" | "USD";
    name: string;
  };
  "FactDecision": {
    acknowledge_differences?: boolean;
    expected_version: number;
    reason: string;
  };
  "FactFinding": {
    code: string;
    message: string;
    row_number?: number | null;
    severity: "blocking" | "warning";
  };
  "FactImportDetail": {
    account_id: string;
    baseline_id: string | null;
    baseline_kind: "opening" | "external" | null;
    blocking_count: number;
    created_at: string;
    currency: string;
    findings: Array<OpenApiSchemas["FactFinding"]>;
    id: string;
    period_end: string | null;
    period_start: string | null;
    portfolio_id: string;
    postings: Array<OpenApiSchemas["FactPostingRead"]>;
    review_version: number;
    row_count: number;
    rows: Array<OpenApiSchemas["FactRow"]>;
    source_file_name: string;
    source_sha256: string;
    status: "review" | "blocked" | "confirmed" | "reversed";
    warning_count: number;
  };
  "FactImportPage": {
    items: Array<OpenApiSchemas["FactImportRead"]>;
    next_cursor: string | null;
  };
  "FactImportRead": {
    account_id: string;
    blocking_count: number;
    created_at: string;
    currency: string;
    id: string;
    period_end: string | null;
    period_start: string | null;
    portfolio_id: string;
    review_version: number;
    row_count: number;
    source_file_name: string;
    source_sha256: string;
    status: "review" | "blocked" | "confirmed" | "reversed";
    warning_count: number;
  };
  "FactPostingRead": {
    action: "confirm" | "reverse";
    allocations: Array<Record<string, unknown>>;
    available_cash_delta: string;
    cash_delta: string;
    currency: string;
    id: string;
    reason: string;
    recorded_at: string;
    reverses_id: string | null;
  };
  "FactReviewVersion": {
    expected_version: number;
  };
  "FactRow": {
    normalized_data: Record<string, unknown>;
    record_date: string;
    record_type: string;
    row_number: number;
    source_row_hash: string;
  };
  "FactorCatalogRead": {
    items: Array<OpenApiSchemas["FactorSummaryRead"]>;
    source_identity: string;
  };
  "FactorCompanionRead": {
    definition_hash: string;
    name: string;
    unit: string | null;
    values: Array<number | null>;
  };
  "FactorComparisonMetrics": {
    group_section_count: number;
    ic: number | null;
    ic_section_count: number;
    icir: number | null;
    long_short_return: number | null;
    monotonicity: number | null;
    monotonicity_section_count: number;
    paired_count: number;
    rank_ic: number | null;
    rank_icir: number | null;
  };
  "FactorComparisonRead": {
    differences: Array<string>;
    left: OpenApiSchemas["FactorComparisonRunRead"];
    left_metrics: OpenApiSchemas["FactorComparisonMetrics"] | null;
    right: OpenApiSchemas["FactorComparisonRunRead"];
    right_metrics: OpenApiSchemas["FactorComparisonMetrics"] | null;
    saved_view: OpenApiSchemas["FactorComparisonViewRead"] | null;
    saved_view_stale: boolean;
  };
  "FactorComparisonRunRead": {
    artifact_hash: string;
    dataset_id: string;
    direction: -1 | 1;
    end: string;
    factor: string;
    feature_definition_hash: string;
    groups: number;
    history_mode: string;
    horizon: number;
    label: string;
    manifest_hash: string;
    run_id: string;
    snapshot_id: string;
    start: string;
    symbols: Array<string>;
  };
  "FactorComparisonSave": {
    available_only: boolean;
    judgment: "watch" | "shortlist_left" | "shortlist_right" | "defer";
    left_manifest_hash: string;
    metric_group: "all" | "predictive" | "returns";
    note: string;
    right_manifest_hash: string;
  };
  "FactorComparisonViewRead": {
    available_only: boolean;
    judgment: "watch" | "shortlist_left" | "shortlist_right" | "defer";
    left_manifest_hash: string;
    left_run_id: string;
    metric_group: "all" | "predictive" | "returns";
    note: string;
    right_manifest_hash: string;
    right_run_id: string;
    updated_at: string;
  };
  "FactorDependencyRead": {
    column: string;
    frequency: string | null;
    observation_lag_sessions: number | null;
    sources: Array<string>;
  };
  "FactorDetailRead": {
    adjustment: string;
    assumptions: Array<string>;
    calculation_id: string;
    calendar_id: string | null;
    dependencies: Array<OpenApiSchemas["FactorDependencyRead"]>;
    dependency_reason: string | null;
    eligibility_lag_sessions: number;
    evaluation_frequency: "daily" | null;
    factor: OpenApiSchemas["FactorSummaryRead"];
    fields: Array<OpenApiSchemas["SourceApiFieldRead"]>;
    hypothesis: string | null;
    invalidation_conditions: Array<string>;
    knowledge_time_field: string;
    minimum_observations: number;
    output_column: string;
    parameters: Record<string, unknown>;
    source_identity: string;
    version: number;
    window_end_lag: number;
    window_length: number;
    window_unit: string;
  };
  "FactorEvaluationCreate": {
    direction?: -1 | 1;
    factor: string;
    horizon: 1 | 5;
  };
  "FactorLimit-Input": {
    factor_code: string;
    maximum?: number | string | null;
    minimum?: number | string | null;
  };
  "FactorLimit-Output": {
    factor_code: string;
    maximum?: string | null;
    minimum?: string | null;
  };
  "FactorPageRead": {
    end: string;
    next_cursor: string | null;
    observed_through: string;
    source_retrieved_at: string | null;
    start: string;
    symbols: Array<string>;
  };
  "FactorPriceOverlayRead": {
    definition_hash: string;
    feature_versions: Array<string>;
    name: string;
    rows: Array<OpenApiSchemas["FactorValueRowRead"]>;
    unit: string;
  };
  "FactorRunSummary": {
    direction: -1 | 1;
    factor: string;
    horizon: 1 | 5;
  };
  "FactorSummaryRead": {
    availability_reason: string | null;
    definition_hash: string;
    description: string;
    name: string;
  };
  "FactorValueRowRead": {
    dataset_eligible: boolean;
    entity_id: string;
    exclusion_reasons: Array<string>;
    feature_known_at: string | null;
    feature_status: string | null;
    sample_date: string;
    value: number | null;
  };
  "FactorValuesRead": {
    companions?: Array<OpenApiSchemas["FactorCompanionRead"]>;
    configuration_hash: string;
    configuration_id: string;
    coverage: Array<OpenApiSchemas["InputCoverageCheckRead"]>;
    dataset_id: string;
    dataset_ready: boolean;
    definition_hash: string;
    end: string;
    factor: string;
    feature_versions: Array<string>;
    history_mode: string;
    overlay?: OpenApiSchemas["FactorPriceOverlayRead"] | null;
    page?: OpenApiSchemas["FactorPageRead"] | null;
    policy_hash: string;
    readiness_blockers: Array<string>;
    readiness_warnings: Array<string>;
    rows: Array<OpenApiSchemas["FactorValueRowRead"]>;
    snapshot_id: string;
    source_identity: string;
    start: string;
    symbols: Array<string>;
    unit: string | null;
  };
  "FailureCategory": "INPUT" | "INFRASTRUCTURE" | "TIMEOUT" | "PROGRAM" | "PERMISSION";
  "FindingSeverity": "INFO" | "WARNING" | "ERROR";
  "FixedBacktestCreate": {
    additional_delay_sessions: 0 | 1;
    asset_id: string;
    bars?: Array<OpenApiSchemas["FixedMarketBar"]>;
    expected_record_hash: string;
    initial_cash: string;
    market_reference_id?: string | null;
    signal_id: string;
  };
  "FixedBacktestDetailsRead": {
    artifact_hash: string;
    currency: "CNY";
    items: Array<OpenApiSchemas["BacktestSessionRow"] | OpenApiSchemas["BacktestFillRow"] | OpenApiSchemas["BacktestLedgerRow"]>;
    ledger_report_hash: string;
    page: number;
    page_size: number;
    result_hash: string;
    run_id: string;
    section: "sessions" | "fills" | "ledger";
    total: number;
  };
  "FixedBacktestOverview": {
    benchmark_status?: "not_bound";
    currency: "CNY";
    maximum_drawdown: string;
    performance_hash: string;
    points: Array<OpenApiSchemas["BacktestOverviewPoint"]>;
    request_hash: string;
    result_hash: string;
    risk: OpenApiSchemas["BacktestRiskSummary"] | null;
    total_return: string;
  };
  "FixedBacktestOverviewRead": {
    artifact_hash: string;
    overview: OpenApiSchemas["FixedBacktestOverview"];
  };
  "FixedDataPageRead": {
    items: Array<OpenApiSchemas["FixedDataReferenceRead"]>;
    next_cursor: string | null;
  };
  "FixedDataPreviewCreate": {
    as_of?: string | null;
    columns: Array<string>;
    cursor?: string | null;
    limit?: number;
    range_end: string;
    range_field: string;
    range_start: string;
    revision_view?: "latest_within_version" | "physical_history" | "point_in_time";
    symbol_field?: string | null;
    symbols?: Array<string>;
  };
  "FixedDataPreviewRead": {
    columns: Array<string>;
    next_cursor: string | null;
    offset: number;
    query_hash: string;
    rows: Array<Record<string, string | number | boolean | null>>;
    scanned_partitions: number;
    scanned_rows: number;
    source_identity: string;
    total_rows: number;
    version_id: string;
  };
  "FixedDataReferenceRead": {
    id: string;
    item_code: string;
    label: string;
    prepared_assets?: Array<string> | null;
    registered_at: string;
    shared: boolean;
    version_id: string;
  };
  "FixedDataVersionRead": {
    business_time_end: string | null;
    business_time_fields: Array<string>;
    business_time_start: string | null;
    data_name: string;
    encoded_bytes: number;
    fields: Array<OpenApiSchemas["SourceApiFieldRead"]>;
    history_mode: string;
    kind: string;
    known_at_field: string;
    partition_count: number;
    physical_rows: number;
    primary_key: Array<string>;
    recipe_hash: string;
    reference: OpenApiSchemas["FixedDataReferenceRead"];
    schema_hash: string;
    source_identity: string;
    source_names: Array<string>;
    upstream_versions: Array<string>;
    version_id: string;
  };
  "FixedDatasetRead": {
    components: Array<string>;
    dataset_id: string;
    end: string;
    features: Array<string>;
    history_mode: string;
    labels: Array<string>;
    rows?: Array<Record<string, unknown>>;
    snapshot_id: string;
    source_identity: string;
    source_versions: Array<string>;
    standard_inputs: Array<Record<string, string>>;
    start: string;
    symbols: Array<string>;
  };
  "FixedMarketBar": {
    close: string;
    lower_limit: string;
    open: string;
    trade_date: string;
    upper_limit: string;
    volume: number;
  };
  "FixedStrategyRunSummary": {
    name: string;
    version: string;
  };
  "FrozenInputRead": {
    assembly_end?: string | null;
    assembly_start?: string | null;
    contract: "wealth-os.input-configuration/v1" | "wealth-os.input-configuration/v2" | "wealth-os.input-configuration/v3";
    data_name: string;
    dataset_as_of?: string | null;
    definitions: Array<OpenApiSchemas["InputDefinitionRead"]>;
    fields: Array<OpenApiSchemas["SourceApiFieldRead"]>;
    fixed_dataset_id?: string | null;
    history_mode: string;
    input_bindings?: Array<Record<string, unknown>>;
    item_code: "cn_a_daily_bars";
    missing_inputs?: Array<string>;
    name: string;
    query_hash: string;
    readiness_policy?: Record<string, unknown> | null;
    recipe_hash: string;
    reference_id: string;
    schema_hash: string;
    selection: OpenApiSchemas["InputConfigurationCreate"];
    source_binding: OpenApiSchemas["InputSourceBindingRead"] | null;
    source_identity: string;
    source_names: Array<string>;
    version_id: string;
  };
  "FutuOpenDCashDividendImportCreate": {
    account_id: string;
    content: string;
    entitlement_id: string;
    environment?: "live" | "historical_import";
    external_account_id: string;
    gross_cashflow_ids: Array<string>;
    idempotency_key: string;
    portfolio_id: string;
    source_file_name: string;
    tax_cashflow_ids?: Array<string>;
  };
  "FutuOpenDCashFlowPreviewCreate": {
    content: string;
  };
  "FutuOpenDCashFlowPreviewRead": {
    adapter_version: string;
    rows: Array<OpenApiSchemas["FutuOpenDCashFlowPreviewRowRead"]>;
    source_row_count: number;
    source_sha256: string;
  };
  "FutuOpenDCashFlowPreviewRowRead": {
    cashflow_amount: string;
    cashflow_direction: string;
    cashflow_id: string;
    cashflow_remark: string;
    cashflow_type: string;
    clearing_date: string;
    currency: string;
    row_number: number;
    settlement_date: string;
  };
  "FxConversionApprovalRequest": {
    expected_version: number;
    reason: string;
  };
  "FxConversionBrokerEventRead": {
    applied_at: string | null;
    event_type: string;
    evidence: Record<string, unknown>;
    id: string;
    occurred_at: string;
    received_at: string;
    source_event_id: string;
    submission_id: string;
  };
  "FxConversionCancellationRequest": {
    expected_version: number;
    reason: string;
  };
  "FxConversionExecutionRead": {
    created_at: string;
    destination_cash_movement_id: string | null;
    destination_credit: string;
    execution_mode: string;
    execution_rate: string;
    fee_amount: string;
    id: string;
    idempotency_key: string;
    plan_id: string;
    sell_amount: string;
    settlement_date: string;
    settlement_evidence: Record<string, unknown>;
    source_cash_movement_id: string | null;
    source_debit: string;
    user_id: string;
  };
  "FxConversionExecutionRequest": {
    expected_version: number;
    idempotency_key: string;
  };
  "FxConversionExecutionResult": {
    execution: OpenApiSchemas["FxConversionExecutionRead"];
    plan: OpenApiSchemas["FxConversionPlanRead"];
  };
  "FxConversionPlanCreate": {
    destination_account_id: string;
    idempotency_key: string;
    pricing_date: string;
    reason: string;
    sell_amount: number | string;
    source_account_id: string;
  };
  "FxConversionPlanRead": {
    approval_reason: string | null;
    approved_at: string | null;
    cancellation_reason: string | null;
    cancelled_at: string | null;
    cost_policy_version: string;
    created_at: string;
    destination_account_id: string;
    destination_currency: string;
    estimated_destination_credit: string;
    estimated_execution_rate: string;
    estimated_source_debit: string;
    executed_at: string | null;
    execution?: OpenApiSchemas["FxConversionExecutionRead"] | null;
    execution_mode: string;
    fee_amount: string;
    fx_rate_record_id: string;
    id: string;
    idempotency_key: string;
    portfolio_id: string;
    pricing_date: string;
    quote_expires_at: string;
    rate_evidence: Record<string, unknown>;
    reason: string;
    rebalance_fx_requirement_id: string | null;
    rebalance_proposal_id: string | null;
    reference_rate: string;
    review_version: number;
    sell_amount: string;
    source_account_id: string;
    source_currency: string;
    spread_bps: string;
    status: string;
    submission?: OpenApiSchemas["FxConversionSubmissionRead"] | null;
    updated_at: string;
    user_id: string;
  };
  "FxConversionSubmissionRead": {
    baseline_ledger: Record<string, unknown>;
    broker_order_id: string | null;
    broker_status: string | null;
    broker_type: string;
    client_order_id: string;
    confirmation_id: string | null;
    confirmation_message: string | null;
    confirmed_at: string | null;
    connection_id: string;
    created_at: string;
    destination_binding_id: string;
    environment: string;
    error: string | null;
    events?: Array<OpenApiSchemas["FxConversionBrokerEventRead"]>;
    execution_evidence: Record<string, unknown>;
    external_account_id: string;
    id: string;
    last_checked_at: string | null;
    latest_ledger: Record<string, unknown>;
    plan_id: string;
    reservation_released_at: string | null;
    reservation_status: string;
    reserved_source_cash: string;
    settled_at: string | null;
    source_binding_id: string;
    status: string;
    submitted_at: string | null;
    updated_at: string;
  };
  "HTTPValidationError": {
    detail?: Array<OpenApiSchemas["ValidationError"]>;
  };
  "HealthResponse": {
    checked_at: string;
    components: Array<OpenApiSchemas["ComponentHealth"]>;
    environment: string;
    service: string;
    status: OpenApiSchemas["HealthStatus"];
    status_text: string;
    version: string;
  };
  "HealthStatus": "OK" | "DEGRADED" | "FAILED";
  "IbkrFlexCorporateActionImportCreate": {
    account_id: string;
    content: string;
    content_format: "xml" | "csv";
    entitlement_id?: string | null;
    environment?: "paper" | "live" | "historical_import";
    external_account_id?: string | null;
    idempotency_key: string;
    market: string;
    portfolio_id: string;
    source_file_name: string;
  };
  "ImprovementAction": {
    description: string;
    due_on?: string | null;
    id: string;
    owner_id: string;
  };
  "ImprovementActionCreate": {
    description: string;
    due_on?: string | null;
  };
  "IndustryActivityRead": {
    classified_share: number;
    previous_date: string | null;
    rows: Array<OpenApiSchemas["IndustryActivityRowRead"]>;
    trade_date: string;
    unclassified_amount_cny: number;
  };
  "IndustryActivityRowRead": {
    amount_cny: number;
    eligible: number;
    industry_code: string;
    jointly_improving: boolean;
    name: string;
    relative_strength_5: number | null;
    relative_strength_change_5: number | null;
    share: number;
    share_change_5: number | null;
    up: number;
    up_change_5: number | null;
  };
  "IndustryCoreFactorsRead": {
    name: string;
    persistence10: OpenApiSchemas["MarketCoreValueRead"];
    rs20: OpenApiSchemas["MarketCoreValueRead"];
    symbol: string;
  };
  "InputAffectedConfigurationRead": {
    configuration_hash: string;
    id: string;
    name: string;
  };
  "InputBlockerRead": {
    code: string;
    message: string;
    owner: string;
  };
  "InputConfigurationCreate": {
    as_of?: string | null;
    dependency_references?: Record<string, string>;
    end: string;
    features?: Array<string>;
    labels?: Array<string>;
    name: string;
    observation_profile?: "history" | "cross_section" | null;
    readiness_profile?: "standard" | "complete_history";
    reference_id: string;
    required_history_mode?: "complete" | "current_restated";
    revision_view?: "latest_within_version" | "point_in_time";
    start: string;
    symbols: Array<string>;
    universe?: "explicit" | "research" | "deployable";
  };
  "InputConfigurationOptionsRead": {
    blockers: Array<OpenApiSchemas["InputBlockerRead"]>;
    can_freeze: boolean;
    dataset_status: "conditional";
    items: Array<OpenApiSchemas["InputDefinitionRead"]>;
    observation_profile?: "history" | "cross_section" | null;
    readiness_policies?: Record<string, Record<string, number | boolean>>;
    source_identity: string;
  };
  "InputConfigurationPageRead": {
    items: Array<OpenApiSchemas["InputConfigurationSummaryRead"]>;
    next_cursor: string | null;
  };
  "InputConfigurationRead": {
    blockers: Array<OpenApiSchemas["InputBlockerRead"]>;
    configuration_hash: string;
    created_at: string;
    dataset?: OpenApiSchemas["FixedDatasetRead"] | null;
    dataset_id: string | null;
    dataset_run_id?: string | null;
    dataset_status: "blocked" | "ready_to_build" | "building" | "saved";
    id: string;
    name: string;
    reused: boolean;
    snapshot: OpenApiSchemas["FrozenInputRead"];
  };
  "InputConfigurationSummaryRead": {
    configuration_hash: string;
    created_at: string;
    id: string;
    name: string;
  };
  "InputConsumerRunRead": {
    configuration_hash: string;
    configuration_id: string;
    dataset_id: string | null;
    operation: "dataset.create" | "dataset.check";
    policy_hash: string | null;
    run_id: string;
    status: string;
  };
  "InputCoverageCheckRead": {
    available: number;
    coverage: number;
    duplicate: number;
    expected: number;
    feature: string;
    missing: number;
    not_known: number;
    year: number;
  };
  "InputDefinitionRead": {
    declaration_reason: string | null;
    definition_hash: string;
    description: string;
    evaluation_reason?: string | null;
    fields: Array<OpenApiSchemas["SourceApiFieldRead"]>;
    input_assets: Array<string>;
    kind: "universes" | "features" | "labels";
    name: string;
  };
  "InputDependencyRead": {
    asset: string;
    definition: string;
    kind: string;
    status: "selected_source_only" | "not_bound" | "bound" | "frozen_not_built";
    version_id?: string | null;
  };
  "InputImpactRead": {
    configurations: Array<OpenApiSchemas["InputAffectedConfigurationRead"]>;
    downstream_status: "not_admitted" | "none" | "recorded";
    next_cursor: string | null;
    producer_run: OpenApiSchemas["InputProducerRunRead"] | null;
    reason: string;
    runs?: Array<OpenApiSchemas["InputConsumerRunRead"]>;
    runs_next_cursor?: string | null;
    scope: "own_configurations_for_this_reference" | "own_configurations_and_runs_for_reference_or_dataset";
    total_configurations: number;
    total_runs?: number;
  };
  "InputInspectionRead": {
    blockers: Array<OpenApiSchemas["InputBlockerRead"]>;
    configuration_hash: string;
    configuration_id: string;
    dataset?: OpenApiSchemas["DatasetInspectionRead"] | null;
    dependencies: Array<OpenApiSchemas["InputDependencyRead"]>;
    execution_status: "blocked" | "ready";
    history_notice: string;
    impact: OpenApiSchemas["InputImpactRead"];
    integrity_scope: "root_partitions_and_lineage_metadata" | "dataset_components_and_root_partitions_and_lineage_metadata";
    readiness: OpenApiSchemas["InputReadinessRead"];
    recovery: OpenApiSchemas["InputRecoveryRead"];
    source: OpenApiSchemas["InputSourceInspectionRead"];
  };
  "InputLineageSourceRead": {
    data_name: string;
    raw_version_id: string;
    retrieved_at: string;
    row_count: number;
    snapshot_id: string;
    source_name: string;
  };
  "InputLineageVersionRead": {
    data_name: string;
    declared_history_mode: string;
    kind: string;
    recipe_hash: string;
    source_snapshot_ids: Array<string>;
    upstream_versions: Array<string>;
    version_id: string;
  };
  "InputProducerRunRead": {
    run_id: string;
    status: string;
  };
  "InputReadinessRead": {
    blockers?: Array<string>;
    checks?: Array<OpenApiSchemas["InputCoverageCheckRead"]>;
    coverage: null;
    exclusion_counts?: Record<string, number>;
    missing: null;
    policy_hash?: string | null;
    ready: boolean | null;
    reason: string;
    status: "not_evaluated" | "evaluated";
    warnings?: Array<string>;
  };
  "InputRecoveryRead": {
    can_check?: boolean;
    can_freeze: boolean;
    can_prepare: boolean;
    notice: string;
    preserves_old_references: true;
  };
  "InputSnapshotRefRead": {
    content_hash: string;
    object_id: string;
    object_type: string;
    owner: string;
    version: string;
  };
  "InputSourceBindingRead": {
    preparation_run_id: string;
    source_id: string;
    source_revision: number;
  };
  "InputSourceInspectionRead": {
    history_mode: string;
    source_identity: string;
    sources: Array<OpenApiSchemas["InputLineageSourceRead"]>;
    verification_query_hash: string;
    verified_rows: number;
    version_id: string;
    versions: Array<OpenApiSchemas["InputLineageVersionRead"]>;
  };
  "InstalledStrategyRead": {
    artifact_id: string;
    receipt: OpenApiSchemas["StrategyReceipt"];
  };
  "InstrumentDataFreshnessRead": {
    expected_latest_trade_date: string | null;
    latest_provider_code: string | null;
    latest_trade_date: string | null;
    open_quality_issue_count: number;
    quality_issue_types: Array<string>;
    status: string;
    worst_quality_severity: string | null;
  };
  "InstrumentIdentifierRead": {
    id: string;
    identifier_type: string;
    ingested_at: string;
    instrument_id: string;
    is_primary: boolean;
    known_at: string;
    metadata: Record<string, unknown>;
    provider_code: string;
    valid_from: string;
    valid_to: string | null;
    value: string;
  };
  "InstrumentLifecycleEventApplicationRead": {
    applied_at: string | null;
    attempt_count: number;
    corporate_action: OpenApiSchemas["CorporateActionRead"];
    corporate_action_id: string;
    created_at: string;
    effective_date: string;
    event_type: string;
    evidence: Record<string, unknown>;
    id: string;
    input_hash: string;
    instrument_id: string;
    last_error: string | null;
    status: string;
    updated_at: string;
  };
  "InstrumentLifecycleProcessRequest": {
    as_of: string;
  };
  "InstrumentListResponse": {
    has_next: boolean;
    items: Array<OpenApiSchemas["InstrumentRead"]>;
    limit: number;
    offset: number;
    total: number;
  };
  "InstrumentMarketConstituentRead": {
    listing_board?: OpenApiSchemas["StockListingBoard"] | null;
    name?: string | null;
    symbol: string;
    weight: number | null;
  };
  "InstrumentMarketDetailRead": {
    constituent_basis?: "weight_snapshot" | "industry_membership" | "equal_weight_sample" | null;
    constituent_count?: number | null;
    constituents?: Array<OpenApiSchemas["InstrumentMarketConstituentRead"]>;
    fields?: Array<OpenApiSchemas["InstrumentMarketFieldRead"]>;
    listing_board?: OpenApiSchemas["StockListingBoard"] | null;
    nav_history?: Array<OpenApiSchemas["InstrumentMarketNavRead"]>;
    observation_date?: string | null;
    published_date?: string | null;
    source?: "TuShare" | "Wind";
    status: "ok" | "empty" | "unavailable" | "unconfigured" | "permission" | "unsupported";
  };
  "InstrumentMarketFieldRead": {
    code: string;
    unit: "text" | "number" | "date" | "ratio" | "multiple" | "cny" | "cny_per_unit";
    value: string | number;
  };
  "InstrumentMarketNavRead": {
    observation_date: string;
    published_date: string;
    unit_nav: number;
  };
  "InstrumentProfileRead": {
    corporate_actions?: Array<OpenApiSchemas["CorporateActionRead"]>;
    daily_bars: Array<OpenApiSchemas["DailyBarRead"]>;
    data_freshness: OpenApiSchemas["InstrumentDataFreshnessRead"];
    identifiers?: Array<OpenApiSchemas["InstrumentIdentifierRead"]>;
    instrument: OpenApiSchemas["InstrumentRead"];
  };
  "InstrumentRead": {
    delisted_on: string | null;
    exchange: OpenApiSchemas["ExchangeRead"];
    id: string;
    instrument_type: string;
    listed_on: string | null;
    listing_board?: OpenApiSchemas["StockListingBoard"] | null;
    listing_status: string;
    lot_size: number;
    market: OpenApiSchemas["MarketReferenceRead"];
    name: string;
    symbol: string;
    tick_size: string;
  };
  "InvestmentPolicyCreate": {
    allowed_markets: Array<string>;
    benchmark_market?: string | null;
    benchmark_symbol?: string | null;
    effective_from: string;
    max_cash_weight: number | string;
    max_position_weight: number | string;
    max_turnover: number | string;
    min_cash_weight: number | string;
    min_trade_weight: number | string;
    name?: string;
    portfolio_id: string;
    rationale?: string | null;
    transaction_costs?: Array<OpenApiSchemas["TransactionCostProfile-Input"]> | null;
  };
  "InvestmentPolicyRead": {
    allowed_markets: Array<string>;
    benchmark_instrument_id: string | null;
    benchmark_market: string | null;
    benchmark_symbol: string | null;
    created_at: string;
    effective_from: string;
    id: string;
    max_cash_weight: string;
    max_position_weight: string;
    max_turnover: string;
    min_cash_weight: string;
    min_trade_weight: string;
    name: string;
    portfolio_id: string;
    rationale: string | null;
    status: string;
    transaction_costs: Array<OpenApiSchemas["TransactionCostProfile-Output"]>;
    updated_at: string;
    user_id: string;
    version: number;
  };
  "JobRunRead": {
    attempt: number;
    cancel_requested_at: string | null;
    created_at: string;
    current_step: string | null;
    domain_run_id: string | null;
    error_code: string | null;
    error_message: string | null;
    finished_at: string | null;
    heartbeat_at: string | null;
    id: string;
    job_type: string;
    max_attempts: number;
    progress: number;
    queue: string;
    queued_at: string;
    result: Record<string, unknown> | null;
    started_at: string | null;
    status: string;
    steps: Array<OpenApiSchemas["JobStepRead"]>;
    updated_at: string;
  };
  "JobStatus": "queued" | "running" | "succeeded" | "failed" | "cancelled" | "timed_out";
  "JobStepRead": {
    attempt: number;
    created_at: string;
    error_message: string | null;
    finished_at: string | null;
    id: string;
    name: string;
    progress: number;
    sequence: number;
    started_at: string | null;
    status: string;
    updated_at: string;
  };
  "JobType": "data_sync" | "python_backtest" | "python_parameter_scan" | "python_vectorized_scan" | "python_strategy_validation" | "quant_data_build" | "quant_model_train" | "quant_qlib_workflow" | "quant_backtest";
  "LeaseRead": {
    acquired_at: string;
    expires_at: string;
    heartbeat_at: string;
    token_hash: string;
    worker_ref: string;
  };
  "LedgerSnapshotCapture": {
    portfolio_id: string;
    snapshot_date: string;
  };
  "LedgerSnapshotRead": {
    account_count: number;
    base_currency: string;
    created_at: string;
    data_lineage: Record<string, unknown>;
    fx_rate_count: number;
    generation: number;
    id: string;
    input_hash: string;
    lot_count: number;
    model_version: string;
    portfolio_id: string;
    position_count: number;
    snapshot_date: string;
    status: string;
  };
  "LogLevel": "DEBUG" | "INFO" | "WARNING" | "ERROR";
  "LoginRequest": {
    email: string;
    password: string;
  };
  "LogoutRequest": {
    refresh_token: string;
  };
  "LogoutResponse": {
    message: string;
    revoked: boolean;
  };
  "MarketActivityPointRead": {
    advance_ratio: number;
    amount_cny: number;
    benchmark_return: number | null;
    mean_amount_20_cny: number | null;
    price_volume: "expanded_up" | "expanded_down" | "contracted_up" | "contracted_down" | "neutral" | null;
    trade_date: string;
    volume_band: "very_low" | "low" | "normal" | "high" | "very_high" | null;
    vr20: number | null;
    vr20_percentile_60: number | null;
  };
  "MarketActivityRead": {
    industry?: OpenApiSchemas["IndustryActivityRead"] | null;
    industry_status: "loading" | "ok" | "incomplete" | "unconfigured" | "unavailable";
    rows: Array<OpenApiSchemas["MarketActivityPointRead"]>;
    status: "loading" | "ok" | "incomplete" | "unconfigured" | "unavailable";
    target_date?: string | null;
    trading_days: Array<string>;
  };
  "MarketBenchmarkRead": {
    close: number | null;
    focus: string;
    group: "market" | "size" | "style";
    name: string;
    previous_close: number | null;
    recent_closes: Array<number>;
    source: "TuShare" | "Wind";
    status: "ok" | "delayed" | "empty" | "unavailable" | "unconfigured";
    symbol: string;
    trade_date: string | null;
  };
  "MarketBreadthHistoryRead": {
    benchmark: Array<OpenApiSchemas["BreadthBenchmarkPointRead"]>;
    benchmark_symbol: "000985.CSI" | "000300.SH";
    rows: Array<OpenApiSchemas["MarketBreadthPointRead"]>;
    status: "loading" | "ok" | "incomplete" | "unconfigured" | "unavailable";
    target_date: string | null;
    trading_days: Array<string>;
  };
  "MarketBreadthPointRead": {
    above_ma: Record<string, OpenApiSchemas["BreadthShareRead"]>;
    advance_ratio: number;
    advance_ratio_5: number | null;
    breadth_change_20_5: number | null;
    down: number;
    extremes: Record<string, OpenApiSchemas["BreadthExtremesRead"]>;
    flat: number;
    suspended: number;
    trade_date: string;
    up: number;
  };
  "MarketBreadthRead": {
    available_sessions?: number;
    requested_sessions?: number;
    rows: Array<OpenApiSchemas["MarketBreadthPointRead"]>;
    source?: "TuShare";
    status: "loading" | "ok" | "incomplete" | "unconfigured" | "unavailable";
    target_date?: string | null;
    trading_days?: Array<string>;
  };
  "MarketCalendarRead": {
    id: string;
    is_open: boolean;
    note: string | null;
    trade_date: string;
  };
  "MarketChartHistoryRead": {
    next_before?: string | null;
    query_hash: string;
    reference: OpenApiSchemas["FixedDataReferenceRead"];
    rows: Array<OpenApiSchemas["MarketChartRowRead"]>;
    symbol: string;
  };
  "MarketChartRead": {
    query_hash: string;
    reference: OpenApiSchemas["FixedDataReferenceRead"];
    rows: Array<OpenApiSchemas["MarketChartRowRead"]>;
    symbol: string;
  };
  "MarketChartRowRead": {
    amount: number | null;
    close: number | null;
    high: number | null;
    low: number | null;
    open: number | null;
    price_momentum_5: number | null;
    rsi_20: number | null;
    sma_20: number | null;
    sma_5: number | null;
    trade_date: string;
    trend?: OpenApiSchemas["MarketTrendPointRead"] | null;
    volume: number | null;
  };
  "MarketCoreFactorDefinitionRead": {
    id: string;
    label: string;
    priority: "P0" | "P1";
    scope: "market" | "industry";
    sessions: number;
    source: string;
    unit: "return" | "per_day" | "ratio" | "decimal" | "points" | "multiple";
  };
  "MarketCoreFactorRead": {
    definition: OpenApiSchemas["MarketCoreFactorDefinitionRead"];
    observed: number;
    required: number;
    status: "available" | "missing" | "invalid";
    value: number | null;
  };
  "MarketCoreFactorsRead": {
    blocking_factors: Array<string>;
    factors: Array<OpenApiSchemas["MarketCoreFactorRead"]>;
    industries: Array<OpenApiSchemas["IndustryCoreFactorsRead"]>;
    quality_passed: boolean;
    version: string;
  };
  "MarketCoreValueRead": {
    status: "available" | "missing" | "invalid";
    value: number | null;
  };
  "MarketDirectionComparisonRead": {
    name: string;
    symbol: string;
    trade_date: string | null;
    windows: Record<string, OpenApiSchemas["MarketReturnSpreadRead"]>;
  };
  "MarketDirectionRead": {
    comparisons: Array<OpenApiSchemas["MarketDirectionComparisonRead"]>;
    rows: Array<OpenApiSchemas["MarketDirectionRowRead"]>;
    status: "loading" | "ok" | "unavailable";
    trade_date?: string | null;
  };
  "MarketDirectionRowRead": {
    kind: "index" | "equal-weight";
    name: string;
    segment?: "benchmark" | "sector";
    source: "TuShare" | "Wind" | "WealthQuant";
    status: "ok" | "delayed" | "empty" | "unavailable" | "unconfigured";
    symbol: string;
    trade_date: string | null;
    trend: OpenApiSchemas["MarketTrendPointRead"] | null;
  };
  "MarketEnvironmentEvidenceRead": {
    acc?: number | null;
    advance_ratio5: number | null;
    breadth20: number | null;
    breadth60: number | null;
    breadth_change5: number | null;
    covered_industries: number;
    er20: number | null;
    high_low_balance20: number | null;
    leaders: Array<OpenApiSchemas["MarketEnvironmentIndustryRead"]>;
    low_change5?: number | null;
    ma20?: number | null;
    ma60?: number | null;
    ma_crosses20?: number | null;
    premium?: number | null;
    premium_positive?: number | null;
    previous_drawdown?: number | null;
    r2_20: number | null;
    repair_sectors?: Array<string>;
    return120: number | null;
    return20?: number | null;
    return250: number | null;
    return60: number | null;
    rising_industry_ratio: number | null;
    sector_turnover?: number | null;
    slope20: number | null;
    slope5: number | null;
    slope60: number | null;
    vr20: number | null;
    weighted_slope20?: number | null;
    weighted_slope60?: number | null;
  };
  "MarketEnvironmentExampleRead": {
    checks: Record<string, boolean | null>;
    focus: Array<"A" | "B" | "C" | "D" | "E">;
    hypothesis: "M2" | "M4" | null;
    id: "defensive_divergence" | "technology_rebound" | "communication_leadership";
    industries: Array<OpenApiSchemas["MarketExampleIndustryRead"]>;
    market: "M0" | "M1" | "M2" | "M3" | "M4" | "M5";
    metrics: Array<OpenApiSchemas["MarketExampleMetricRead"]>;
    opportunities: OpenApiSchemas["MarketOpportunitiesRead"];
    reason: "confirmed" | "missing" | "conflict" | "undecided";
    risk: "low" | "normal" | "high" | "veto" | "unknown";
    rule_market: "M0" | "M1" | "M2" | "M3" | "M4" | "M5";
  };
  "MarketEnvironmentIndustryRead": {
    above_ma20: number | null;
    amount_share_change5?: number | null;
    name: string;
    relative20: number | null;
    return20: number | null;
    slope20?: number | null;
    symbol: string;
    top5_persistence: number | null;
  };
  "MarketEnvironmentRead": {
    engine_version?: string | null;
    model_version?: string | null;
    state?: OpenApiSchemas["MarketEnvironmentStateRead"] | null;
    status: "loading" | "ok" | "incomplete" | "unconfigured" | "unavailable";
    trade_date?: string | null;
  };
  "MarketEnvironmentStateRead": {
    checks?: Record<string, Record<string, boolean | null>>;
    core_factors?: OpenApiSchemas["MarketCoreFactorsRead"] | null;
    cross_check?: "aligned" | "divergent" | "mixed" | "unknown" | null;
    evidence: OpenApiSchemas["MarketEnvironmentEvidenceRead"];
    long_term: "up" | "range" | "down" | "unknown";
    market: "M0" | "M1" | "M2" | "M3" | "M4" | "M5";
    matches: Array<"M0" | "M1" | "M2" | "M3" | "M4" | "M5">;
    missing: Array<"trend" | "quality" | "breadth" | "activity" | "structure" | "sentiment" | "risk">;
    opportunities?: OpenApiSchemas["MarketOpportunitiesRead"] | null;
    range_state?: "M3a" | "M3b" | "M3c" | null;
    reason: "confirmed" | "missing" | "conflict" | "undecided";
    rebound_stage?: "decline" | "exhaustion" | "repair" | "expansion" | "fade" | null;
    risk: "low" | "normal" | "high" | "veto" | "unknown";
    risk_triggers: Array<string>;
    route: OpenApiSchemas["MarketResearchRouteRead"];
    sentiment: "ice" | "repair" | "ferment" | "climax" | "divergence" | "retreat" | "mixed" | null;
    swing: "broad_up" | "structural_up" | "range" | "rebound" | "down" | "unknown";
    transition?: OpenApiSchemas["MarketTransitionRead"] | null;
  };
  "MarketEqualWeightRead": {
    analytics?: OpenApiSchemas["MarketPriceAnalyticsRead"] | null;
    pending_date: string | null;
    rows: Array<OpenApiSchemas["EqualWeightPointRead"]>;
    start_date: string;
    status: "ok" | "loading" | "incomplete" | "unconfigured";
  };
  "MarketEquitySnapshotRead": {
    indicators_status?: "ok" | "empty" | "unavailable" | "permission" | "unconfigured" | null;
    items?: Record<string, OpenApiSchemas["MarketEquitySnapshotRow"]>;
    quotes_status?: "ok" | "empty" | "unavailable" | "permission" | "unconfigured" | null;
    source?: "TuShare";
    trade_date?: string | null;
  };
  "MarketEquitySnapshotRequest": {
    include?: "all" | "quotes" | "indicators";
    symbols: Array<string>;
    trade_date?: string | null;
  };
  "MarketEquitySnapshotRow": {
    amount_cny?: number | null;
    amplitude?: number | null;
    change_cny?: number | null;
    circ_mv?: number | null;
    close?: number | null;
    dv_ratio?: number | null;
    dv_ttm?: number | null;
    float_share?: number | null;
    free_share?: number | null;
    high?: number | null;
    low?: number | null;
    open?: number | null;
    pb?: number | null;
    pe?: number | null;
    pe_ttm?: number | null;
    previous_close?: number | null;
    ps?: number | null;
    ps_ttm?: number | null;
    return_ratio?: number | null;
    total_mv?: number | null;
    total_share?: number | null;
    turnover_rate?: number | null;
    turnover_rate_f?: number | null;
    volume_ratio?: number | null;
    volume_shares?: number | null;
  };
  "MarketExampleIndustryRead": {
    checks: Record<string, boolean | null>;
    name: string;
    relative20: number | null;
  };
  "MarketExampleMetricRead": {
    code: string;
    previous?: number | null;
    value: number | null;
  };
  "MarketHistoryPageRead": {
    analytics?: OpenApiSchemas["MarketPriceAnalyticsRead"] | null;
    kind: "index" | "stock" | "fund";
    next_before?: string | null;
    rows: Array<OpenApiSchemas["MarketMonitorBar"]>;
    source: "TuShare" | "Wind";
    status: "ok" | "delayed" | "empty" | "unavailable" | "unconfigured";
    symbol: string;
  };
  "MarketIndexRiskRead": {
    atr14_ratio: number | null;
    downside_volatility20: number | null;
    drawdowns: Record<string, number | null>;
    maximum_drawdown60?: number | null;
    regime: "low_vol_up" | "high_vol_up" | "low_vol_down" | "high_vol_down" | "flat" | null;
    return20: number | null;
    volatility20: number | null;
    volatility_baseline: number | null;
  };
  "MarketInstrumentMatchRead": {
    category?: string | null;
    kind: "index" | "stock" | "fund";
    listing_board?: OpenApiSchemas["StockListingBoard"] | null;
    name: string;
    symbol: string;
  };
  "MarketInstrumentSearchRead": {
    items: Array<OpenApiSchemas["MarketInstrumentMatchRead"]>;
    status: "ok" | "partial" | "unconfigured" | "unavailable";
  };
  "MarketIntradayCheckpointRead": {
    point?: OpenApiSchemas["MarketIntradayPointRead"] | null;
    slot: string;
    status: "awaiting" | "observed" | "missing" | "unverified" | "closed";
  };
  "MarketIntradayIndustryRead": {
    code: string;
    constituents: number;
    name: string;
    return_ratio: number;
  };
  "MarketIntradayPointRead": {
    advance_ratio: number;
    amount_cny: number | null;
    breadth20: number | null;
    breadth20_sample: number;
    comparable_sessions: number;
    extreme_down_ratio: number;
    leaders: Array<OpenApiSchemas["MarketIntradayIndustryRead"]>;
    observed_at: string;
    stocks: number;
    trade_date: string;
    vr20_same_time: number | null;
  };
  "MarketIntradayRead": {
    checkpoints: Array<OpenApiSchemas["MarketIntradayCheckpointRead"]>;
    status: "ready" | "closed" | "unconfigured" | "unavailable";
    trade_date: string;
  };
  "MarketMonitorBar": {
    amount?: number | null;
    close: number;
    high: number;
    low: number;
    open: number;
    previous_close: number | null;
    trade_date: string;
    trend?: OpenApiSchemas["MarketTrendPointRead"] | null;
    volume: number | null;
  };
  "MarketMonitorRead": {
    checked_at: string;
    items: Array<OpenApiSchemas["MarketBenchmarkRead"]>;
    trade_date: string | null;
  };
  "MarketMonitorSeries": {
    analytics?: OpenApiSchemas["MarketPriceAnalyticsRead"] | null;
    kind: "index" | "stock" | "fund";
    rows: Array<OpenApiSchemas["MarketMonitorBar"]>;
    source: "TuShare" | "Wind";
    status: "ok" | "delayed" | "empty" | "unavailable" | "unconfigured";
    symbol: string;
  };
  "MarketOpportunitiesRead": {
    metrics: Record<string, number | null>;
    priorities: Array<"A" | "B" | "C" | "D" | "E">;
    rows: Array<OpenApiSchemas["StrategyOpportunityRead"]>;
    source: "close" | "simulation";
    summary: "priorities" | "observe" | "inactive" | "pending" | "veto";
    version: string;
  };
  "MarketPriceAnalyticsRead": {
    maximum_drawdown_60: number | null;
    momentum_20: number | null;
    momentum_5: number | null;
    momentum_60: number | null;
    rsi_20: number | null;
    volatility_20: number | null;
  };
  "MarketRead": {
    code: string;
    country_code: string | null;
    currency: string;
    exchanges?: Array<OpenApiSchemas["ExchangeRead"]>;
    id: string;
    name: string;
    timezone: string;
  };
  "MarketReferenceRead": {
    code: string;
    country_code: string | null;
    currency: string;
    id: string;
    name: string;
    timezone: string;
  };
  "MarketResearchRouteRead": {
    allowed: Array<"A" | "B" | "C" | "D" | "E">;
    candidates: Array<"A" | "B" | "C" | "D" | "E">;
    directives?: Array<"A" | "B" | "C" | "D" | "E" | "OBSERVE_ONLY">;
    mode: "research" | "review" | "observe" | "blocked" | "pending";
  };
  "MarketReturnSpreadRead": {
    benchmark_return: number;
    equal_weight_return: number;
    opposite_directions: boolean;
    spread: number;
    start_date: string;
  };
  "MarketRiskPointRead": {
    index: OpenApiSchemas["MarketIndexRiskRead"];
    status: "normal" | "review" | "veto" | "insufficient";
    stocks: OpenApiSchemas["MarketStockRiskRead"];
    trade_date: string;
    triggers: Array<"limit_down" | "extreme_down" | "gap_correlation" | "drawdown" | "high_vol_down" | "missing">;
  };
  "MarketRiskRead": {
    benchmark_symbol?: "000985.CSI";
    rows: Array<OpenApiSchemas["MarketRiskPointRead"]>;
    rules?: OpenApiSchemas["MarketRiskRulesRead"] | null;
    status: "loading" | "ok" | "incomplete" | "unconfigured" | "unavailable";
    target_date?: string | null;
  };
  "MarketRiskRulesRead": {
    correlation: number;
    correlation_coverage: number;
    drawdown60: number;
    extreme_down_ratio: number;
    extreme_return_cutoff: number;
    gap_down_cutoff: number;
    gap_down_ratio: number;
    limit_coverage: number;
    limit_down_ratio: number;
  };
  "MarketRuleRead": {
    effective_from: string;
    effective_to: string | null;
    exchange: OpenApiSchemas["ExchangeRead"] | null;
    id: string;
    rule_code: string;
    rules: Record<string, unknown>;
  };
  "MarketSentimentPointRead": {
    atypical_limit: number;
    groups: Record<string, OpenApiSchemas["SentimentCountsRead"]>;
    missing_limit: number;
    phase: OpenApiSchemas["SentimentPhaseRead"] | null;
    suspended: number;
    trade_date: string;
    unusable_quote: number;
  };
  "MarketSentimentRead": {
    rows: Array<OpenApiSchemas["MarketSentimentPointRead"]>;
    status: "loading" | "ok" | "incomplete" | "unconfigured" | "unavailable";
    target_date?: string | null;
    trading_days: Array<string>;
  };
  "MarketSessionRead": {
    end_time: string;
    id: string;
    name: string;
    order: number;
    start_time: string;
  };
  "MarketShock-Input": {
    market: string;
    shock: number | string;
  };
  "MarketShock-Output": {
    market: string;
    shock: string;
  };
  "MarketStockBoardRead": {
    disclosures?: Array<OpenApiSchemas["StockRankRowRead"]> | null;
    quotes?: OpenApiSchemas["StockQuoteBoardsRead"] | null;
    source?: "TuShare";
    status: "ok" | "pending" | "unconfigured" | "unavailable" | "out_of_range";
    trade_date?: string | null;
    trading_days: Array<string>;
  };
  "MarketStockRiskRead": {
    correlation20: number | null;
    correlation_eligible: number;
    eligible: number;
    extreme_down: number;
    extreme_down_ratio: number | null;
    gap_down_ratio: number | null;
    gap_eligible: number;
    gap_median: number | null;
    gap_p05: number | null;
    gap_p95: number | null;
    limit_down: number;
    limit_down_ratio: number | null;
    limit_eligible: number;
  };
  "MarketStructureRead": {
    industries: OpenApiSchemas["SectorGroupRead"];
    rank_dates: Array<string>;
    reference_returns: Record<string, number | null>;
    status: "loading" | "ok" | "incomplete" | "unconfigured" | "unavailable";
    styles: Array<OpenApiSchemas["MarketStyleRead"]>;
    themes: OpenApiSchemas["SectorGroupRead"];
    trade_date?: string | null;
  };
  "MarketStyleRead": {
    first_name: string;
    first_symbol: string;
    key: string;
    name: string;
    second_name: string;
    second_symbol: string;
    windows: Record<string, OpenApiSchemas["StyleWindowRead"]>;
  };
  "MarketTransitionRead": {
    broad_entry_breadth20: number;
    broad_exit_breadth20: number;
    candidate: "M0" | "M1" | "M2" | "M3" | "M4" | "M5" | null;
    candidate_days: number;
    confirmation_days: number;
    daily: "M0" | "M1" | "M2" | "M3" | "M4" | "M5";
    previous: "M0" | "M1" | "M2" | "M3" | "M4" | "M5";
    reason: "stable" | "confirming" | "confirmed" | "hysteresis" | "missing";
    risk_override: boolean;
    version: string;
  };
  "MarketTrendPointRead": {
    acceleration: number | null;
    acceleration_regime: string | null;
    efficiency_ratio: Record<string, number | null>;
    ma_alignment: string | null;
    ma_repair: boolean | null;
    moving_averages: Record<string, number | null>;
    regression_r2: Record<string, number | null>;
    slope_regime: string | null;
    slopes: Record<string, number | null>;
  };
  "MarketValidationDecision": {
    environment: Record<string, unknown>;
    event_surprise?: number | null;
    known_at: string;
    targets: Record<string, Record<string, unknown>>;
    trade_date: string;
  };
  "MarketValidationEntitlement": {
    asset_id: string;
    cash_per_share: number | string;
    event_id: string;
    ex_date: string;
    listing_date?: string | null;
    payment_date?: string | null;
    record_date: string;
    shares_per_share: number | string;
  };
  "MarketValidationExit": {
    action: "cash_exchange" | "cancel";
    asset_id: string;
    available_on: string;
    cash_per_unit?: number | string;
    effective_on: string;
    evidence: string;
    instruction_id: string;
    payment_on?: string | null;
  };
  "MarketValidationExperimentRead": {
    code: "A" | "B" | "C" | "D" | "E";
    curve: Array<OpenApiSchemas["MarketValidationPointRead"]>;
    improved_windows: number;
    metrics: OpenApiSchemas["MarketValidationMetricsRead"];
    sensitivity: Array<OpenApiSchemas["MarketValidationParameterRead"]>;
    verdict: "baseline" | "insufficient" | "unstable" | "supported";
    windows: Array<OpenApiSchemas["MarketValidationWindowRead"]>;
  };
  "MarketValidationInput": {
    corporate_actions: Array<OpenApiSchemas["MarketValidationEntitlement"]>;
    decisions: Array<OpenApiSchemas["MarketValidationDecision"]>;
    execution: Array<OpenApiSchemas["MarketValidationQuote"]>;
    exit_actions: Array<OpenApiSchemas["MarketValidationExit"]>;
    schema_version: "wealth-os.market-validation-input/v1";
    securities: Array<OpenApiSchemas["MarketValidationSecurity"]>;
    sessions: Array<string>;
    sources: OpenApiSchemas["MarketValidationSources"];
  };
  "MarketValidationMetricsRead": {
    attempts: number;
    average_cash: number;
    calmar: number | null;
    fees_cny: number;
    filled_orders: number;
    longest_loss_streak: number | null;
    max_drawdown: number | null;
    missed_good_days: number | null;
    net_return: number | null;
    return_per_exposure: number | null;
    sharpe: number | null;
    switch_rate: number;
    switches: number;
    unfilled_rate: number | null;
    unproductive_trade_rate: number | null;
    unresolved_days: number;
  };
  "MarketValidationOptions": {
    baseline?: "A" | "B" | "C" | "D" | "E";
    commission_rate?: number;
    gap_sessions?: number;
    good_day_return?: number;
    initial_cash?: number;
    minimum_commission?: number;
    participation?: number;
    sell_tax_rate?: number;
    slippage_bps?: number;
    test_sessions?: number;
    train_sessions?: number;
  };
  "MarketValidationParameterRead": {
    metrics: OpenApiSchemas["MarketValidationMetricsRead"];
    variant: number;
  };
  "MarketValidationPointRead": {
    net_value: number | null;
    trade_date: string;
  };
  "MarketValidationQuote": {
    buy_usable: boolean;
    close: number | null;
    date: string;
    down_limit: number | null;
    limit_rule: "restricted" | "unrestricted" | "closed" | "delisted";
    mark_usable: boolean;
    open: number | null;
    sell_usable: boolean;
    symbol: string;
    up_limit: number | null;
    volume_shares: number;
  };
  "MarketValidationRead": {
    configuration: OpenApiSchemas["MarketValidationOptions"];
    excluded_tail: number;
    experiments: Array<OpenApiSchemas["MarketValidationExperimentRead"]>;
    input_sha256: string;
    risk_veto_days: number;
    sources: OpenApiSchemas["MarketValidationSources"];
    version: string;
  };
  "MarketValidationRequest": {
    baseline?: "A" | "B" | "C" | "D" | "E";
    commission_rate?: number;
    evidence: OpenApiSchemas["MarketValidationInput"];
    gap_sessions?: number;
    good_day_return?: number;
    initial_cash?: number;
    minimum_commission?: number;
    participation?: number;
    sell_tax_rate?: number;
    slippage_bps?: number;
    test_sessions?: number;
    train_sessions?: number;
  };
  "MarketValidationSecurity": {
    delist_on: string | null;
    list_on: string;
    symbol: string;
  };
  "MarketValidationSources": {
    calendar: string;
    corporate_actions: string;
    environment: string;
    execution: string;
    lifecycle: string;
    targets: string;
    universe: string;
  };
  "MarketValidationWindowRead": {
    metrics: OpenApiSchemas["MarketValidationMetricsRead"];
    selected: number;
    test_end: string;
    test_start: string;
    train_end: string;
    train_start: string;
  };
  "MistakeReviewCreate": {
    description: string;
    mistake_type: string;
    occurred_on: string;
    portfolio_id: string;
    prevention?: string | null;
    root_cause?: string | null;
    severity: string;
    trade_review_id?: string | null;
  };
  "MistakeReviewRead": {
    created_at: string;
    description: string;
    id: string;
    mistake_type: string;
    occurred_on: string;
    portfolio_id: string;
    prevention: string | null;
    root_cause: string | null;
    severity: string;
    trade_review_id: string | null;
    updated_at: string;
    user_id: string;
  };
  "ModelBaselineCreate": {
    expected_snapshot_hash: string;
  };
  "ModelBaselineDispatchRead": {
    reused: boolean;
    run_id: string;
    status: OpenApiSchemas["ProgramRunStatus"];
  };
  "ModelComparisonCreate": {
    baseline_validation_id: string;
    candidate_validation_id: string;
    expected_comparison_hash: string;
  };
  "ModelComparisonListItem": {
    baseline_validation_id: string;
    candidate_validation_id: string;
    created_at: string;
    id: string;
  };
  "ModelComparisonPage": {
    items: Array<OpenApiSchemas["ModelComparisonListItem"]>;
    next_cursor: string | null;
  };
  "ModelComparisonPair": {
    baseline_validation_id: string;
    candidate_validation_id: string;
  };
  "ModelComparisonPreview": {
    baseline: OpenApiSchemas["ModelComparisonSide"];
    candidate: OpenApiSchemas["ModelComparisonSide"];
    comparison_hash: string;
    contract?: "wealth-os.model-comparison/v1";
    differences: Array<"dataset" | "label_features" | "source" | "split" | "holdout" | "validation_members" | "paired_coverage" | "same_model_spec">;
  };
  "ModelComparisonRead": {
    baseline: OpenApiSchemas["ModelComparisonSide"];
    candidate: OpenApiSchemas["ModelComparisonSide"];
    comparison_hash: string;
    contract?: "wealth-os.model-comparison/v1";
    created_at: string;
    differences: Array<"dataset" | "label_features" | "source" | "split" | "holdout" | "validation_members" | "paired_coverage" | "same_model_spec">;
    id: string;
    reused?: boolean;
  };
  "ModelComparisonRunOption": {
    alpha: number;
    created_at: string;
    experiment_name: string;
    run_id: string;
  };
  "ModelComparisonRunPage": {
    items: Array<OpenApiSchemas["ModelComparisonRunOption"]>;
    next_cursor: string | null;
  };
  "ModelComparisonSide": {
    cost_evidence?: "unavailable";
    experiment_id: string;
    experiment_name: string;
    parameters: OpenApiSchemas["RidgeParameters"];
    random_seed: number;
    receipt: OpenApiSchemas["ModelExperimentReceipt"];
    report: OpenApiSchemas["ModelDevelopmentValidation"];
    validation_artifact_hash: string;
    validation_manifest_hash: string;
    validation_run_id: string;
  };
  "ModelDecisionCommand": {
    action: "adopt" | "pause" | "retire" | "rollback";
    comparison_id?: string | null;
    expected_revision: number;
    reason: string;
    side?: "baseline" | "candidate" | null;
    target_adoption_id?: string | null;
  };
  "ModelDecisionPage": {
    current: OpenApiSchemas["ModelDecisionRead"] | null;
    items: Array<OpenApiSchemas["ModelDecisionRead"]>;
    next_before: number | null;
  };
  "ModelDecisionRead": {
    action: "adopt" | "pause" | "retire" | "rollback";
    binding: OpenApiSchemas["StrategyModelBinding"];
    created_at: string;
    id: string;
    reason: string;
    revision: number;
    status: "active" | "paused" | "retired";
  };
  "ModelDevelopmentValidation": {
    baseline_artifact_hash: string;
    baseline_run_id: string;
    contract?: "wealth-os.model-development-validation/v1";
    experiment_snapshot_hash: string;
    feature_fields: Array<string>;
    history_mode: string;
    label: "forward_adjusted_return_1d";
    labeled_validation_dataset_id: string;
    leakage_audit: OpenApiSchemas["ValidationLeakageAudit"];
    locked_test: OpenApiSchemas["ExperimentPartition"];
    model_hash: string;
    prediction_dataset_id: string;
    prediction_hash: string;
    reliability_status?: "insufficient_evidence";
    session_metrics: Array<OpenApiSchemas["ValidationSessionMetric"]>;
    split_plan_hash: string;
    training: OpenApiSchemas["ExperimentPartition"];
    validation: OpenApiSchemas["ExperimentPartition"];
  };
  "ModelExperimentCreate": {
    expected_snapshot_hash: string;
    plan: OpenApiSchemas["ModelExperimentPlan"];
  };
  "ModelExperimentListItem": {
    created_at: string;
    id: string;
    name: string;
  };
  "ModelExperimentPage": {
    items: Array<OpenApiSchemas["ModelExperimentListItem"]>;
    next_cursor: string | null;
  };
  "ModelExperimentPlan": {
    algorithm: "ridge";
    dataset: OpenApiSchemas["DatasetChoice"];
    label: "forward_adjusted_return_1d";
    name: string;
    objective: string;
    parameters: OpenApiSchemas["RidgeParameters"];
    random_seed: number;
    windows: OpenApiSchemas["ExperimentWindows"];
  };
  "ModelExperimentPreview": {
    configuration_hash: string;
    dataset_name: string;
    plan: OpenApiSchemas["ModelExperimentPlan"];
    receipt: OpenApiSchemas["ModelExperimentReceipt"];
    snapshot_hash: string;
  };
  "ModelExperimentRead": {
    configuration_hash: string;
    created_at: string;
    dataset_name: string;
    id: string;
    plan: OpenApiSchemas["ModelExperimentPlan"];
    receipt: OpenApiSchemas["ModelExperimentReceipt"];
    reused?: boolean;
    snapshot_hash: string;
  };
  "ModelExperimentReceipt": {
    calendar_hash: string;
    dataset_as_of: string;
    dataset_id: string;
    dataset_snapshot_id: string;
    feature_fields: Array<string>;
    history_mode: string;
    holdout_membership_hash: string;
    holdout_scope_reference: string;
    implementation_reference: string;
    label_definition_hash: string;
    model_spec_hash: string;
    protocol_hash: string;
    provider: "wealth_quant.builtin_linear";
    purged_training_samples: number;
    source_identity: string;
    split_plan_hash: string;
    split_spec_hash: string;
    test: OpenApiSchemas["ExperimentPartition"];
    training: OpenApiSchemas["ExperimentPartition"];
    validation: OpenApiSchemas["ExperimentPartition"];
  };
  "ModelResultReference": {
    artifact_hash: string;
    byte_count: number;
    kind: "diagnostics";
    locator: string;
    manifest_hash: string;
    media_type: "application/json";
  };
  "ModelValidationCreate": {
    baseline_artifact_hash: string;
  };
  "MonthlyReviewGenerate": {
    month: number;
    portfolio_id: string;
    year: number;
  };
  "MonthlyReviewRead": {
    action_items: Array<string>;
    attribution_summary: Record<string, unknown>;
    created_at: string;
    id: string;
    mistake_summary: Record<string, unknown>;
    month: number;
    performance_summary: Record<string, unknown>;
    portfolio_id: string;
    summary: string | null;
    updated_at: string;
    user_id: string;
    year: number;
  };
  "NewsArticleRead": {
    canonical_url: string | null;
    content_hash: string;
    event_type: string;
    id: string;
    importance: number;
    instrument_links: Array<OpenApiSchemas["NewsInstrumentLinkRead"]>;
    published_at: string;
    source: OpenApiSchemas["NewsSourceRead"];
    source_document: OpenApiSchemas["SourceDocumentRead"];
    summary: string | null;
    title: string;
  };
  "NewsInstrumentLinkRead": {
    market: string;
    symbol: string;
  };
  "NewsSourceRead": {
    code: string;
    id: string;
    name: string;
    source_type: string;
  };
  "OpeningFactCreate": {
    available_cash: number | string;
    cash_balance: number | string;
    effective_on: string;
    expected_version: number;
    holdings: Array<OpenApiSchemas["OpeningHolding"]>;
    reason: string;
    source_reference: string;
  };
  "OpeningFactRead": {
    account_id: string;
    available_cash: string;
    cash_balance: string;
    currency: string;
    effective_on: string;
    holdings: Array<OpenApiSchemas["OpeningHoldingRead"]>;
    id: string;
    previous_id: string | null;
    reason: string;
    recorded_at: string;
    source_reference: string;
    version: number;
  };
  "OpeningHistory": {
    items: Array<OpenApiSchemas["OpeningFactRead"]>;
    next_before: number | null;
  };
  "OpeningHolding": {
    available_quantity: number | string;
    lots: Array<OpenApiSchemas["OpeningLot-Input"]>;
    market: string;
    quantity: number | string;
    reference_price: number | string;
    symbol: string;
  };
  "OpeningHoldingRead": {
    available_quantity: string;
    instrument_id: string;
    instrument_name: string;
    lots: Array<OpenApiSchemas["OpeningLot-Output"]>;
    market: string;
    quantity: string;
    reference_price: string;
    symbol: string;
  };
  "OpeningLot-Input": {
    cost_basis: number | string;
    opened_on: string;
    quantity: number | string;
  };
  "OpeningLot-Output": {
    cost_basis: string;
    opened_on: string;
    quantity: string;
  };
  "OpportunityFactorRead": {
    factor: "medium_trend" | "momentum" | "quality" | "breadth" | "breadth_repair" | "sector_persistence" | "acceleration" | "short_profit" | "event_surprise";
    value: number | null;
    weight: number;
  };
  "OrderCancelRequest": {
    reason: string;
  };
  "OrderPlanApproveRequest": {
    account_id: string;
    broker_type?: "simulated";
    environment?: "sandbox";
    idempotency_key: string;
    warn_reason?: string | null;
  };
  "OrderPlanCreate": {
    limit_price?: number | string | null;
    market: string;
    order_type: "limit" | "market";
    portfolio_id: string;
    quantity: number | string;
    side: "buy" | "sell";
    source_id?: string | null;
    source_type?: string;
    symbol: string;
  };
  "OrderPlanRead": {
    approved_at: string | null;
    cost_model_version: string;
    cost_profile: Record<string, unknown>;
    created_at: string;
    dataset_query_summary: Record<string, unknown>;
    dataset_read_mode: string;
    dataset_release_id: string | null;
    dataset_snapshot_id: string | null;
    estimated_amount: string;
    estimated_commission: string;
    estimated_execution_price: string;
    estimated_fee: string;
    estimated_fee_breakdown: Array<Record<string, unknown>>;
    estimated_gross_amount: string;
    estimated_net_cash_effect: string;
    estimated_slippage: string;
    estimated_tax: string;
    id: string;
    instrument_id: string | null;
    limit_price: string | null;
    market: string;
    market_state_dataset_refs: Record<string, unknown>;
    order_type: string;
    ownership_allocation: Array<Record<string, unknown>>;
    planned_account_id: string | null;
    portfolio_id: string;
    quantity: string;
    rejected_at: string | null;
    risk_result_id: string | null;
    risk_status: string;
    side: string;
    source_id: string | null;
    source_type: string;
    status: string;
    submitted_at: string | null;
    symbol: string;
    updated_at: string;
    user_id: string;
    warn_reason: string | null;
  };
  "OrderPlanRejectRequest": {
    reason: string;
  };
  "OrderPlanRiskCheckRequest": {
    dataset_snapshot_id?: string | null;
    trade_date: string;
  };
  "OrderRead": {
    account_id: string;
    average_fill_price: string;
    broker_cancel_request_id: string | null;
    broker_last_event_at: string | null;
    broker_order_id: string | null;
    broker_status: string | null;
    broker_type: string;
    cancel_request_reason: string | null;
    cancel_requested_at: string | null;
    canceled_at: string | null;
    client_order_id: string;
    created_at: string;
    environment: string;
    filled_at: string | null;
    filled_quantity: string;
    id: string;
    idempotency_key: string;
    instrument_id: string | null;
    limit_price: string | null;
    market: string;
    order_plan_id: string;
    order_type: string;
    portfolio_id: string;
    quantity: string;
    rejection_reason: string | null;
    remaining_quantity: string;
    reservation_released_at: string | null;
    reservation_status: string;
    reserved_at: string | null;
    reserved_cash: string;
    reserved_quantity: string;
    side: string;
    status: string;
    submission_checked_at: string | null;
    submission_market_snapshot: Record<string, unknown>;
    submitted_at: string | null;
    symbol: string;
    updated_at: string;
    user_id: string;
  };
  "OutcomeCreate": {
    account_id: string;
    actions: Array<OpenApiSchemas["ImprovementActionCreate"]>;
    actual_valuation_id?: string | null;
    assessment: string;
    benchmark?: OpenApiSchemas["ReviewBenchmark"] | null;
    decision_evidence_hash: string;
    decision_id: string;
    difference?: string | null;
    evidence_hash: string;
    portfolio_id: string;
    replaces_id?: string | null;
    review: string;
    status: "completed" | "partial" | "not_executed" | "deviated";
    trades: Array<OpenApiSchemas["ReviewTradeRef"]>;
  };
  "OutcomeEvidence": {
    account_id: string;
    actual_valuation?: OpenApiSchemas["ReviewValuationEvidence"] | null;
    attribution?: OpenApiSchemas["ReviewAttribution"] | null;
    contract?: "wealth-os.decision-outcome-evidence/v1";
    decision: OpenApiSchemas["DecisionSummary"];
    decision_evidence_hash: string;
    decision_retired_at?: string | null;
    decision_risk_id: string;
    decision_valuation_hash: string;
    decision_valuation_id: string;
    portfolio_id: string;
    trades: Array<OpenApiSchemas["ReviewTradeEvidence"]>;
  };
  "OutcomePage": {
    items: Array<OpenApiSchemas["OutcomeSummary"]>;
    next_cursor?: string | null;
  };
  "OutcomePreview": {
    evidence: OpenApiSchemas["OutcomeEvidence"];
    evidence_hash: string;
  };
  "OutcomeRead": {
    actions: Array<OpenApiSchemas["ImprovementAction"]>;
    assessment: string;
    decision_id: string;
    difference: string | null;
    evidence: OpenApiSchemas["OutcomeEvidence"];
    evidence_hash: string;
    id: string;
    recorded_at: string;
    recorded_by: string;
    replaced_by_id?: string | null;
    replaces_id: string | null;
    reversed_posting_ids: Array<string>;
    review: string;
    status: "completed" | "partial" | "not_executed" | "deviated";
    superseded_at?: string | null;
  };
  "OutcomeSources": {
    account_id: string;
    actual_valuation_id?: string | null;
    benchmark?: OpenApiSchemas["ReviewBenchmark"] | null;
    decision_evidence_hash: string;
    decision_id: string;
    portfolio_id: string;
    trades: Array<OpenApiSchemas["ReviewTradeRef"]>;
  };
  "OutcomeSummary": {
    decision_id: string;
    id: string;
    recorded_at: string;
    status: "completed" | "partial" | "not_executed" | "deviated";
    superseded_at?: string | null;
  };
  "PerformanceAnalyticsPoint": {
    benchmark_close: string | null;
    benchmark_cumulative_return: string | null;
    benchmark_daily_return: string | null;
    cash_flow: string;
    cumulative_return: string;
    daily_return: string;
    drawdown: string;
    ending_equity: string;
    excess_cumulative_return: string | null;
    net_pnl: string;
    performance_date: string;
  };
  "PerformanceAnalyticsRead": {
    annualized_return: string | null;
    annualized_volatility: string | null;
    benchmark_instrument_id: string | null;
    benchmark_market: string | null;
    benchmark_observation_count: number;
    benchmark_policy_id: string | null;
    benchmark_policy_version: number | null;
    benchmark_return: string | null;
    benchmark_symbol: string | null;
    best_day_return: string | null;
    brinson_attribution: OpenApiSchemas["PerformanceBrinsonAttribution"];
    currency_attribution: Array<OpenApiSchemas["PerformanceDimensionAttribution"]>;
    current_drawdown: string;
    current_drawdown_duration_days: number;
    drawdown_peak_date: string | null;
    drawdown_recovery_date: string | null;
    drawdown_recovery_days: number | null;
    drawdown_trough_date: string | null;
    end: string;
    excess_return: string | null;
    excluded_observation_count: number;
    factor_attribution: OpenApiSchemas["PerformanceFactorAttribution"];
    findings: Array<string>;
    industry_attribution: Array<OpenApiSchemas["PerformanceDimensionAttribution"]>;
    information_ratio: string | null;
    market_attribution: Array<OpenApiSchemas["PerformanceDimensionAttribution"]>;
    maximum_drawdown: string;
    model_version: string;
    money_weighted_method: string;
    money_weighted_return: string | null;
    monthly_returns: Array<OpenApiSchemas["PerformanceMonthlyReturn"]>;
    net_external_cash_flow: string;
    observation_count: number;
    points: Array<OpenApiSchemas["PerformanceAnalyticsPoint"]>;
    portfolio_id: string;
    positive_day_ratio: string | null;
    start: string;
    status: string;
    top_5_positive_return_concentration: string | null;
    tracking_error: string | null;
    twr_return: string;
    worst_day_return: string | null;
    xirr: OpenApiSchemas["PerformanceXirrAnalysis"];
  };
  "PerformanceBenchmark": {
    end: OpenApiSchemas["BenchmarkPoint"];
    reference_id: string;
    start: OpenApiSchemas["BenchmarkPoint"];
    version_id: string;
  };
  "PerformanceBrinsonAttribution": {
    active_return: string | null;
    allocation_effect: string | null;
    benchmark_return: string | null;
    benchmark_symbol: string | null;
    classification_scheme: string;
    coverage_ratio: string;
    covered_observation_count: number;
    daily_points: Array<OpenApiSchemas["PerformanceBrinsonDailyPoint"]>;
    data_lineage: Record<string, unknown>;
    findings: Array<string>;
    industry_contributions: Array<OpenApiSchemas["PerformanceBrinsonIndustryContribution"]>;
    interaction_effect: string | null;
    methodology: string;
    model_version: string;
    observation_count: number;
    portfolio_return: string | null;
    reconciliation_difference: string | null;
    residual_effect: string | null;
    selection_effect: string | null;
    status: string;
  };
  "PerformanceBrinsonDailyPoint": {
    active_return: string | null;
    allocation_effect: string;
    benchmark_return: string | null;
    benchmark_weight_coverage: string;
    composition_date: string | null;
    industries: Record<string, Record<string, string>>;
    interaction_effect: string;
    performance_date: string;
    portfolio_return: string;
    portfolio_weight_coverage: string;
    residual_effect: string;
    selection_effect: string;
    status: string;
  };
  "PerformanceBrinsonIndustryContribution": {
    allocation_effect: string;
    industry: string;
    interaction_effect: string;
    observation_count: number;
    selection_effect: string;
    total_effect: string;
  };
  "PerformanceCashFlow": {
    amount: string;
    cash_flow_type: "deposit" | "withdrawal";
    occurred_at: string;
    row_number: number;
    source_row_hash: string;
  };
  "PerformanceCategoricalControlContribution": {
    activity_share: string | null;
    category_code: string;
    category_name: string;
    code: string;
    control_code: string;
    control_name: string;
    name: string;
    observation_count: number;
    return_contribution: string;
  };
  "PerformanceDailyRead": {
    attribution: Record<string, unknown>;
    attribution_type: string;
    beginning_equity: string;
    cash_flow: string;
    created_at: string;
    data_lineage: Record<string, unknown>;
    dataset_query_summary: Record<string, unknown>;
    dataset_read_mode: string;
    dataset_release_id: string | null;
    dataset_snapshot_id: string | null;
    ending_equity: string;
    fee: string;
    generation: number;
    id: string;
    input_hash: string;
    model_version: string;
    performance_date: string;
    portfolio_id: string;
    realized_pnl: string;
    return_rate: string;
    status: string;
    unrealized_pnl: string;
    updated_at: string;
  };
  "PerformanceDailyRebuild": {
    dataset_snapshot_id?: string | null;
    performance_date: string;
    portfolio_id: string;
  };
  "PerformanceDimensionAttribution": {
    fee: string;
    gross_pnl: string;
    gross_pnl_share: string | null;
    instrument_count: number;
    key: string;
    net_pnl: string;
    observation_count: number;
  };
  "PerformanceDividend": {
    actual_gross_cash: string;
    actual_tax: string;
    instrument_id: string;
    recorded_on: string;
    row_number: number;
    source_row_hash: string;
    symbol: string;
  };
  "PerformanceFactorAttribution": {
    attribution_mode: string;
    average_instrument_coverage_ratio: string | null;
    categorical_control_contributions: Array<OpenApiSchemas["PerformanceCategoricalControlContribution"]>;
    configured_observation_count: number;
    coverage_ratio: string;
    covered_observation_count: number;
    daily_points: Array<OpenApiSchemas["PerformanceFactorDailyPoint"]>;
    factor_contributions: Array<OpenApiSchemas["PerformanceFactorContribution"]>;
    findings: Array<string>;
    industry_contributions: Array<OpenApiSchemas["PerformanceFactorContribution"]>;
    intercept_contribution: string | null;
    methodology: string;
    model_releases: Array<OpenApiSchemas["PerformanceFactorModelRelease"]>;
    model_version: string;
    observation_count: number;
    reconciliation_difference: string | null;
    residual_contribution: string | null;
    status: string;
    total_linked_return: string | null;
    uncovered_observation_count: number;
  };
  "PerformanceFactorContribution": {
    activity_share: string | null;
    code: string;
    name: string;
    observation_count: number;
    return_contribution: string;
  };
  "PerformanceFactorDailyPoint": {
    categorical_control_return_contribution: string;
    factor_return_contribution: string;
    industry_return_contribution: string;
    instrument_coverage_ratio: string;
    intercept_return_contribution: string;
    performance_date: string;
    release_id: string | null;
    release_model_code: string | null;
    residual_return_contribution: string;
    status: string;
    total_return: string;
  };
  "PerformanceFactorModelRelease": {
    categorical_control_statuses: Record<string, unknown>;
    factor_return_model_version: string | null;
    id: string;
    industry_control_status: string;
    known_at: string;
    model_code: string;
    name: string;
    source_hash: string;
    used: boolean;
    version: string;
  };
  "PerformanceFacts": {
    batch_id: string;
    cash_flows: Array<OpenApiSchemas["PerformanceCashFlow"]>;
    dividends: Array<OpenApiSchemas["PerformanceDividend"]>;
    posting_id: string;
    statement_sha256: string;
    trades: Array<OpenApiSchemas["PerformanceTrade"]>;
  };
  "PerformanceMonthlyReturn": {
    cash_flow: string;
    month: number;
    net_pnl: string;
    observation_count: number;
    return_rate: string;
    year: number;
  };
  "PerformanceQuery": {
    account_id: string;
    benchmark_reference_id: string;
    benchmark_symbol: string;
    end_valuation_id: string;
    portfolio_id: string;
    start_valuation_id: string;
  };
  "PerformanceRead": {
    benchmark: OpenApiSchemas["PerformanceBenchmark"];
    end_at: string;
    facts: OpenApiSchemas["PerformanceFacts"];
    instrument_labels: Record<string, string>;
    query: OpenApiSchemas["PerformanceQuery"];
    result: OpenApiSchemas["PeriodPerformanceNative"];
    source_identity: string;
    start_at: string;
  };
  "PerformanceTrade": {
    commission: string;
    gross_amount: string;
    instrument_id: string;
    other_fee: string;
    price: string;
    quantity: string;
    row_number: number;
    side: "buy" | "sell";
    source_row_hash: string;
    symbol: string;
    tax: string;
    traded_at: string;
  };
  "PerformanceXirrAnalysis": {
    annualized_return: string | null;
    assumed_time_count: number;
    cash_flows: Array<OpenApiSchemas["PerformanceXirrCashFlow"]>;
    closing_fx_estimate_count: number;
    end_at: string | null;
    external_cash_flow_count: number;
    findings: Array<string>;
    model_version: string;
    period_days: string;
    precise_time_count: number;
    root_count: number;
    start_at: string | null;
    status: string;
    timing_coverage_ratio: string | null;
  };
  "PerformanceXirrCashFlow": {
    amount_base: string;
    currency: string;
    event_type: string;
    fx_rate: string;
    fx_rate_record_id: string | null;
    movement_id: string | null;
    movement_type: string | null;
    occurred_at: string;
    original_amount: string | null;
    timing_source: string;
  };
  "PeriodPerformanceNative": {
    base_currency: string;
    benchmark_price_return: string;
    dividend_tax: string;
    end_at: string;
    end_equity: string;
    end_valuation_hash: string;
    excess_return: string;
    gross_dividend: string;
    input_hash: string;
    market_and_trade_pnl: Record<string, string>;
    method: "modified_dietz_elapsed_time";
    net_external_flow: string;
    net_pnl: string;
    other_trading_fee: string;
    performance_hash: string;
    portfolio_return: string;
    schema_version: "wealth-quant.portfolio-period-performance/v1";
    start_at: string;
    start_equity: string;
    start_valuation_hash: string;
    trading_commission: string;
    trading_tax: string;
    weighted_capital: string;
  };
  "PortfolioAccountCreate": {
    currency: string;
    initial_cash: number | string;
    name: string;
  };
  "PortfolioAccountRead": {
    account_type: string;
    available_cash: string;
    cash_balance: string;
    created_at: string;
    currency: string;
    id: string;
    name: string;
    portfolio_id: string;
    updated_at: string;
  };
  "PortfolioInput": {
    as_of: string;
    cash?: Record<string, string>;
    exposures?: Record<string, number>;
    positions?: Record<string, string>;
  };
  "PortfolioRead": {
    base_currency: string;
    created_at: string;
    description: string | null;
    id: string;
    name: string;
    status: string;
    updated_at: string;
    user_id: string;
  };
  "PortfolioRiskAssessmentCreate-Input": {
    account_id: string;
    calendar_reference_id: string;
    limits: OpenApiSchemas["RiskLimits-Input"];
    portfolio_id: string;
    price_reference_id: string;
    valuation_id: string;
  };
  "PortfolioRiskAssessmentCreate-Output": {
    account_id: string;
    calendar_reference_id: string;
    limits: OpenApiSchemas["RiskLimits-Output"];
    portfolio_id: string;
    price_reference_id: string;
    valuation_id: string;
  };
  "PortfolioRiskBreach": {
    instrument_id?: string | null;
    limit: string;
    metric: "single_security_weight" | "annualized_volatility";
    observed: string;
  };
  "PortfolioRiskInput": {
    blocker?: OpenApiSchemas["RiskBlocker"] | null;
    checkpoint_id: string;
    exposures: Array<OpenApiSchemas["RiskExposure"]>;
    history?: OpenApiSchemas["RiskHistoryEvidence"] | null;
    policy?: "raw_close_20_sessions_v1";
    request: OpenApiSchemas["PortfolioRiskAssessmentCreate-Output"];
    valuation_hash: string;
    valued_at: string;
  };
  "PortfolioRiskList": {
    items: Array<OpenApiSchemas["PortfolioRiskSummary"]>;
    next_cursor?: string | null;
  };
  "PortfolioRiskNative": {
    annualized_volatility: number;
    concentration_hhi: number;
    daily_expected_shortfall_95: number;
    daily_var_95: number;
    daily_variance: number;
    variance_contributions: Record<string, number>;
  };
  "PortfolioRiskRead": {
    breaches: Array<OpenApiSchemas["PortfolioRiskBreach"]>;
    coverage: "pending" | "partial" | "ready" | "failed";
    created_at: string;
    decision: "blocked" | "within_limits" | "review_required" | "exception_active";
    exception?: OpenApiSchemas["RiskExceptionRead"] | null;
    id: string;
    inputs: OpenApiSchemas["PortfolioRiskInput"];
    is_current: boolean;
    result_hash?: string | null;
    run_id?: string | null;
    run_status?: string | null;
    technical?: OpenApiSchemas["PortfolioRiskNative"] | null;
    valuation_id: string;
    valued_at: string;
  };
  "PortfolioRiskSummary": {
    created_at: string;
    id: string;
    valuation_id: string;
    valued_at: string;
  };
  "PortfolioSetupCreate": {
    account_name?: string;
    base_currency?: string;
    description?: string | null;
    initial_cash?: number | string;
    name?: string;
  };
  "PortfolioSetupRead": {
    account: OpenApiSchemas["PortfolioAccountRead"];
    portfolio: OpenApiSchemas["PortfolioRead"];
  };
  "PortfolioSummaryRead": {
    available_cash: string;
    base_currency: string;
    cash_balance: string;
    industry_exposure: Record<string, string>;
    market_exposure: Record<string, string>;
    market_value: string;
    portfolio_id: string;
    position_count: number;
    total_equity: string;
  };
  "PositionLotRead": {
    account_id: string;
    created_at: string;
    currency: string;
    id: string;
    instrument_id: string;
    opened_at: string;
    opened_by_trade_id: string | null;
    original_cost_basis: string;
    original_quantity: string;
    portfolio_id: string;
    provenance: Record<string, unknown>;
    remaining_cost_basis: string;
    remaining_quantity: string;
    source_id: string | null;
    source_type: string;
    status: string;
    unit_cost: string;
    updated_at: string;
  };
  "PositionRead": {
    account_id: string;
    available_quantity: string;
    average_cost: string;
    created_at: string;
    id: string;
    industry: string | null;
    instrument_id: string | null;
    last_price: string;
    market: string;
    market_value: string;
    portfolio_id: string;
    quantity: string;
    symbol: string;
    updated_at: string;
  };
  "ProgramAttemptRead": {
    failure: OpenApiSchemas["RunFailureRead"] | null;
    finished_at: string | null;
    lease: OpenApiSchemas["LeaseRead"] | null;
    number: number;
    queue: OpenApiSchemas["QueueSpecRead"];
    queued_at: string;
    retry_not_before?: string | null;
    started_at: string | null;
    status: OpenApiSchemas["ProgramAttemptStatus"];
  };
  "ProgramAttemptStatus": "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED" | "CANCELLED";
  "ProgramRunRead": {
    artifacts: Array<OpenApiSchemas["ArtifactReferenceRead"]>;
    attempts: Array<OpenApiSchemas["ProgramAttemptRead"]>;
    automation_plan_ref: string | null;
    cancel_request: OpenApiSchemas["CancelRequestRead"] | null;
    checkpoint: OpenApiSchemas["RunCheckpointRead"] | null;
    configuration_hash: string;
    correlation_id: string;
    created_at: string;
    domain_run_ref: string | null;
    environment_hash: string;
    failures: Array<OpenApiSchemas["RunFailureRead"]>;
    findings: Array<OpenApiSchemas["RunFindingRead"]>;
    fingerprint: string;
    finished_at: string | null;
    idempotency_key: string;
    idempotency_namespace: string;
    input_snapshots: Array<OpenApiSchemas["InputSnapshotRefRead"]>;
    lock_version: number;
    logs: Array<OpenApiSchemas["RunLogEntryRead"]>;
    max_attempts: number;
    owner_ref: string;
    progress: OpenApiSchemas["RunProgressRead"];
    queue: OpenApiSchemas["QueueSpecRead"];
    required_artifact_kinds: Array<string>;
    retry_of_run_id: string | null;
    run_id: string;
    runner: OpenApiSchemas["RunnerRefRead"];
    started_at: string | null;
    status: OpenApiSchemas["ProgramRunStatus"];
    task_id: string | null;
    updated_at: string;
  };
  "ProgramRunStatus": "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED" | "CANCELLED";
  "QualityIssueRead": {
    acknowledged_at: string | null;
    allowed_actions: Array<string>;
    applicable_purposes: Array<string>;
    approved_by: string | null;
    created_at: string;
    created_by: string;
    data_asset_id: string;
    data_contract_id: string;
    description: string;
    id: string;
    lock_version: number;
    owner: string | null;
    resolution: string | null;
    resolved_at: string | null;
    result_ids: Array<string>;
    status: string;
    title: string;
    updated_at: string;
    waived_at: string | null;
    waiver_expires_at: string | null;
  };
  "QuantArtifactManifestRead": {
    created_at: string;
    metadata: Record<string, unknown>;
    reference: Record<string, unknown>;
  };
  "QuantArtifactReferenceCreate": {
    artifact_hash: string;
    byte_count: number;
    kind: string;
    locator: string;
    manifest_hash: string;
    media_type: string;
  };
  "QuantArtifactValueRead": {
    reference: Record<string, unknown>;
    value: unknown;
  };
  "QuantAuthorityRead": {
    authority: "wealth_quant";
    capabilities: Array<OpenApiSchemas["QuantCapabilityAuthorityRead"]>;
    compatible: boolean;
    environment: string;
    excluded_platform_responsibilities: Array<string>;
    package_version: string;
    public_api_version: string;
    schema_version: string;
  };
  "QuantCapabilityAuthorityRead": {
    blockers: Array<string>;
    capability: string;
    ready: boolean;
    required_optional_dependencies: Array<string>;
    required_public_capability: string;
    selected_backend: string;
  };
  "QuantDataPartitionRead": {
    byte_count: number;
    effective_end: string;
    effective_start: string;
    input_snapshot_ids: Array<string>;
    known_end: string;
    known_start: string;
    object_hash: string;
    partition_key: Record<string, string>;
    row_count: number;
    schema_hash: string;
  };
  "QuantDataReadCreate": {
    columns?: Array<string>;
    contract: Record<string, unknown>;
    effective_end?: string | null;
    effective_start?: string | null;
    ingested_at_lte?: string | null;
    known_at_lte?: string | null;
    max_rows?: number;
    partition_keys: Array<Record<string, string>>;
    snapshot_id: string;
  };
  "QuantDataReadResponse": {
    candidate_row_count: number;
    columns: Array<string>;
    returned_row_count: number;
    rows: Array<Record<string, unknown>>;
    snapshot: OpenApiSchemas["QuantDataSnapshotRead"];
  };
  "QuantDataSnapshotRead": {
    as_of: string;
    byte_count: number;
    created_at: string;
    disposition: string;
    identity: OpenApiSchemas["QuantSnapshotIdentityRead"];
    input_snapshot_ids: Array<string>;
    partition_count: number;
    partitions: Array<OpenApiSchemas["QuantDataPartitionRead"]>;
    quality_status: string;
    row_count: number;
  };
  "QuantExperimentCreate": {
    created_at: string;
    experiment_id: string;
    name: string;
    objective: string;
    tags?: Array<string>;
  };
  "QuantExperimentRead": {
    created_at: string;
    experiment_hash: string;
    experiment_id: string;
    name: string;
    objective: string;
    tags: Array<string>;
  };
  "QuantFactorRiskCreate": {
    annualization_factor?: number;
    asset_returns: Record<string, Array<number>>;
    factor_returns: Record<string, Array<number>>;
    minimum_observations?: number;
    ridge?: number;
  };
  "QuantFactorRiskRead": {
    annualization_factor: number;
    asset_covariance: Record<string, Record<string, number>>;
    assets: Array<string>;
    exposures: Record<string, Record<string, number>>;
    factor_covariance: Record<string, Record<string, number>>;
    factors: Array<string>;
    model_version: string;
    observation_count: number;
    r_squared: Record<string, number>;
    specific_variance: Record<string, number>;
  };
  "QuantJobCreate": {
    job_type: OpenApiSchemas["JobType"];
    payload: Record<string, unknown>;
  };
  "QuantLinearConstraintCreate": {
    code: string;
    coefficients: Record<string, number>;
    label: string;
    maximum?: number | null;
    minimum?: number | null;
  };
  "QuantMetricRead": {
    direction: string;
    name: string;
    split: string;
    value: number;
  };
  "QuantModelApprovalRead": {
    actor_ref: string;
    approved_at: string;
    purpose: string;
    rollback_model_version: string | null;
    valid_until: string;
  };
  "QuantModelRegistrationRead": {
    approval: OpenApiSchemas["QuantModelApprovalRead"] | null;
    created_at: string;
    dataset_snapshot: OpenApiSchemas["QuantSnapshotIdentityRead"];
    metrics: Array<OpenApiSchemas["QuantMetricRead"]>;
    model_artifact: OpenApiSchemas["QuantArtifactReferenceCreate"];
    model_id: string;
    model_version: string;
    previous_registration_hash: string | null;
    registration_hash: string;
    research_run_hash: string;
    research_run_id: string;
    role: string;
    status: string;
    validation_artifact: OpenApiSchemas["QuantArtifactReferenceCreate"];
    validation_status: string;
  };
  "QuantModelTransitionCreate": {
    created_at: string;
    expected_registration_hash: string;
    purpose?: string | null;
    rollback_model_version?: string | null;
    target: "validated" | "approved" | "rejected" | "superseded";
    valid_until?: string | null;
  };
  "QuantOptimizationCreate": {
    anchor_weights: Record<string, number>;
    asset_bounds: Record<string, Array<unknown>>;
    covariance: Record<string, Record<string, number>>;
    engine?: "deterministic" | "cvxpy";
    l2_gamma?: number;
    linear_constraints?: Array<OpenApiSchemas["QuantLinearConstraintCreate"]>;
    max_turnover: number;
    solver?: string | null;
  };
  "QuantOptimizationRead": {
    annualized_volatility: number;
    constraint_statuses: Record<string, string>;
    objective_value: number;
    optimizer: string;
    turnover: number;
    weights: Record<string, number>;
  };
  "QuantResearchRunRead": {
    artifacts: Array<Record<string, unknown>>;
    completed_at: string;
    dataset_snapshot_id: string;
    experiment_id: string;
    failure_code: string | null;
    failure_message: string | null;
    metrics: Array<Record<string, unknown>>;
    run_hash: string;
    run_id: string;
    status: string;
  };
  "QuantRiskCreate": {
    covariance: Record<string, Record<string, number>>;
    weights: Record<string, number>;
  };
  "QuantRiskRead": {
    annualized_volatility: number;
    concentration_hhi: number;
    daily_expected_shortfall_95: number;
    daily_var_95: number;
    daily_variance: number;
    variance_contributions: Record<string, number>;
  };
  "QuantSnapshotIdentityRead": {
    asset_key: string;
    contract_hash: string;
    contract_version: number;
    layer: string;
    manifest_hash: string;
    snapshot_id: string;
  };
  "QuantVectorbtScreenCreate": {
    close: Record<string, Array<number>>;
    entries: Record<string, Array<boolean>>;
    exits: Record<string, Array<boolean>>;
    fees?: number;
    frequency?: string;
  };
  "QuantVectorbtScreenRead": {
    contract: string;
    engine_version: string;
    metrics: Record<string, number>;
    promotion_eligible: boolean;
  };
  "QueueSpecRead": {
    name: string;
    priority: number;
    scheduled_at: string;
  };
  "RealMarketOption": {
    asset_id: string;
    end: string;
    label: string;
    reference_id: string;
    start: string;
  };
  "RebalanceAdjustRequest": {
    expected_review_version: number;
    legs: Array<OpenApiSchemas["RebalanceLegAdjustmentInput"]>;
    reason: string;
  };
  "RebalanceAdjustmentRead": {
    changes: Array<Record<string, unknown>>;
    created_at: string;
    created_by_user_id: string;
    id: string;
    proposal_id: string;
    reason: string;
    version: number;
  };
  "RebalanceApproveRequest": {
    expected_review_version: number;
    note?: string | null;
  };
  "RebalanceBatchApproveItem": {
    expected_review_version: number;
    note?: string | null;
    proposal_id: string;
  };
  "RebalanceBatchApproveRequest": {
    items: Array<OpenApiSchemas["RebalanceBatchApproveItem"]>;
  };
  "RebalanceCalculateRequest": {
    account_id?: string | null;
    account_ids?: Array<string>;
    dataset_snapshot_id?: string | null;
    expires_in_days?: number;
    min_trade_weight?: number | string;
  };
  "RebalanceFxPlanCreateRequest": {
    idempotency_key: string;
    reason: string;
  };
  "RebalanceFxRequirementRead": {
    created_at: string;
    destination_account_id: string;
    destination_currency: string;
    estimated_source_sell_amount: string;
    evidence: Record<string, unknown>;
    fx_conversion_plan_id: string | null;
    fx_rate_record_id: string;
    id: string;
    proposal_id: string;
    reference_rate: string;
    required_destination_amount: string;
    source_account_id: string;
    source_currency: string;
    status: string;
    updated_at: string;
  };
  "RebalanceLegAdjustmentInput": {
    leg_id: string;
    suggested_quantity: number | string;
  };
  "RebalanceLegRead": {
    account_id: string;
    available_quantity: string;
    created_at: string;
    currency: string;
    current_quantity: string;
    current_value: string;
    current_weight: string;
    delta_value: string;
    estimated_amount: string;
    estimated_execution_price: string;
    estimated_fee: string;
    estimated_fee_breakdown: Array<Record<string, unknown>>;
    estimated_net_cash_effect: string;
    estimated_slippage: string;
    execution_constraints: Record<string, unknown>;
    fx_rate: string;
    id: string;
    instrument_id: string;
    lot_size: number;
    market: string;
    order_plan_id: string | null;
    proposal_id: string;
    reason: string | null;
    recommendation_reason: string | null;
    recommendation_status: string;
    recommended_quantity: string;
    reference_price: string;
    side: string;
    status: string;
    suggested_quantity: string;
    symbol: string;
    target_value: string;
    target_weight: string;
    updated_at: string;
  };
  "RebalanceProposalRead": {
    account_id: string;
    account_ids: Array<string>;
    adjustments: Array<OpenApiSchemas["RebalanceAdjustmentRead"]>;
    approval_note: string | null;
    approved_at: string | null;
    as_of: string;
    available_cash: string;
    base_currency: string;
    blocking_reason: string | null;
    converted_at: string | null;
    created_at: string;
    current_stress_loss: string;
    dataset_query_summary: Record<string, unknown>;
    dataset_read_mode: string;
    dataset_release_id: string | null;
    dataset_snapshot_id: string | null;
    estimated_fee_amount: string;
    estimated_net_cash_change: string;
    estimated_slippage_amount: string;
    estimated_turnover: string;
    expires_at: string;
    fx_requirements: Array<OpenApiSchemas["RebalanceFxRequirementRead"]>;
    generation: number;
    gross_buy_amount: string;
    gross_sell_amount: string;
    id: string;
    input_hash: string;
    input_snapshot: Record<string, unknown>;
    investment_policy_id: string | null;
    legs: Array<OpenApiSchemas["RebalanceLegRead"]>;
    market_state_dataset_refs: Record<string, unknown>;
    max_position_stress_contribution: string;
    min_trade_weight: string;
    portfolio_id: string;
    rejected_at: string | null;
    rejection_reason: string | null;
    review_version: number;
    risk_budget_id: string | null;
    status: string;
    target_portfolio_id: string;
    target_stress_loss: string;
    total_equity: string;
    updated_at: string;
    user_id: string;
  };
  "RebalanceRejectRequest": {
    expected_review_version: number;
    reason: string;
  };
  "ReconciliationIssueRead": {
    actual: Record<string, unknown>;
    blocks_submission: boolean;
    created_at: string;
    expected: Record<string, unknown>;
    id: string;
    issue_type: string;
    message: string;
    order_id: string | null;
    resolution_note: string | null;
    resolved_at: string | null;
    run_id: string;
    severity: string;
    status: string;
  };
  "ReconciliationRunRead": {
    account_id: string;
    as_of: string;
    binding_id: string | null;
    broker_snapshot: Record<string, unknown>;
    broker_type: string;
    completed_at: string | null;
    created_at: string;
    environment: string;
    expected_snapshot: Record<string, unknown>;
    id: string;
    issues: Array<OpenApiSchemas["ReconciliationIssueRead"]>;
    portfolio_id: string;
    started_at: string;
    status: string;
    summary: Record<string, unknown>;
  };
  "RecoveryExecutionRequest": {
    expected_version: number;
  };
  "RefreshRequest": {
    refresh_token: string;
  };
  "RegisterRequest": {
    display_name: string;
    email: string;
    password: string;
  };
  "ResearchConclusionCreate": {
    evidence_ids: Array<string>;
    hypothesis_id: string;
    invalidation_condition: string;
    predecessor_id?: string | null;
    scope: string;
    summary: string;
    title: string;
  };
  "ResearchConclusionDetail": {
    created_at: string;
    evidence: Array<OpenApiSchemas["ResearchEvidenceLocator"]>;
    evidence_ids: Array<string>;
    hypothesis_id: string;
    id: string;
    invalidated_at: string | null;
    invalidation_condition: string;
    invalidation_reason: string | null;
    predecessor_id?: string | null;
    review: OpenApiSchemas["ResearchReviewRead"] | null;
    review_blockers: Array<string>;
    scope: string;
    status: "pending" | "approved" | "rejected" | "superseded" | "invalidated";
    successor_id: string | null;
    summary: string;
    superseded_at: string | null;
    superseded_by_id: string | null;
    title: string;
    version: number;
  };
  "ResearchConclusionPage": {
    items: Array<OpenApiSchemas["ResearchConclusionRead"]>;
    next_cursor: string | null;
  };
  "ResearchConclusionRead": {
    created_at: string;
    evidence_ids: Array<string>;
    hypothesis_id: string;
    id: string;
    invalidated_at: string | null;
    invalidation_condition: string;
    invalidation_reason: string | null;
    predecessor_id?: string | null;
    review: OpenApiSchemas["ResearchReviewRead"] | null;
    scope: string;
    status: "pending" | "approved" | "rejected" | "superseded" | "invalidated";
    successor_id: string | null;
    summary: string;
    superseded_at: string | null;
    superseded_by_id: string | null;
    title: string;
    version: number;
  };
  "ResearchDataContextRead": {
    as_of: string;
    findings?: Array<string>;
    macro_records?: Array<OpenApiSchemas["ResearchEvidenceRecordRead"]>;
    money_flow_records?: Array<OpenApiSchemas["ResearchEvidenceRecordRead"]>;
    open_quality_issue_count?: number;
    symbol?: string | null;
  };
  "ResearchEventCreate": {
    assessment?: string | null;
    entities: Array<string>;
    event_type: "EARNINGS" | "ORDER_DEMAND" | "CAPEX" | "PRODUCT_TECH" | "POLICY_REGULATION" | "FINANCING_MA" | "GOVERNANCE" | "LEGAL_RISK" | "SUPPLY_CHAIN";
    fact_ids: Array<string>;
    published_on: string;
    title: string;
  };
  "ResearchEventDetail": {
    assessment?: string | null;
    available_at: string;
    created_at: string;
    entities: Array<string>;
    event_type: "EARNINGS" | "ORDER_DEMAND" | "CAPEX" | "PRODUCT_TECH" | "POLICY_REGULATION" | "FINANCING_MA" | "GOVERNANCE" | "LEGAL_RISK" | "SUPPLY_CHAIN";
    fact_ids: Array<string>;
    facts: Array<OpenApiSchemas["ResearchEvidenceLocator"]>;
    id: string;
    published_on: string;
    review: OpenApiSchemas["ResearchReviewRead"] | null;
    review_blockers: Array<string>;
    status: "pending" | "approved" | "rejected";
    title: string;
  };
  "ResearchEventPage": {
    items: Array<OpenApiSchemas["ResearchEventRead"]>;
    next_cursor: string | null;
  };
  "ResearchEventRead": {
    assessment?: string | null;
    available_at: string;
    created_at: string;
    entities: Array<string>;
    event_type: "EARNINGS" | "ORDER_DEMAND" | "CAPEX" | "PRODUCT_TECH" | "POLICY_REGULATION" | "FINANCING_MA" | "GOVERNANCE" | "LEGAL_RISK" | "SUPPLY_CHAIN";
    fact_ids: Array<string>;
    id: string;
    published_on: string;
    review: OpenApiSchemas["ResearchReviewRead"] | null;
    status: "pending" | "approved" | "rejected";
    title: string;
  };
  "ResearchEvidenceCreate": {
    category: "fact" | "inference" | "opinion";
    direction: "support" | "oppose";
    effective_on?: string | null;
    reference_id: string;
    statement: string;
    title: string;
  };
  "ResearchEvidenceLocator": {
    category: "fact" | "inference" | "opinion";
    direction: "support" | "oppose";
    id: string;
    known_at: string;
    reference_id: string;
    source_state: "unverified" | "available" | "unavailable" | "withdrawn";
    statement: string;
    title: string;
  };
  "ResearchEvidencePage": {
    items: Array<OpenApiSchemas["ResearchEvidenceRead"]>;
    next_cursor: string | null;
  };
  "ResearchEvidenceRead": {
    category: "fact" | "inference" | "opinion";
    created_at: string;
    direction: "support" | "oppose";
    effective_on?: string | null;
    id: string;
    reference_id: string;
    source: OpenApiSchemas["ResearchReferenceRead"];
    statement: string;
    title: string;
  };
  "ResearchEvidenceRecordRead": {
    data_item_code: string;
    effective_at: string;
    ingested_at: string;
    known_at: string;
    period: string;
    provider_code: string;
    record_id: string;
    revision_count?: number;
    source_hash: string;
    subject: string;
    value_field_count?: number;
    values?: Record<string, unknown>;
    values_truncated?: boolean;
  };
  "ResearchHypothesisCreate": {
    basis_evidence_id?: string | null;
    expires_on: string;
    falsification: string;
    statement: string;
    title: string;
  };
  "ResearchHypothesisFalsify": {
    evidence_id: string;
    reason: string;
  };
  "ResearchHypothesisPage": {
    items: Array<OpenApiSchemas["ResearchHypothesisRead"]>;
    next_cursor: string | null;
  };
  "ResearchHypothesisRead": {
    basis_evidence_id?: string | null;
    created_at: string;
    disposal_evidence_id: string | null;
    disposal_reason: string | null;
    disposed_at: string | null;
    expired_at: string | null;
    expires_at: string;
    expires_on: string;
    falsification: string;
    id: string;
    predecessor_id: string | null;
    statement: string;
    status: "active" | "expired" | "falsified" | "superseded";
    successor_id: string | null;
    title: string;
    version: number;
  };
  "ResearchHypothesisSupersede": {
    basis_evidence_id: string;
    expires_on: string;
    falsification: string;
    reason: string;
    statement: string;
    title: string;
  };
  "ResearchInvalidation": {
    reason: string;
  };
  "ResearchMaterialAvailability": {
    available: boolean;
  };
  "ResearchMaterialCreate": {
    kind: "zotero" | "obsidian";
    known_at: string;
    title: string;
    uri: string;
  };
  "ResearchOverviewRead": {
    as_of: string;
    cache_key: string;
    findings?: Array<string>;
    instruments: OpenApiSchemas["InstrumentListResponse"];
    markets?: Array<OpenApiSchemas["MarketRead"]>;
    news_articles?: Array<OpenApiSchemas["NewsArticleRead"]>;
    projection_version?: "v2";
    watchlists?: Array<OpenApiSchemas["WatchlistRead"]>;
  };
  "ResearchProjectCreate": {
    focus: string;
    question: string;
    scope?: string;
    title: string;
  };
  "ResearchProjectPage": {
    items: Array<OpenApiSchemas["ResearchProjectRead"]>;
    next_cursor: string | null;
  };
  "ResearchProjectRead": {
    can_manage: boolean;
    created_at: string;
    focus: string;
    id: string;
    question: string;
    scope?: string;
    title: string;
  };
  "ResearchQuantCreate": {
    kind: "quant";
    run_id: string;
    title: string;
  };
  "ResearchReferencePage": {
    items: Array<OpenApiSchemas["ResearchReferenceRead"]>;
    next_cursor: string | null;
  };
  "ResearchReferenceRead": {
    artifact_hash?: string | null;
    created_at: string;
    id: string;
    kind: "zotero" | "obsidian" | "quant";
    known_at: string;
    operation?: "factor.evaluate" | "strategy.run" | "backtest.fixed" | null;
    run_id?: string | null;
    state: "unverified" | "available" | "unavailable" | "withdrawn";
    state_updated_at?: string | null;
    title: string;
    uri?: string | null;
  };
  "ResearchReviewCommand": {
    decision: "approved" | "rejected";
    reason: string;
  };
  "ResearchReviewRead": {
    decision: "approved" | "rejected";
    reason: string;
    reviewed_at: string;
    reviewer_id: string;
  };
  "ReviewAttribution": {
    benchmark?: OpenApiSchemas["PerformanceBenchmark"] | null;
    reason?: string | null;
    result?: OpenApiSchemas["PeriodPerformanceNative"] | null;
    source_identity?: string | null;
    state: "ready" | "unavailable";
  };
  "ReviewBenchmark": {
    reference_id: string;
    symbol: string;
  };
  "ReviewOverviewRead": {
    daily_review_count: number;
    end: string;
    latest_performance_date: string | null;
    latest_return_rate: string;
    mistake_count: number;
    net_pnl: string;
    open_action_item_count: number;
    portfolio_id: string;
    start: string;
    total_fee: string;
    total_realized_pnl: string;
    total_return_rate: string;
    total_unrealized_pnl: string;
    trade_count: number;
    trade_review_count: number;
  };
  "ReviewTradeEvidence": {
    batch_id: string;
    confirmed_at: string;
    external_id: string;
    posting_id: string;
    row_number: number;
    source_file_name: string;
    statement_sha256: string;
    trade: OpenApiSchemas["PerformanceTrade"];
  };
  "ReviewTradeRef": {
    batch_id: string;
    posting_id: string;
    row_number: number;
  };
  "ReviewValuationEvidence": {
    checkpoint_id: string;
    id: string;
    valuation_hash: string;
    valued_at: string;
    weights: Array<OpenApiSchemas["ReviewWeight"]>;
  };
  "ReviewWeight": {
    actual_weight: string;
    instrument_id: string;
    symbol: string;
    target_weight: number | null;
  };
  "ReviewWorkspaceOverviewRead": {
    as_of: string;
    cache_key: string;
    daily_reviews?: Array<OpenApiSchemas["DailyReviewRead"]>;
    findings?: Array<string>;
    ledger_snapshots?: Array<OpenApiSchemas["LedgerSnapshotRead"]>;
    mistake_reviews?: Array<OpenApiSchemas["MistakeReviewRead"]>;
    monthly_reviews?: Array<OpenApiSchemas["MonthlyReviewRead"]>;
    overview?: OpenApiSchemas["ReviewOverviewRead"] | null;
    performance_analytics?: OpenApiSchemas["PerformanceAnalyticsRead"] | null;
    performance_items?: Array<OpenApiSchemas["PerformanceDailyRead"]>;
    portfolios?: Array<OpenApiSchemas["PortfolioRead"]>;
    projection_version?: "v1";
    selected_portfolio_id?: string | null;
    trade_reviews?: Array<OpenApiSchemas["TradeReviewRead"]>;
    trades?: Array<OpenApiSchemas["TradeRead"]>;
    workspace: "overview" | "journal" | "trades" | "performance";
  };
  "RidgeParameters": {
    alpha: number;
    fit_intercept: boolean;
  };
  "RiskBlocker": {
    code: string;
    message: string;
  };
  "RiskBudgetCreate": {
    effective_from: string;
    enforce_covariance_risk?: boolean;
    enforce_exposure_limits?: boolean;
    enforce_factor_limits?: boolean;
    enforce_liquidity?: boolean;
    factor_exposure_max_age_days?: number;
    factor_limits?: Array<OpenApiSchemas["FactorLimit-Input"]>;
    factor_model_code?: string;
    industry_classification_scheme?: string;
    liquidity_lookback_days?: number;
    market_shocks: Array<OpenApiSchemas["MarketShock-Input"]>;
    max_annualized_volatility?: number | string;
    max_concentration_hhi?: number | string;
    max_currency_weight?: number | string;
    max_daily_participation?: number | string;
    max_daily_var_ratio?: number | string;
    max_industry_weight?: number | string;
    max_portfolio_stress_loss: number | string;
    max_position_exit_days?: number | string;
    max_position_stress_contribution: number | string;
    name?: string;
    portfolio_id: string;
    rationale?: string | null;
  };
  "RiskBudgetRead": {
    created_at: string;
    effective_from: string;
    enforce_covariance_risk: boolean;
    enforce_exposure_limits: boolean;
    enforce_factor_limits: boolean;
    enforce_liquidity: boolean;
    factor_exposure_max_age_days: number;
    factor_limits: Array<OpenApiSchemas["FactorLimit-Output"]>;
    factor_model_code: string;
    id: string;
    industry_classification_scheme: string;
    liquidity_lookback_days: number;
    market_shocks: Array<OpenApiSchemas["MarketShock-Output"]>;
    max_annualized_volatility: string;
    max_concentration_hhi: string;
    max_currency_weight: string;
    max_daily_participation: string;
    max_daily_var_ratio: string;
    max_industry_weight: string;
    max_portfolio_stress_loss: string;
    max_position_exit_days: string;
    max_position_stress_contribution: string;
    name: string;
    portfolio_id: string;
    rationale: string | null;
    status: string;
    updated_at: string;
    user_id: string;
    version: number;
  };
  "RiskCheckCreate": {
    check_type: string;
    market: string;
    portfolio_id: string;
    price: number | string;
    quantity: number;
    side: string;
    symbol: string;
    trade_date: string;
  };
  "RiskCheckResultRead": {
    check_type: string;
    checked_at: string;
    created_at: string;
    evidence: Record<string, unknown>;
    id: string;
    message: string;
    portfolio_id: string;
    risk_rule_id: string | null;
    severity: string;
    status: string;
    subject_id: string | null;
    subject_type: string;
  };
  "RiskDataEvidence": {
    query_hash?: string | null;
    version_id: string;
  };
  "RiskExceptionCreate": {
    duration_days: number;
    reason: string;
    result_hash: string;
  };
  "RiskExceptionRead": {
    approved_at: string;
    approved_by: string;
    duration_days: number;
    expires_at: string;
    id: string;
    reason: string;
    result_hash: string;
  };
  "RiskExecutionCreate": {
    annualization_factor?: number;
    covariance: Record<string, Record<string, number>>;
    environment_profile_id: string;
    operation: "risk.calculate";
    persist_result?: boolean;
    weights: Record<string, number>;
  };
  "RiskExecutionRead": {
    dispatch_status?: "not_dispatched" | "pending" | "published";
    environment_snapshot: Record<string, unknown>;
    input_snapshot: Record<string, unknown>;
    operation?: "risk.calculate" | "portfolio.adjust" | "data.prepare" | "dataset.create" | "dataset.check" | "factor.evaluate" | "strategy.run" | "backtest.fixed" | "model.baseline" | "model.validate";
    persist_result?: boolean;
    projection_version?: number;
    recovery_attempts?: number;
    result_projection?: Record<string, unknown> | null;
    result_reference?: Record<string, unknown> | null;
    reused?: boolean;
    run: OpenApiSchemas["ProgramRunRead"];
  };
  "RiskExposure": {
    instrument_id: string;
    market_value: string;
    symbol: string;
    weight: string;
  };
  "RiskHistoryEvidence": {
    calendar: OpenApiSchemas["RiskDataEvidence"];
    exchange: string;
    known_at_cutoff: string;
    prices: OpenApiSchemas["RiskDataEvidence"];
    sessions: Array<string>;
    source_identity: string;
  };
  "RiskLimits-Input": {
    annualized_volatility: number | string;
    single_security_weight: number | string;
  };
  "RiskLimits-Output": {
    annualized_volatility: string;
    single_security_weight: string;
  };
  "RunCheckpointRead": {
    committed_at: string;
    content_hash: string;
    payload_ref: string;
    previous_hash: string | null;
    sequence: number;
  };
  "RunConsoleAttempt": {
    failure_code: string | null;
    finished_at: string | null;
    number: number;
    queued_at: string;
    retry_not_before: string | null;
    started_at: string | null;
    status: OpenApiSchemas["ProgramAttemptStatus"];
  };
  "RunConsoleDetail": {
    attempts: Array<OpenApiSchemas["RunConsoleAttempt"]>;
    configuration_hash: string;
    environment: OpenApiSchemas["RunConsoleEnvironment"];
    environment_hash: string;
    fingerprint: string;
    input_snapshot: Record<string, unknown>;
    projection_version: number;
    recovery_attempts: number;
    result_projection: Record<string, unknown> | null;
    result_reference: Record<string, unknown> | null;
    sampled_at: string;
    summary: OpenApiSchemas["RunConsoleSummary"];
  };
  "RunConsoleEnvironment": {
    dependency_lock_sha256?: string | null;
    dependency_mode?: "source" | "historical_wheel";
    execution_environment_id: string;
    platform: string;
    profile_id: string;
    python: string;
    source_commit?: string | null;
    source_tree_sha256?: string | null;
    wealth_quant_version: string;
    wheel_sha256?: string | null;
  };
  "RunConsoleEvent": {
    attempt_number: number | null;
    code: string;
    event_id: string;
    message: string;
    occurred_at: string;
  };
  "RunConsoleEvents": {
    items: Array<OpenApiSchemas["RunConsoleEvent"]>;
    next_cursor: string | null;
  };
  "RunConsolePage": {
    items: Array<OpenApiSchemas["RunConsoleSummary"]>;
    next_cursor: string | null;
    sampled_at: string;
  };
  "RunConsoleSummary": {
    attempt_number: number;
    can_cancel: boolean;
    can_retry: boolean;
    created_at: string;
    execution_ms: number;
    factor_evaluation?: OpenApiSchemas["FactorRunSummary"] | null;
    failure_code: string | null;
    finished_at: string | null;
    fixed_strategy?: OpenApiSchemas["FixedStrategyRunSummary"] | null;
    has_result: boolean;
    lock_version: number;
    max_attempts: number;
    operation: string;
    persist_result: boolean;
    phase: "queued" | "retry_wait" | "executing" | "cancelling" | "succeeded" | "failed" | "cancelled";
    queue_ms: number;
    retry_not_before: string | null;
    retry_of_run_id: string | null;
    run_id: string;
    status: OpenApiSchemas["ProgramRunStatus"];
    updated_at: string;
  };
  "RunFailureRead": {
    category: OpenApiSchemas["FailureCategory"];
    code: string;
    occurred_at: string;
    retryable: boolean;
    summary: string;
  };
  "RunFindingRead": {
    code: string;
    evidence_refs: Array<string>;
    finding_id: string;
    occurred_at: string;
    severity: OpenApiSchemas["FindingSeverity"];
    summary: string;
  };
  "RunLogEntryRead": {
    level: OpenApiSchemas["LogLevel"];
    message: string;
    occurred_at: string;
    sequence: number;
  };
  "RunProgressRead": {
    message: string;
    percent: number;
    phase: string;
    updated_at: string;
  };
  "RunnerRefRead": {
    name: string;
    runner_type: OpenApiSchemas["RunnerType"];
    version: string;
  };
  "RunnerType": "PROGRAM" | "MODEL" | "AI" | "CONNECTOR";
  "SectorGroupRead": {
    rows: Array<OpenApiSchemas["SectorStructureRead"]>;
    top_k: number;
  };
  "SectorInternalsRead": {
    above_ma20: number | null;
    above_ma20_change_5: number | null;
    advance_eligible: number;
    advance_ratio: number | null;
    amount_cny: number | null;
    ma20_eligible: number;
  };
  "SectorPersistenceRead": {
    ranks: Array<number | null>;
    ratio: number | null;
  };
  "SectorStrengthRead": {
    absolute_return: number | null;
    relative_return: number | null;
  };
  "SectorStructureRead": {
    breadth_weakening?: boolean;
    internals: OpenApiSchemas["SectorInternalsRead"] | null;
    membership_date?: string | null;
    name: string;
    persistence: OpenApiSchemas["SectorPersistenceRead"];
    slope20?: number | null;
    strengths: Record<string, OpenApiSchemas["SectorStrengthRead"]>;
    symbol: string;
    trade_date: string | null;
  };
  "SeedMarketReferenceResponse": {
    message: string;
    seeded: boolean;
  };
  "SentimentCountsRead": {
    broken_return: OpenApiSchemas["CohortReturnRead"] | null;
    eligible: number;
    failed: number;
    failure_ratio: number | null;
    limit_down: number;
    max_streak: number;
    promotion_count: number;
    promotion_eligible: number;
    promotion_ratio: number | null;
    promotion_unavailable: number;
    sealed: number;
    sealed_return: OpenApiSchemas["CohortReturnRead"] | null;
    streak_lower_bound: boolean;
    strong_return: OpenApiSchemas["CohortReturnRead"] | null;
    touch_ratio: number | null;
    touched: number;
  };
  "SentimentPhaseRead": {
    evidence: Array<string>;
    state: "ice" | "repair" | "ferment" | "climax" | "divergence" | "retreat" | "mixed";
  };
  "SessionRead": {
    created_at: string;
    expires_at: string;
    id: string;
    ip_address: string | null;
    last_used_at: string;
    refresh_token_hint: string;
    revoked_at: string | null;
    user_agent: string | null;
  };
  "SettingsAccountRead": {
    account_type: string;
    available_cash: string;
    cash_balance: string;
    created_at: string;
    currency: string;
    id: string;
    name: string;
    portfolio_id: string;
    portfolio_name: string;
    updated_at: string;
  };
  "SettingsOverviewRead": {
    accounts: Array<OpenApiSchemas["SettingsAccountRead"]>;
    as_of: string;
    cache_key: string;
    findings?: Array<string>;
    projection_version?: "v1";
    sessions: Array<OpenApiSchemas["SessionRead"]>;
    summary: OpenApiSchemas["SettingsSummaryRead"];
    system_status: OpenApiSchemas["SystemStatusResponse"];
    user: OpenApiSchemas["UserRead"];
  };
  "SettingsSummaryRead": {
    active_account_count: number;
    active_session_count: number;
    system_issue_count: number;
  };
  "SimulatedFillRequest": {
    quantity?: number | string | null;
  };
  "SourceApiFieldRead": {
    name: string;
    nullable: boolean;
    type: string;
    unit: string | null;
  };
  "SourceApiGroupRead": {
    apis: Array<OpenApiSchemas["SourceApiRead"]>;
    code: string;
    documentation_url: string | null;
    title: string;
  };
  "SourceApiParameterRead": {
    description: string;
    name: string;
    type: string;
  };
  "SourceApiRead": {
    api_name: string;
    category_path: Array<string>;
    data_fields?: Array<OpenApiSchemas["SourceApiFieldRead"]>;
    description: string;
    display_name: string;
    documentation_url: string | null;
    history_mode?: string | null;
    parameters: Array<OpenApiSchemas["SourceApiParameterRead"]>;
    referenced_by: Array<OpenApiSchemas["SourceApiStandardDataReferenceRead"]>;
    schema_hash?: string | null;
    source_replica_asset_keys: Array<string>;
  };
  "SourceApiStandardDataReferenceRead": {
    item_code: string;
    item_name: string;
  };
  "SourceAvailabilityRead": {
    code: "dependency_missing" | "not_configured" | "disabled" | "source_failed" | "not_integrated" | "available";
    configuration_state: "not_configured" | "disabled" | "configured";
    dependency_installed: boolean;
    execution_admitted: boolean;
    health_status: "healthy" | "degraded" | "unhealthy" | "unknown";
    message: string;
  };
  "SourceConnectionTestCreate": {
    config?: Record<string, unknown>;
    connector_code: string;
    connector_revision: number;
    credential_ref?: string | null;
    credentials?: Record<string, string> | null;
    source_id?: string | null;
  };
  "SourceConnectionTestItemRead": {
    error: OpenApiSchemas["ApiErrorDetailRead"] | null;
    error_category: string | null;
    error_code: string | null;
    kind: string;
    latency_ms: number;
    status: string;
    stream_key: string;
  };
  "SourceConnectionTestRead": {
    connector_code: string;
    connector_revision: number;
    results: Array<OpenApiSchemas["SourceConnectionTestItemRead"]>;
  };
  "SourceConnectorApiCatalogRead": {
    access_mode: string;
    connector_code: string;
    connector_revision: number;
    groups: Array<OpenApiSchemas["SourceApiGroupRead"]>;
    package_documentation_url: string | null;
    package_name: string;
    package_version: string;
    source_identity?: string | null;
  };
  "SourceConnectorRead": {
    access_mode: string;
    allowed_actions: Array<string>;
    api_count: number;
    availability?: OpenApiSchemas["SourceAvailabilityRead"] | null;
    capability_schema: Record<string, unknown>;
    code: string;
    config_schema: Record<string, unknown>;
    connector_version: string;
    credential_field_names: Array<string>;
    lifecycle_status: string;
    package_documentation_url: string | null;
    package_name: string;
    revision: number;
    streams: Array<OpenApiSchemas["StreamDefinitionRead"]>;
    version_label: string;
    version_source: string;
  };
  "SourceDocumentRead": {
    canonical_url: string | null;
    content_excerpt?: string | null;
    content_hash: string;
    document_url: string | null;
    external_id: string;
    id: string;
    published_at: string;
    title: string;
  };
  "SourceHealthCheckBatchRead": {
    results: Array<OpenApiSchemas["SourceHealthCheckRead"]>;
    source_id: string;
  };
  "SourceHealthCheckCreate": {
    source_stream_id?: string | null;
  };
  "SourceHealthCheckRead": {
    checked_at: string;
    error: OpenApiSchemas["ApiErrorDetailRead"] | null;
    error_category: string | null;
    error_code: string | null;
    id: string;
    kind: string;
    latency_ms: number;
    observed_schema_hash: string | null;
    quota_summary: Record<string, unknown>;
    source_id: string;
    source_stream_id: string;
    status: string;
  };
  "StandardDataExpirationPolicyRead": {
    cutoff_time: string | null;
    day_of_month: number | null;
    duration_seconds: number | null;
    mode: "duration" | "daily_cutoff" | "weekly_cutoff" | "monthly_cutoff";
    timezone: string | null;
    weekdays: Array<number>;
  };
  "StandardDataFieldRead": {
    allowed_values?: Array<OpenApiSchemas["StandardDataValueOptionRead"]>;
    description: string;
    display_name: string;
    example?: string | number | boolean | null;
    filter_operators?: Array<"eq" | "in" | "contains" | "gte" | "lte">;
    format?: string | null;
    name: string;
    nullable: boolean;
    pattern?: string | null;
    type: "boolean" | "date" | "datetime" | "decimal" | "float" | "integer" | "string";
    unit: string | null;
  };
  "StandardDataItemPageRead": {
    items: Array<OpenApiSchemas["StandardDataItemRead"]>;
    total: number;
  };
  "StandardDataItemRead": {
    category_path: Array<string>;
    code: string;
    converter_ref: string;
    description: string;
    fields: Array<OpenApiSchemas["StandardDataFieldRead"]>;
    fusion_strategy: string;
    grain: string;
    name: string;
    primary_key: Array<string>;
    query_time_field?: string | null;
    sources: Array<OpenApiSchemas["StandardDataSourceBindingRead"]>;
    storage_strategy?: OpenApiSchemas["StandardDataStorageStrategyRead"] | null;
    update_policy: OpenApiSchemas["StandardDataUpdatePolicyRead"];
  };
  "StandardDataSourceBindingRead": {
    api_name: string;
    connector_code: string;
    description: string;
    documentation_url: string;
    package_name: string;
    provides_fields: Array<string>;
    role: string;
  };
  "StandardDataStorageStrategyRead": {
    coverage_mode: "snapshot" | "partition";
    duplicate_detection: string;
    entity_key_fields: Array<string>;
    l1_request_scope: "global_snapshot" | "market_snapshot" | "entity_range" | "series_range";
    load_mode: "snapshot_replace" | "append_partition" | "mutable_window" | "revision_append";
    logical_partition_fields: Array<string>;
    logical_partition_rule: string;
    lookup_index_fields: Array<string>;
    missing_range_rule: string;
    partition_granularity: "none" | "month" | "year";
    partition_timezone: string;
    physical_partition_fields: Array<string>;
    physical_partition_rule: string;
    primary_key_fields: Array<string>;
    shape: "small_snapshot" | "append_timeseries" | "mutable_series" | "revisioned_facts" | "effective_intervals" | "small_revisioned_series" | "document_index";
    time_field: string | null;
    write_mode: "snapshot_replace" | "upsert_by_primary_key" | "append_revision";
  };
  "StandardDataUpdatePolicyRead": {
    cadence: string;
    description: string;
    expiration_policy: OpenApiSchemas["StandardDataExpirationPolicyRead"] | null;
    object_id_parameter: string | null;
    requires_object_ids: boolean;
    storage_mode: "persisted";
    storage_scope: "global" | "exchange" | "instrument" | "index" | "fund" | "market" | "series" | null;
    trigger: "on_request_materialized";
  };
  "StandardDataValueOptionRead": {
    description?: string | null;
    label: string;
    value: string | number | boolean;
  };
  "StatementUpload": {
    account_id: string;
    csv_content: string;
    portfolio_id: string;
    source_file_name: string;
  };
  "StockGroupMarketRead": {
    analytics?: OpenApiSchemas["MarketPriceAnalyticsRead"] | null;
    base_level?: number | null;
    members?: Array<OpenApiSchemas["StockGroupMemberRead"]>;
    rows?: Array<OpenApiSchemas["StockGroupPointRead"]>;
    status: "ok" | "incomplete" | "empty" | "unconfigured" | "unavailable";
    trade_date?: string | null;
    valid_members?: number;
  };
  "StockGroupMemberRead": {
    close?: number | null;
    eligible: boolean;
    listing_board?: OpenApiSchemas["StockListingBoard"] | null;
    name: string | null;
    return_ratio?: number | null;
    symbol: string;
  };
  "StockGroupPointRead": {
    close: number;
    constituents: number | null;
    return_ratio: number | null;
    trade_date: string;
    trend?: OpenApiSchemas["MarketTrendPointRead"] | null;
  };
  "StockListingBoard": "main" | "star" | "chinext" | "beijing";
  "StockQuoteBoardsRead": {
    limit_down: Array<OpenApiSchemas["StockRankRowRead"]> | null;
    limit_up: Array<OpenApiSchemas["StockRankRowRead"]> | null;
    move_size: number;
    move_threshold: number;
    moves: Array<OpenApiSchemas["StockRankRowRead"]>;
    turnover: Array<OpenApiSchemas["StockRankRowRead"]> | null;
    turnover_size: number;
    unverified_limits?: number;
  };
  "StockRankRowRead": {
    amount_cny?: number | null;
    change: number | null;
    close: number | null;
    limit_band?: "5" | "10" | "20" | "30" | null;
    listing_board?: OpenApiSchemas["StockListingBoard"] | null;
    name: string | null;
    net_amount_cny?: number | null;
    one_price?: boolean | null;
    reason?: string | null;
    symbol: string;
  };
  "StockSearchItemRead": {
    name: string | null;
    symbol: string;
  };
  "StockSearchRead": {
    items?: Array<OpenApiSchemas["StockSearchItemRead"]>;
    status: "ok" | "unconfigured" | "unavailable";
  };
  "StrategyApplicationCreate": {
    expected_snapshot_hash: string;
    plan: OpenApiSchemas["StrategyExecutionPlan"];
  };
  "StrategyApplicationPage": {
    items: Array<OpenApiSchemas["StrategyApplicationSummary"]>;
    next_cursor: string | null;
  };
  "StrategyApplicationRead": {
    created_at: string;
    id: string;
    plan: OpenApiSchemas["StrategyExecutionPlan"];
    reused: boolean;
    snapshot: OpenApiSchemas["StrategyExecutionSnapshot"];
    snapshot_hash: string;
    status: "submitted";
  };
  "StrategyApplicationSummary": {
    created_at: string;
    id: string;
    snapshot_hash: string;
    strategy_version_id: string;
  };
  "StrategyAvailabilityUpdate": {
    enabled: boolean;
    revision: number;
  };
  "StrategyComparisonCondition": {
    baseline: string;
    key: string;
    label: string;
    matches: boolean;
    variant: string;
  };
  "StrategyComparisonMetrics": {
    blocked_count: number;
    fill_count: number;
    final_equity: string;
    maximum_drawdown: string;
    total_direct_cost: string;
    total_return: string;
  };
  "StrategyComparisonRead": {
    baseline: OpenApiSchemas["StrategyComparisonSide"];
    baseline_metrics: OpenApiSchemas["StrategyComparisonMetrics"] | null;
    benchmark_status?: "not_bound";
    can_review: boolean;
    comparable: boolean;
    comparison_hash: string;
    conditions: Array<OpenApiSchemas["StrategyComparisonCondition"]>;
    currency: "CNY";
    review: OpenApiSchemas["StrategyReviewRead"] | null;
    review_revision: number;
    variant: OpenApiSchemas["StrategyComparisonSide"];
    variant_metrics: OpenApiSchemas["StrategyComparisonMetrics"] | null;
  };
  "StrategyComparisonSide": {
    artifact_hash: string;
    implementation_hash: string;
    manifest_hash: string;
    parameters: Record<string, string | boolean | number | null>;
    request_hash: string;
    result_hash: string;
    run_id: string;
    source_run_id: string;
    strategy_name: string;
    strategy_version: string;
  };
  "StrategyDatasetOption": {
    dataset_id: string;
    id: string;
    name: string;
  };
  "StrategyDatasetOptions": {
    items: Array<OpenApiSchemas["StrategyDatasetOption"]>;
    next_cursor: string | null;
  };
  "StrategyDatasetSnapshot": {
    as_of: string;
    configuration_hash: string;
    configuration_id: string;
    dataset_id: string;
    end: string;
    input_versions: Array<OpenApiSchemas["DatasetInputVersion"]>;
    name: string;
    snapshot_id: string;
    source_versions: Array<string>;
    start: string;
    workspace_key: string;
  };
  "StrategyDirectoryRead": {
    can_manage: boolean;
    catalog_configured: boolean;
    catalog_issue: string | null;
    items: Array<OpenApiSchemas["StrategyVersionRead"]>;
    next_offset: number | null;
    packages: Array<OpenApiSchemas["InstalledStrategyRead"]>;
    rejected_packages: number;
  };
  "StrategyDispatchCreate": {
    expected_snapshot_hash: string;
  };
  "StrategyDispatchRead": {
    reused: boolean;
    run_id: string;
    status: OpenApiSchemas["ProgramRunStatus"];
  };
  "StrategyExecutionPlan": {
    datasets: Record<string, unknown>;
    logical_time: string;
    parameter_overrides?: Record<string, unknown>;
    portfolio?: OpenApiSchemas["PortfolioInput"] | null;
    random_seed: number;
    strategy_revision: number;
    strategy_version_id: string;
  };
  "StrategyExecutionSnapshot": {
    artifact_id: string;
    contract?: "wealth-os.strategy-execution/v1";
    dataset_mode: "single" | "named";
    datasets: Record<string, unknown>;
    logical_time: string;
    model_binding?: OpenApiSchemas["StrategyModelBinding"] | null;
    parameters: Record<string, unknown>;
    policy: OpenApiSchemas["StrategyPolicySnapshot"];
    portfolio: OpenApiSchemas["StrategyPortfolioSnapshot"] | null;
    receipt: OpenApiSchemas["StrategyReceipt"];
  };
  "StrategyModelBinding": {
    adoption_id: string;
    baseline_reference: OpenApiSchemas["ModelResultReference"];
    baseline_run_id: string;
    comparison_id: string;
    decision_id: string;
    model_hash: string;
    prediction_hash: string;
    reliability_status: "insufficient_evidence";
    side: "baseline" | "candidate";
    source_dataset_id: string;
    source_identity: string;
    validation_artifact_hash: string;
    validation_run_id: string;
  };
  "StrategyOpportunityRead": {
    coverage: number;
    factors: Array<OpenApiSchemas["OpportunityFactorRead"]>;
    missing_core: Array<"medium_trend" | "momentum" | "quality" | "breadth" | "breadth_repair" | "sector_persistence" | "acceleration" | "short_profit" | "event_surprise">;
    reason: "qualified" | "score" | "weak_core" | "missing_evidence" | "market" | "risk" | "risk_review" | "risk_unknown" | "confirmation";
    score: number | null;
    status: "priority" | "watch" | "inactive" | "pending" | "veto";
    strategy: "A" | "B" | "C" | "D" | "E";
    threshold: number;
    weak_core: Array<"medium_trend" | "momentum" | "quality" | "breadth" | "breadth_repair" | "sector_persistence" | "acceleration" | "short_profit" | "event_surprise">;
  };
  "StrategyPackage": {
    dataset_names: Array<string>;
    entry: string;
    name: string;
    parameter_defaults: Record<string, unknown>;
    schema_version: "wealth-os.strategy-package/v1";
    source_hash: string;
    title: string;
    version: string;
  };
  "StrategyPolicySnapshot": {
    cooperative_timeout_seconds: number | null;
    maximum_observed_steps: number;
    profile: "research";
    random_seed: number;
  };
  "StrategyPortfolioSnapshot": {
    as_of: string;
    cash?: Record<string, string>;
    exposures?: Record<string, number>;
    positions?: Record<string, string>;
    view_hash: string;
  };
  "StrategyPreflight": {
    plan: OpenApiSchemas["StrategyExecutionPlan"];
    snapshot: OpenApiSchemas["StrategyExecutionSnapshot"];
    snapshot_hash: string;
  };
  "StrategyReceipt": {
    package: OpenApiSchemas["StrategyPackage"];
    reference: OpenApiSchemas["StrategyReference"];
    source_identity: string;
  };
  "StrategyReference": {
    configuration_hash: string;
    identity_hash: string;
    implementation_hash: string;
    name: string;
    package_hash: null;
    reference_hash: string;
    schema_version: "wealth-quant.strategy-ref/v1";
    version: string;
  };
  "StrategyRegistration": {
    artifact_id: string;
  };
  "StrategyReviewRead": {
    comparison_hash: string;
    decision: "adopt" | "reject" | "watch";
    reason: string;
    revision: number;
    updated_at: string;
  };
  "StrategyReviewSave": {
    decision: "adopt" | "reject" | "watch";
    expected_comparison_hash: string;
    expected_revision: number;
    reason: string;
  };
  "StrategyVersionRead": {
    artifact_id: string;
    available: boolean;
    enabled: boolean;
    id: string;
    receipt: OpenApiSchemas["StrategyReceipt"];
    revision: number;
  };
  "StreamDefinitionRead": {
    capability_code: string;
    description: string;
    display_name: string;
    documentation_url: string | null;
    id: string;
    lifecycle_status: string;
    page_limit: number | null;
    pagination_mode: string;
    response_schema_hash: string;
    revision: number;
    stream_key: string;
    supports_backfill: boolean;
    supports_incremental: boolean;
  };
  "StyleWindowRead": {
    first_return: number | null;
    second_return: number | null;
    spread: number | null;
  };
  "SystemComponentStatus": {
    message: string;
    status: "ok" | "warning" | "failed" | "unknown";
    status_text: string;
  };
  "SystemStatusResponse": {
    backups: OpenApiSchemas["SystemComponentStatus"];
    checked_at: string;
    database: OpenApiSchemas["SystemComponentStatus"];
    deployment: OpenApiSchemas["SystemComponentStatus"];
    environment: string;
    quant_runtime: OpenApiSchemas["SystemComponentStatus"];
    service: string;
    strategy_health_alerting: OpenApiSchemas["SystemComponentStatus"];
    version: string;
  };
  "TargetPortfolioCreate": {
    as_of: string;
    cash_target_weight?: number | string;
    name: string;
    portfolio_id: string;
    positions: Array<OpenApiSchemas["TargetPositionInput"]>;
    rationale?: string | null;
    source_id?: string | null;
    source_type?: string;
  };
  "TargetPortfolioRead": {
    as_of: string;
    cash_target_weight: string;
    created_at: string;
    id: string;
    input_snapshot: Record<string, unknown>;
    investment_policy_id: string | null;
    name: string;
    portfolio_id: string;
    positions: Array<OpenApiSchemas["TargetPositionRead"]>;
    rationale: string | null;
    risk_budget_id: string | null;
    source_id: string | null;
    source_type: string;
    status: string;
    updated_at: string;
    user_id: string;
    version: number;
  };
  "TargetPositionFactorExposureRead": {
    created_at: string;
    exposure: string;
    factor_code: string;
    factor_exposure_record_id: string;
    id: string;
    model_code: string;
    target_position_id: string;
  };
  "TargetPositionInput": {
    market: string;
    rationale?: string | null;
    symbol: string;
    target_weight: number | string;
  };
  "TargetPositionRead": {
    created_at: string;
    currency: string | null;
    factor_exposures: Array<OpenApiSchemas["TargetPositionFactorExposureRead"]>;
    id: string;
    industry: string | null;
    industry_classification_record_id: string | null;
    industry_classification_scheme: string | null;
    industry_exposures: Record<string, unknown>;
    industry_lookthrough: Record<string, unknown>;
    instrument_id: string;
    market: string;
    rationale: string | null;
    symbol: string;
    target_portfolio_id: string;
    target_weight: string;
  };
  "TokenResponse": {
    access_token: string;
    refresh_token: string;
    token_type?: string;
    user: OpenApiSchemas["UserRead"];
  };
  "TradeRead": {
    account_id: string;
    amount: string;
    broker_type: string;
    commission: string;
    cost_model_version: string;
    created_at: string;
    currency: string;
    execution_id: string;
    fee: string;
    fee_breakdown: Array<Record<string, unknown>>;
    gross_amount: string;
    id: string;
    instrument_id: string | null;
    market: string;
    net_cash_effect: string;
    order_id: string;
    order_plan_id: string;
    portfolio_id: string;
    price: string;
    quantity: string;
    reference_price: string;
    side: string;
    slippage: string;
    source_id: string | null;
    source_type: string;
    symbol: string;
    tax: string;
    traded_at: string;
    user_id: string;
  };
  "TradeReviewCreate": {
    execution_notes?: string | null;
    lessons?: Array<string> | null;
    outcome: string;
    review_date: string;
    thesis?: string | null;
    trade_id: string;
  };
  "TradeReviewRead": {
    created_at: string;
    execution_notes: string | null;
    id: string;
    lessons: Array<string>;
    outcome: string;
    portfolio_id: string;
    review_date: string;
    thesis: string | null;
    trade_id: string;
    updated_at: string;
    user_id: string;
  };
  "TradingAccountRead": {
    account_type: string;
    available_cash: string;
    cash_balance: string;
    created_at: string;
    currency: string;
    id: string;
    name: string;
    portfolio_id: string;
    updated_at: string;
  };
  "TradingContextRead": {
    account_id: string | null;
    broker_type: string;
    environment: string;
    portfolio_id: string | null;
    trade_date: string;
  };
  "TradingOverviewRead": {
    accounts: Array<OpenApiSchemas["TradingAccountRead"]>;
    as_of: string;
    broker_status: OpenApiSchemas["BrokerStatusRead"];
    cache_key: string;
    context: OpenApiSchemas["TradingContextRead"];
    corporate_action_entitlements?: Array<OpenApiSchemas["CorporateActionEntitlementRead"]>;
    data_quality_issues: Array<OpenApiSchemas["QualityIssueRead"]>;
    findings?: Array<string>;
    order_plans: Array<OpenApiSchemas["OrderPlanRead"]>;
    orders: Array<OpenApiSchemas["OrderRead"]>;
    pending_actions: Array<OpenApiSchemas["TradingPendingActionRead"]>;
    portfolio_summary: OpenApiSchemas["PortfolioSummaryRead"] | null;
    portfolios: Array<OpenApiSchemas["PortfolioRead"]>;
    position_lots?: Array<OpenApiSchemas["PositionLotRead"]>;
    positions: Array<OpenApiSchemas["PositionRead"]>;
    projection_version?: "v1";
    reconciliation_runs?: Array<OpenApiSchemas["ReconciliationRunRead"]>;
    risk_checks: Array<OpenApiSchemas["RiskCheckResultRead"]>;
    risk_summary: Record<string, number>;
    summary: OpenApiSchemas["TradingOverviewSummaryRead"];
    timeline: Array<OpenApiSchemas["TradingTimelineItemRead"]>;
    trades: Array<OpenApiSchemas["TradeRead"]>;
    wealth_quant_risk_receipts?: Array<Record<string, unknown>>;
    workspace?: string | null;
  };
  "TradingOverviewSummaryRead": {
    account_count: number;
    block_order_plan_count: number;
    emergency_stop_active: boolean;
    filled_order_count: number;
    live_trading_enabled: boolean;
    open_data_quality_issue_count: number;
    open_order_plan_count: number;
    pass_order_plan_count: number;
    pending_risk_count: number;
    portfolio_count: number;
    position_count: number;
    risk_check_count: number;
    submitted_order_count: number;
    trade_count: number;
    warn_order_plan_count: number;
  };
  "TradingPendingActionRead": {
    action_type: string;
    description: string;
    severity: string;
    subject_id?: string | null;
    subject_type: string;
    title: string;
  };
  "TradingTimelineItemRead": {
    description: string;
    id: string;
    item_type: string;
    occurred_at: string;
    status?: string | null;
    subject_id?: string | null;
    title: string;
  };
  "TransactionCostProfile-Input": {
    buy_tax_bps: number | string;
    commission_bps: number | string;
    commission_per_unit?: number | string;
    commission_rounding_increment?: number | string;
    commission_rounding_mode?: string;
    currency?: string | null;
    effective_from?: string | null;
    fee_components?: Array<OpenApiSchemas["TransactionFeeComponent-Input"]> | null;
    market: string;
    max_commission?: number | string;
    min_commission: number | string;
    model_version?: string | null;
    sell_tax_bps: number | string;
    slippage_bps: number | string;
    source_as_of?: string | null;
    source_urls?: Array<string>;
  };
  "TransactionCostProfile-Output": {
    buy_tax_bps: string;
    commission_bps: string;
    commission_per_unit?: string;
    commission_rounding_increment?: string;
    commission_rounding_mode?: string;
    currency?: string | null;
    effective_from?: string | null;
    fee_components?: Array<OpenApiSchemas["TransactionFeeComponent-Output"]> | null;
    market: string;
    max_commission?: string;
    min_commission: string;
    model_version?: string | null;
    sell_tax_bps: string;
    slippage_bps: string;
    source_as_of?: string | null;
    source_urls?: Array<string>;
  };
  "TransactionFeeComponent-Input": {
    basis: string;
    category?: string;
    code: string;
    maximum?: number | string;
    minimum?: number | string;
    name: string;
    rate: number | string;
    rounding_increment?: number | string;
    rounding_mode?: string;
    sides: Array<string>;
  };
  "TransactionFeeComponent-Output": {
    basis: string;
    category?: string;
    code: string;
    maximum?: string;
    minimum?: string;
    name: string;
    rate: string;
    rounding_increment?: string;
    rounding_mode?: string;
    sides: Array<string>;
  };
  "UserRead": {
    display_name: string;
    email: string;
    id: string;
    is_active: boolean;
    role_names: Array<string>;
    roles: Array<string>;
  };
  "ValidationError": {
    ctx?: Record<string, unknown>;
    input?: unknown;
    loc: Array<string | number>;
    msg: string;
    type: string;
  };
  "ValidationLeakageAudit": {
    maximum_training_label_end: string;
    maximum_training_label_known: string;
    maximum_validation_label_known: string;
    overlapping_label_count: number;
    purged_training_samples: number;
    separation_sessions: number;
    unavailable_label_count: number;
  };
  "ValidationSessionMetric": {
    paired_rows: number;
    rank_ic: number | null;
    session: string;
    unavailable_reason: "insufficient_pairs" | "constant_values" | null;
  };
  "ValuationBusinessInput": {
    checkpoint: OpenApiSchemas["ValuationCheckpoint"];
    fx: OpenApiSchemas["ValuationFXEvidence"];
    ledger_hash: string;
    policy?: "cny_account_raw_close_v1";
    price: OpenApiSchemas["ValuationPriceEvidence"];
    valued_at: string;
  };
  "ValuationCheckpoint": {
    effective_on: string;
    external_import_id?: string | null;
    id: string;
    opening_id: string;
    opening_version: number;
    recorded_at: string;
    statement_sha256?: string | null;
  };
  "ValuationCreate": {
    account_id: string;
    checkpoint_id: string;
    portfolio_id: string;
    price_reference_id: string;
  };
  "ValuationDetails": {
    account_id: string;
    business_input: OpenApiSchemas["ValuationBusinessInput"];
    checkpoint_id: string;
    id: string;
    portfolio_id: string;
    price_version_id: string;
    recorded_at: string;
    source_identity: string;
    state: Record<string, unknown>;
    total_equity: string;
    valuation: OpenApiSchemas["ValuationNative"];
    valuation_hash: string;
    valued_at: string;
  };
  "ValuationFXEvidence": {
    as_of: string;
    currency?: "CNY";
    policy?: "identity";
    rate?: "1";
  };
  "ValuationHistory": {
    checkpoint: OpenApiSchemas["ValuationCheckpoint"] | null;
    items: Array<OpenApiSchemas["ValuationSummary"]>;
    next_cursor: string | null;
  };
  "ValuationNative": {
    base_currency: string;
    cash: string;
    market_values: Record<string, string>;
    portfolio_id: string;
    portfolio_state_hash: string;
    positions: Record<string, string>;
    price_data_version_id: string;
    reference_prices: Record<string, string>;
    schema_version: "wealth-quant.portfolio-valuation-snapshot/v2";
    total_equity: string;
    total_market_value: string;
    valuation_hash: string;
    valued_at: string;
    weights: Record<string, string>;
  };
  "ValuationPrice": {
    close: string;
    currency: string;
    exchange: string;
    instrument_id: string;
    known_at: string;
    symbol: string;
    trade_date: string;
  };
  "ValuationPriceEvidence": {
    history_mode: string;
    prices: Array<OpenApiSchemas["ValuationPrice"]>;
    query_hash: string;
    reference_id: string;
    version_id: string;
  };
  "ValuationSummary": {
    checkpoint_id: string;
    id: string;
    price_version_id: string;
    recorded_at: string;
    total_equity: string;
    valuation_hash: string;
    valued_at: string;
  };
  "WatchlistCreate": {
    description?: string | null;
    name: string;
    stock_symbols?: Array<string>;
  };
  "WatchlistItemCreate": {
    market: string;
    note?: string | null;
    priority?: number;
    stop_loss_price?: number | string | null;
    symbol: string;
    target_price?: number | string | null;
  };
  "WatchlistItemRead": {
    created_at: string;
    id: string;
    market: string;
    note: string | null;
    priority: number;
    stop_loss_price: string | null;
    symbol: string;
    target_price: string | null;
    updated_at: string;
  };
  "WatchlistItemUpdate": {
    note?: string | null;
    priority?: number;
    stop_loss_price?: number | string | null;
    target_price?: number | string | null;
  };
  "WatchlistRead": {
    created_at: string;
    description: string | null;
    id: string;
    is_default: boolean;
    items: Array<OpenApiSchemas["WatchlistItemRead"]>;
    name: string;
    updated_at: string;
  };
  "WatchlistUpdate": {
    add_stock_symbols?: Array<string>;
    name?: string | null;
    remove_item_ids?: Array<string>;
  };
  "WealthQuantCompatibilityResponse": {
    automatic_model_adoption: boolean;
    broker_write_capability: boolean;
    capabilities: Array<string>;
    compatible: boolean;
    missing_capabilities: Array<string>;
    optional_dependencies: Record<string, boolean>;
    package_version: string;
    public_api_version: string;
    schema_versions: Record<string, string>;
  };
};
