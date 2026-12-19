// 此文件由后端 OpenAPI 自动生成，请勿手工编辑。
// 在 apps/api 目录运行：uv run python -m app.openapi_typescript --write

export type OpenApiSchemas = {
  "A1CohortInput-Input": {
    evidence_id: string;
    known_at: string;
    peer_scores: Record<string, unknown>;
  };
  "A1CohortInput-Output": {
    evidence_id: string;
    known_at: string;
    peer_scores: Record<string, unknown>;
  };
  "A1DisclosureInput-Input": {
    basis: string;
    disclosure_id: string;
    eps?: number | string | null;
    evidence_id: string;
    form: "quarter" | "cumulative" | "annual";
    kind: "forecast" | "express" | "statement";
    known_at: string;
    material: boolean;
    published_at: string;
  };
  "A1DisclosureInput-Output": {
    basis: string;
    disclosure_id: string;
    eps?: string | null;
    evidence_id: string;
    form: "quarter" | "cumulative" | "annual";
    kind: "forecast" | "express" | "statement";
    known_at: string;
    material: boolean;
    published_at: string;
  };
  "A1EPSInput-Input": {
    basis: string;
    evidence_id: string;
    known_at: string;
    period: string;
    value: number | string;
  };
  "A1EPSInput-Output": {
    basis: string;
    evidence_id: string;
    known_at: string;
    period: string;
    value: string;
  };
  "A1QualityInput-Input": {
    cash_flow?: number | string | null;
    evidence_id: string;
    gross_margin?: number | string | null;
    inventory?: number | string | null;
    net_profit?: number | string | null;
    prior_gross_margin?: number | string | null;
    prior_inventory?: number | string | null;
    prior_receivables?: number | string | null;
    prior_roic?: number | string | null;
    receivables?: number | string | null;
    recurring_profit?: number | string | null;
    roic?: number | string | null;
    sector_specific?: boolean;
  };
  "A1QualityInput-Output": {
    cash_flow?: string | null;
    evidence_id: string;
    gross_margin?: string | null;
    inventory?: string | null;
    net_profit?: string | null;
    prior_gross_margin?: string | null;
    prior_inventory?: string | null;
    prior_receivables?: string | null;
    prior_roic?: string | null;
    receivables?: string | null;
    recurring_profit?: string | null;
    roic?: string | null;
    sector_specific?: boolean;
  };
  "A1RankedEvent": {
    disclosure_id: string;
    event_available_at: string;
    hypothesis_id: string;
    project_id: string;
    symbol: string;
    value: string;
  };
  "A1ReactionInput-Input": {
    close: number | string;
    high: number | string;
    low: number | string;
    ma20?: number | string | null;
    previous_average_volume20?: number | string | null;
    volume?: number | string | null;
  };
  "A1ReactionInput-Output": {
    close: string;
    high: string;
    low: string;
    ma20?: string | null;
    previous_average_volume20?: string | null;
    volume?: string | null;
  };
  "A1ResearchPlan-Input": {
    alternate_scale?: number | string | null;
    alternate_scale_evidence_id?: string | null;
    annual_forecasts?: Array<OpenApiSchemas["A1EPSInput-Input"]> | null;
    as_of: string;
    cohort?: OpenApiSchemas["A1CohortInput-Input"] | null;
    confirmation_rule?: "legacy_excess" | "post_earnings_v2";
    disclosures: Array<OpenApiSchemas["A1DisclosureInput-Input"]>;
    expected_quarter?: OpenApiSchemas["A1EPSInput-Input"] | null;
    experiment: "A1-V0" | "A1-V1" | "A1-V2" | "A1-V3" | "A1-V4" | "A1-V5" | "A1-EXP01" | "A1-EXP02" | "A1-EXP03" | "A1-EXP04" | "A1-EXP05" | "A1-EXP06" | "A1-EXP07";
    governance_evidence_id?: string | null;
    industry_benchmark: string;
    liquidity_evidence_id?: string | null;
    market_evidence_id?: string | null;
    market_regime?: "M1" | "M2" | "M3" | "M4" | "M5" | "M6" | null;
    market_regime_evidence_id?: string | null;
    mode: "A1";
    period: string;
    quality?: OpenApiSchemas["A1QualityInput-Input"] | null;
    quarters?: Array<OpenApiSchemas["A1EPSInput-Input"]>;
    revision_window?: OpenApiSchemas["A1RevisionWindow"] | null;
    sessions?: Array<OpenApiSchemas["A1SessionInput-Input"]>;
    sustainability_evidence_id?: string | null;
    symbol: string;
    valuation_evidence_id?: string | null;
  };
  "A1ResearchPlan-Output": {
    alternate_scale?: string | null;
    alternate_scale_evidence_id?: string | null;
    annual_forecasts?: Array<OpenApiSchemas["A1EPSInput-Output"]> | null;
    as_of: string;
    cohort?: OpenApiSchemas["A1CohortInput-Output"] | null;
    confirmation_rule?: "legacy_excess" | "post_earnings_v2";
    disclosures: Array<OpenApiSchemas["A1DisclosureInput-Output"]>;
    expected_quarter?: OpenApiSchemas["A1EPSInput-Output"] | null;
    experiment: "A1-V0" | "A1-V1" | "A1-V2" | "A1-V3" | "A1-V4" | "A1-V5" | "A1-EXP01" | "A1-EXP02" | "A1-EXP03" | "A1-EXP04" | "A1-EXP05" | "A1-EXP06" | "A1-EXP07";
    governance_evidence_id?: string | null;
    industry_benchmark: string;
    liquidity_evidence_id?: string | null;
    market_evidence_id?: string | null;
    market_regime?: "M1" | "M2" | "M3" | "M4" | "M5" | "M6" | null;
    market_regime_evidence_id?: string | null;
    mode: "A1";
    period: string;
    quality?: OpenApiSchemas["A1QualityInput-Output"] | null;
    quarters?: Array<OpenApiSchemas["A1EPSInput-Output"]>;
    revision_window?: OpenApiSchemas["A1RevisionWindow"] | null;
    sessions?: Array<OpenApiSchemas["A1SessionInput-Output"]>;
    sustainability_evidence_id?: string | null;
    symbol: string;
    valuation_evidence_id?: string | null;
  };
  "A1ResearchRanking": {
    es?: Array<OpenApiSchemas["A1RankedEvent"]>;
    es_coverage?: number;
    events?: number;
    excluded_unavailable?: number;
    report_period?: string | null;
    sue?: Array<OpenApiSchemas["A1RankedEvent"]>;
    sue_coverage?: number;
    truncated?: boolean;
  };
  "A1RevisionWindow": {
    evidence_id: string;
    paired_analysts?: Array<unknown> | null;
    trading_days: Array<string>;
  };
  "A1SessionInput-Input": {
    close_at: string;
    evidence_id?: string | null;
    industry_overnight?: number | string | null;
    industry_return?: number | string | null;
    open_at: string;
    price_known_at?: string | null;
    reaction_bar?: OpenApiSchemas["A1ReactionInput-Input"] | null;
    stock_overnight?: number | string | null;
    stock_return?: number | string | null;
  };
  "A1SessionInput-Output": {
    close_at: string;
    evidence_id?: string | null;
    industry_overnight?: string | null;
    industry_return?: string | null;
    open_at: string;
    price_known_at?: string | null;
    reaction_bar?: OpenApiSchemas["A1ReactionInput-Output"] | null;
    stock_overnight?: string | null;
    stock_return?: string | null;
  };
  "A2AssessmentInput-Input": {
    company?: Record<string, OpenApiSchemas["A2Rating"]>;
    driver?: "structural" | "cyclical" | null;
    industry?: Record<string, OpenApiSchemas["A2Rating"]>;
    market_regime?: "M1" | "M2" | "M3" | "M4" | "M5" | "M6" | null;
    market_regime_evidence_id?: string | null;
    risk_evidence_id?: string | null;
    stage?: "S1" | "S2" | "S3" | "S4" | "S5" | "S6" | null;
    trend?: Record<string, OpenApiSchemas["A2TrendInput-Input"]>;
    valuation?: OpenApiSchemas["A2ValuationInput-Input"] | null;
    veto_evidence_id?: string | null;
  };
  "A2AssessmentInput-Output": {
    company?: Record<string, OpenApiSchemas["A2Rating"]>;
    driver?: "structural" | "cyclical" | null;
    industry?: Record<string, OpenApiSchemas["A2Rating"]>;
    market_regime?: "M1" | "M2" | "M3" | "M4" | "M5" | "M6" | null;
    market_regime_evidence_id?: string | null;
    risk_evidence_id?: string | null;
    stage?: "S1" | "S2" | "S3" | "S4" | "S5" | "S6" | null;
    trend?: Record<string, OpenApiSchemas["A2TrendInput-Output"]>;
    valuation?: OpenApiSchemas["A2ValuationInput-Output"] | null;
    veto_evidence_id?: string | null;
  };
  "A2AssessmentRead": {
    company_score?: string | null;
    industry_score?: string | null;
    trend_checks?: Record<string, boolean>;
    valuation?: OpenApiSchemas["A2ValuationRead"] | null;
  };
  "A2ChainInput": {
    measurement: string;
    oppose_id?: string | null;
    support_id?: string | null;
  };
  "A2ConfirmationInput": {
    evidence_id: string;
    metric: "sector_rs60" | "sector_slope60" | "weekly_breakout13" | "stock_slope60" | "earnings_revision" | "sector_breadth60";
  };
  "A2Rating": {
    evidence_id?: string | null;
    level: 0 | 1 | 2;
    measurement: string;
  };
  "A2ResearchPlan-Input": {
    as_of: string;
    assessment?: OpenApiSchemas["A2AssessmentInput-Input"] | null;
    confirmations?: Array<OpenApiSchemas["A2ConfirmationInput"]>;
    control: "industry_hold" | "trend" | "fundamental_only" | "complete" | "fixed_dynamic_exit" | "A2-EXP01" | "A2-EXP02" | "A2-EXP03" | "A2-EXP04" | "A2-EXP05" | "A2-EXP06";
    dimensions?: Record<string, string>;
    exit_rules?: Record<string, string>;
    industry_phase?: "concept" | "commercial_validation" | "early_adoption" | "scaling" | "mature" | null;
    links?: Record<string, OpenApiSchemas["A2ChainInput"]>;
    mode: "A2";
  };
  "A2ResearchPlan-Output": {
    as_of: string;
    assessment?: OpenApiSchemas["A2AssessmentInput-Output"] | null;
    confirmations?: Array<OpenApiSchemas["A2ConfirmationInput"]>;
    control: "industry_hold" | "trend" | "fundamental_only" | "complete" | "fixed_dynamic_exit" | "A2-EXP01" | "A2-EXP02" | "A2-EXP03" | "A2-EXP04" | "A2-EXP05" | "A2-EXP06";
    dimensions?: Record<string, string>;
    exit_rules?: Record<string, string>;
    industry_phase?: "concept" | "commercial_validation" | "early_adoption" | "scaling" | "mature" | null;
    links?: Record<string, OpenApiSchemas["A2ChainInput"]>;
    mode: "A2";
  };
  "A2Scenario-Input": {
    eps: number | string;
    pe: number | string;
  };
  "A2Scenario-Output": {
    eps: string;
    pe: string;
  };
  "A2ScenarioRead": {
    implied_eps: string;
    implied_eps_growth: string | null;
    price: string;
    relative_change: string;
  };
  "A2TrendInput-Input": {
    evidence_id: string;
    value: number | string;
  };
  "A2TrendInput-Output": {
    evidence_id: string;
    value: string;
  };
  "A2ValuationInput-Input": {
    current_eps: number | string;
    evidence_id: string;
    reference_price: number | string;
    scenarios: Record<string, OpenApiSchemas["A2Scenario-Input"]>;
  };
  "A2ValuationInput-Output": {
    current_eps: string;
    evidence_id: string;
    reference_price: string;
    scenarios: Record<string, OpenApiSchemas["A2Scenario-Output"]>;
  };
  "A2ValuationRead": {
    asymmetry_passes: boolean | null;
    base_eps_growth?: string | null;
    base_passes: boolean;
    base_to_bear: string | null;
    scenarios: Record<string, OpenApiSchemas["A2ScenarioRead"]>;
    valuation_expansion_dominates?: boolean | null;
  };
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
  "AdmissionBase": {
    account_id: string;
    portfolio_id: string;
    valuation_id: string;
  };
  "AdmissionCandidate-Input": {
    available_turnover_value?: number | string | null;
    cash_reserved?: number | string;
    cost_rate: number | string;
    earliest_sell_sessions: number;
    entry: number | string;
    execution_state?: "pass" | "veto" | "unknown";
    gap_loss_per_unit: number | string;
    instrument: string;
    invalidation: number | string;
    lot: number;
    market_state?: "pass" | "veto" | "unknown";
    max_executable_quantity?: number | null;
    minimum_cost: number | string;
    observed_at: string;
    sleeve: "A" | "B" | "C" | "D" | "E" | "F" | "ALLOC" | "UNCLASSIFIED";
    slices?: Array<OpenApiSchemas["AdmissionSlice-Input"]>;
    source_version: string;
    strategy_state?: "pass" | "veto" | "unknown";
  };
  "AdmissionCandidate-Output": {
    available_turnover_value?: string | null;
    cash_reserved?: string;
    cost_rate: string;
    earliest_sell_sessions: number;
    entry: string;
    execution_state?: "pass" | "veto" | "unknown";
    gap_loss_per_unit: string;
    instrument: string;
    invalidation: string;
    lot: number;
    market_state?: "pass" | "veto" | "unknown";
    max_executable_quantity?: number | null;
    minimum_cost: string;
    observed_at: string;
    sleeve: "A" | "B" | "C" | "D" | "E" | "F" | "ALLOC" | "UNCLASSIFIED";
    slices?: Array<OpenApiSchemas["AdmissionSlice-Output"]>;
    source_version: string;
    strategy_state?: "pass" | "veto" | "unknown";
  };
  "AdmissionGate": {
    layer: "systemic" | "portfolio" | "common_driver" | "strategy" | "execution";
    reasons: Array<string>;
    status: "pass" | "veto" | "unknown";
  };
  "AdmissionInput-Input": {
    available_cash?: number | string | null;
    candidate?: OpenApiSchemas["AdmissionCandidate-Input"] | null;
    cutoff: string;
    expected_sessions?: Array<string>;
    market_state?: "pass" | "veto" | "unknown";
    mode: "active" | "allocation";
    opening_cash: number | string;
    positions: Array<OpenApiSchemas["AdmissionPosition-Input"]>;
    scenarios: Array<OpenApiSchemas["AdmissionScenario-Input"]>;
    sessions?: Array<OpenApiSchemas["AdmissionSession-Input"]>;
  };
  "AdmissionInput-Output": {
    available_cash?: string | null;
    candidate?: OpenApiSchemas["AdmissionCandidate-Output"] | null;
    cutoff: string;
    expected_sessions?: Array<string>;
    market_state?: "pass" | "veto" | "unknown";
    mode: "active" | "allocation";
    opening_cash: string;
    positions: Array<OpenApiSchemas["AdmissionPosition-Output"]>;
    scenarios: Array<OpenApiSchemas["AdmissionScenario-Output"]>;
    sessions?: Array<OpenApiSchemas["AdmissionSession-Output"]>;
  };
  "AdmissionPolicy-Input": {
    daily_loss_limit: number | string;
    drawdown_limit: number | string;
    minimum_turnover_value: number | string;
    sector_limit: number | string;
    strategy_limit: number | string;
    stress_limit: number | string;
    theme_limit: number | string;
    trade_risk: number | string;
  };
  "AdmissionPolicy-Output": {
    daily_loss_limit: string;
    drawdown_limit: string;
    minimum_turnover_value: string;
    sector_limit: string;
    strategy_limit: string;
    stress_limit: string;
    theme_limit: string;
    trade_risk: string;
  };
  "AdmissionPosition-Input": {
    instrument: string;
    sleeve: "A" | "B" | "C" | "D" | "E" | "F" | "ALLOC" | "UNCLASSIFIED";
    slices?: Array<OpenApiSchemas["AdmissionSlice-Input"]>;
    value: number | string;
  };
  "AdmissionPosition-Output": {
    instrument: string;
    sleeve: "A" | "B" | "C" | "D" | "E" | "F" | "ALLOC" | "UNCLASSIFIED";
    slices?: Array<OpenApiSchemas["AdmissionSlice-Output"]>;
    value: string;
  };
  "AdmissionResult": {
    assumed_sell_delay_sessions: number | null;
    exposure: Record<string, Record<string, string>>;
    gates: Array<OpenApiSchemas["AdmissionGate"]>;
    maximum_quantity: number;
    mode: "cash" | "eligible_for_review" | "allocation_review";
    model_version: string;
    position_overlap: Record<string, Record<string, string>>;
    quantity_limits: Record<string, number>;
    scenarios: Array<OpenApiSchemas["AdmissionStress"]>;
    statistics: OpenApiSchemas["AdmissionStatistics"];
    unknown: Record<string, string>;
  };
  "AdmissionScenario-Input": {
    code: string;
    liquidity_multiplier?: number | string;
    locked_sessions?: number;
    loss: number | string;
    selectors: Record<string, Array<string>>;
  };
  "AdmissionScenario-Output": {
    code: string;
    liquidity_multiplier?: string;
    locked_sessions?: number;
    loss: string;
    selectors: Record<string, Array<string>>;
  };
  "AdmissionSession-Input": {
    available_at: string;
    benchmark_return?: number | string | null;
    cash_return?: number | string | null;
    cash_weight?: number | string | null;
    day: string;
    nav_return: number | string;
    turnover?: number | string | null;
  };
  "AdmissionSession-Output": {
    available_at: string;
    benchmark_return?: string | null;
    cash_return?: string | null;
    cash_weight?: string | null;
    day: string;
    nav_return: string;
    turnover?: string | null;
  };
  "AdmissionSlice-Input": {
    available_at: string;
    effective_on: string;
    expires_on?: string | null;
    labels: Record<string, Array<string>>;
    security: string;
    version: string;
    weight: number | string;
  };
  "AdmissionSlice-Output": {
    available_at: string;
    effective_on: string;
    expires_on?: string | null;
    labels: Record<string, Array<string>>;
    security: string;
    version: string;
    weight: string;
  };
  "AdmissionSource": {
    execution_environment_id: string;
    git_commit: string;
    source_tree_sha256: string;
  };
  "AdmissionStatistics": {
    annualized_volatility: number | null;
    cash_opportunity_cost: number | null;
    cash_ratio: string;
    downside_deviation: number | null;
    expected_shortfall_95: number | null;
    market_beta: number | null;
    max_drawdown: number | null;
    mean_turnover: number | null;
    observations: number;
  };
  "AdmissionStress": {
    affects_candidate: boolean;
    candidate_loss: string | null;
    code: string;
    contributions: Record<string, string>;
    coverage: string;
    liquidity_multiplier: string;
    locked_sessions: number;
    loss_ratio: string;
    monetary_loss: string;
  };
  "AdmissionStudyRead": {
    input_hash: string;
    request: OpenApiSchemas["AdmissionStudyRequest-Output"];
    result: OpenApiSchemas["AdmissionResult"];
    source: OpenApiSchemas["AdmissionSource"];
    valuation_hash?: string | null;
  };
  "AdmissionStudyRequest-Input": {
    evidence: string;
    inputs: OpenApiSchemas["AdmissionInput-Input"];
    origin: "synthetic" | "user_research" | "frozen_valuation";
    policy: OpenApiSchemas["AdmissionPolicy-Input"];
    valuation?: OpenApiSchemas["AdmissionBase"] | null;
  };
  "AdmissionStudyRequest-Output": {
    evidence: string;
    inputs: OpenApiSchemas["AdmissionInput-Output"];
    origin: "synthetic" | "user_research" | "frozen_valuation";
    policy: OpenApiSchemas["AdmissionPolicy-Output"];
    valuation?: OpenApiSchemas["AdmissionBase"] | null;
  };
  "AdmissionValuationSeed": {
    available_cash: string;
    cutoff: string;
    opening_cash: string;
    positions: Array<OpenApiSchemas["AdmissionPosition-Output"]>;
    reference: OpenApiSchemas["AdmissionBase"];
    symbols: Record<string, string>;
    valuation_hash: string;
  };
  "AdvantagePlan": {
    benchmark: string;
    conditions?: Array<OpenApiSchemas["ResearchFactorRange"]>;
    costs: string;
    direction?: -1 | 1;
    end: string;
    execution: string;
    factor?: string | null;
    health_window?: number;
    horizon: number;
    kind: "factor" | "edge";
    minimum_clusters?: number;
    parameter_variants?: Array<string>;
    parameters: string;
    regime?: "M0" | "M1" | "M2" | "M3" | "M4" | "M5" | "M6" | null;
    start: string;
    strategy?: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2" | null;
    universe: string;
    validation_start: string;
  };
  "AdvantageReportRead": {
    edge: OpenApiSchemas["EdgeDistributionRead"] | null;
    factor: OpenApiSchemas["AtlasFactorStudyRead"] | null;
    health: OpenApiSchemas["EdgeHealthRead"] | null;
    portfolio: OpenApiSchemas["EdgePortfolioRead"] | null;
    version: string;
  };
  "AdvantageStudyCreate": {
    design: "retrospective_holdout" | "prospective";
    plan: OpenApiSchemas["AdvantagePlan"];
    title: string;
  };
  "AdvantageStudyDetail": {
    created_at: string;
    design: "retrospective_holdout" | "prospective";
    edge_estimate?: OpenApiSchemas["EdgeEstimateRead"] | null;
    evaluated_at: string | null;
    evidence_id: string | null;
    fingerprint: string | null;
    id: string;
    origin: "project_evidence" | "synthetic" | null;
    plan: OpenApiSchemas["AdvantagePlan"];
    report: OpenApiSchemas["AdvantageReportRead"] | null;
    source_available: boolean | null;
    title: string;
  };
  "AdvantageStudyPage": {
    items: Array<OpenApiSchemas["AdvantageStudyRead"]>;
    next_cursor: string | null;
  };
  "AdvantageStudyRead": {
    created_at: string;
    design: "retrospective_holdout" | "prospective";
    evaluated_at: string | null;
    evidence_id: string | null;
    fingerprint: string | null;
    id: string;
    origin: "project_evidence" | "synthetic" | null;
    plan: OpenApiSchemas["AdvantagePlan"];
    source_available: boolean | null;
    title: string;
  };
  "AdvantageStudyRunInput": {
    as_of: string;
    calendar: Array<string>;
    events?: Array<OpenApiSchemas["EdgeSampleInput"]>;
    evidence_id: string;
    factors?: Array<OpenApiSchemas["FactorSampleInput"]>;
    health?: Array<OpenApiSchemas["HealthSessionInput"]>;
    origin: "project_evidence" | "synthetic";
    portfolio?: Array<OpenApiSchemas["PortfolioSessionInput"]>;
  };
  "AllocationCommand": {
    assignments: Record<string, "manual" | "quant" | "unassigned">;
    basis: string;
    manual: number | string;
    quant: number | string;
    reason: string;
    version: number;
  };
  "AllocationItem": {
    cost?: string;
    date: string;
    id: string;
    kind: "lot" | "dividend" | "interest" | "adjustment";
    method?: "manual" | "quant" | "unassigned";
    quantity?: string;
    realized?: string;
    symbol: string;
  };
  "AllocationTotal": {
    cash: string;
    cost?: string;
    method: "manual" | "quant" | "unassigned";
    realized?: string;
  };
  "AllocationView": {
    available: string;
    balance: string;
    basis: string;
    changed: boolean;
    currency: string;
    items: Array<OpenApiSchemas["AllocationItem"]>;
    reason: string;
    recorded_at: string | null;
    totals: Array<OpenApiSchemas["AllocationTotal"]>;
    version: number;
  };
  "AnnualEPSRead": {
    actual_eps: string | null;
    expected_eps: string | null;
    first_information_on: string | null;
    institutions: number;
    period: string;
    published_on: string;
    surprise: string | null;
  };
  "Anomaly": {
    history: number;
    observed_at: string | null;
    premium: number | null;
    rvol: number | null;
    source_ids?: Array<string>;
    symbol: string;
    volume_state: string;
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
  "AtlasFactorCardRead": {
    binding: "registered" | "library" | "specification" | "research_output";
    calculation: string;
    calculation_version: string;
    category_code?: string | null;
    code: string;
    data_source: string;
    definition_ids: Array<string>;
    direction: string;
    evidence: Record<string, string>;
    failure: string;
    group: string;
    hypothesis: string;
    missing_policy: string;
    name: string;
    parameters: Array<string>;
    role: "alpha" | "state" | "timing" | "risk" | "management";
    strategies: Array<string>;
    time_eligibility: string;
    universe: string;
  };
  "AtlasFactorSectionRead": {
    day: string;
    excess: number | null;
    members: number;
    net_long: number | null;
    rank_ic: number | null;
    regime: string;
    top_members: number;
  };
  "AtlasFactorSliceRead": {
    control: string;
    excluded_neutral_sections: number;
    groups: Record<string, number | null>;
    ic_sections: number;
    monotonicity: number | null;
    pairs: number;
    parameter: string;
    rank_ic: number | null;
    rank_icir: number | null;
    regime: string | null;
    rows: number;
    sample: string;
    sections: Array<OpenApiSchemas["AtlasFactorSectionRead"]>;
    top_complete_sections: number;
    top_excess_mean: number | null;
    top_net_mean: number | null;
  };
  "AtlasFactorStudyRead": {
    embargoed_rows: number;
    factor: string;
    slices: Array<OpenApiSchemas["AtlasFactorSliceRead"]>;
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
  "BacktestProvenanceRead": {
    artifact_hash: string;
    code: OpenApiSchemas["FrozenCodeRead"];
    datasets: Array<OpenApiSchemas["FrozenDatasetRead"]>;
    execution: OpenApiSchemas["FrozenExecutionRead"];
    ledger_report_hash: string;
    market: OpenApiSchemas["FrozenMarketRead"];
    request_hash: string;
    result_hash: string;
    run_id: string;
    signal_id: string;
    source_artifact_hash: string;
    source_record_hash: string;
    source_run_id: string;
    strategy: OpenApiSchemas["FrozenStrategyRead"];
    technical_run_id: string;
    validation_split?: "not_applicable";
  };
  "BacktestReturnSummary": {
    mean_excess_return: string | null;
    mean_log_growth: string | null;
    mean_net_return: string;
    observations: number;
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
  "BoardConstituentsRead": {
    board_index?: OpenApiSchemas["BoardIndexRead"] | null;
    constituent_basis?: "weight_snapshot" | "industry_membership" | "equal_weight_sample" | "stock_group" | null;
    constituent_count?: number | null;
    constituents?: Array<OpenApiSchemas["InstrumentMarketConstituentRead"]>;
    fields?: Array<OpenApiSchemas["InstrumentMarketFieldRead"]>;
    industry?: OpenApiSchemas["StockIndustryRead"] | null;
    listing_board?: OpenApiSchemas["StockListingBoard"] | null;
    nav_history?: Array<OpenApiSchemas["InstrumentMarketNavRead"]>;
    observation_date?: string | null;
    published_date?: string | null;
    source?: "TuShare" | "Wind" | "WealthQuant";
    status: "ok" | "empty" | "unavailable" | "unconfigured" | "permission" | "unsupported";
    stock_themes?: OpenApiSchemas["StockThemeMembershipsRead"] | null;
  };
  "BoardIndexRead": {
    kind: "published" | "calculated";
    name: string;
    relationship?: "measures_board" | "defines_membership" | "represents_board";
    symbol: string;
  };
  "BoxBreakout": {
    age: number;
    bottom_visits: number;
    box_bottom_price: number | null;
    box_return: number;
    box_top_price: number | null;
    box_width: number;
    breakout_volume_ratio: number | null;
    clearance_day: number;
    close_to_ma20?: number | null;
    current_clearance: number;
    first_clearance: number;
    ma5_crossed_ma10?: boolean;
    ma5_crossed_ma20?: boolean;
    ma_confirmation?: "close_above_ma20" | "ma5_crossed_both" | "both" | null;
    minimum_clearance: number;
    stage: "first_close" | "above_box" | "confirmed";
    top_visits: number;
  };
  "BoxBreakoutTiming": {
    confirmed: number;
    median_confirmation_lag: number | null;
    observed: number;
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
  "BrokerCheck": {
    adjustment_reason?: string | null;
    baseline: string | null;
    borrowed?: number | string;
    cash_adjustment?: number | string;
    contracts?: Array<OpenApiSchemas["FinancingContract"]> | null;
    credit: number | string;
    debt: number | string;
    financing_limit?: number | string | null;
    interest_paid?: number | string;
    repaid?: number | string;
    sellable: Record<string, number>;
    unpaid_interest?: number | string | null;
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
  "CandleMidpointRead": {
    body: number;
    full_range: number;
    origin_on: string;
  };
  "CandlePatternRuleRead": {
    code: "bullish" | "bearish" | "large_bullish" | "large_bearish" | "long_upper_shadow" | "long_lower_shadow" | "doji" | "gravestone_doji" | "dragonfly_doji" | "hammer" | "hanging_man" | "inverted_hammer" | "shooting_star" | "bullish_engulfing" | "bearish_engulfing" | "first_bearish" | "inside_bar" | "outside_bar" | "flat_bar" | "spinning_top";
    confirmation_rule?: string | null;
    description: string;
    label: string;
    rule: string;
  };
  "CandlePatternTagRead": {
    code: "bullish" | "bearish" | "large_bullish" | "large_bearish" | "long_upper_shadow" | "long_lower_shadow" | "doji" | "gravestone_doji" | "dragonfly_doji" | "hammer" | "hanging_man" | "inverted_hammer" | "shooting_star" | "bullish_engulfing" | "bearish_engulfing" | "first_bearish" | "inside_bar" | "outside_bar" | "flat_bar" | "spinning_top";
    confirmed_on: string | null;
    label: string;
    status: "observing" | "confirmed";
  };
  "CertificationCalendarEvidence": {
    query_hashes: Array<string>;
    reference_id: string;
    version_id: string;
  };
  "CertificationCheck": {
    code: "net_edge" | "benchmark" | "risk_adjusted" | "stability" | "multiplicity" | "cost_stress" | "concentration" | "independent_confirmation";
    observed: number | null;
    passed: boolean;
    reason: string;
    threshold: number | null;
  };
  "CertificationDay": {
    cash_weight?: number | null;
    cost_rate?: number | null;
    day: string;
    filled?: number | null;
    net: number;
    requested?: number | null;
    turnover?: number | null;
  };
  "CertificationExport": {
    finding: OpenApiSchemas["CertificationFinding"];
    registration: OpenApiSchemas["CertificationRegistration"];
    submission: OpenApiSchemas["CertificationSubmission"];
  };
  "CertificationFinding": {
    calendar_evidence?: OpenApiSchemas["CertificationCalendarEvidence"] | null;
    input_hash: string;
    origin: "synthetic" | "research_replay" | "managed";
    recorded_at: string;
    report: OpenApiSchemas["CertificationReport"];
    source_identity: string;
  };
  "CertificationFold": {
    test: OpenApiSchemas["CertificationWindow"];
    train: OpenApiSchemas["CertificationWindow"];
    validation: OpenApiSchemas["CertificationWindow"];
  };
  "CertificationPath": {
    adjusted_p: number | null;
    code: string;
    segments: Array<OpenApiSchemas["CertificationSegment"]>;
  };
  "CertificationPlan": {
    benchmark: string;
    calendar: Array<string>;
    calendar_exchange?: "SSE" | "SZSE" | "BSE";
    external_evidence_id?: string | null;
    folds: Array<OpenApiSchemas["CertificationFold"]>;
    forward: OpenApiSchemas["CertificationWindow"];
    holdout: OpenApiSchemas["CertificationWindow"];
    objective: string;
    policy: OpenApiSchemas["CertificationPolicy"];
    project_id: string;
    required_data?: Array<"security_master" | "raw_prices" | "adjusted_prices" | "total_return_benchmark" | "executability" | "corporate_actions" | "rules" | "financials" | "forecasts" | "sector_membership" | "theme_membership" | "events" | "etf_listing" | "intraday">;
    risk_benchmark: string;
    sub_strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
    trials: Array<OpenApiSchemas["CertificationTrial"]>;
    universe: string;
    validation_type: "historical_research" | "prospective";
  };
  "CertificationPolicy": {
    alpha: number;
    annual_risk_free: number;
    block: number;
    embargo: number;
    extra_cost_bps: number;
    horizon: number;
    maximum_drawdown: number;
    maximum_risk_vol_gap: number;
    maximum_top_trade_fraction: number;
    minimum_daily_excess: number;
    minimum_daily_net: number;
    minimum_daily_risk_excess: number;
    minimum_drawdown_improvement: number;
    minimum_neighbor_fraction: number;
    minimum_sessions: number;
    minimum_trades: number;
    objective: "incremental_return" | "risk_reduction";
    resamples: number;
    seed: number;
    top_trades: number;
  };
  "CertificationReceipt": {
    evidence_id: string;
    segment: string;
    trial: string;
  };
  "CertificationRegistration": {
    artifact_id: string;
    artifact_ids: Record<string, string>;
    parameter_hashes: Record<string, string>;
    plan_hash: string;
    registered_at: string;
    strategy_version_id: string;
    study: OpenApiSchemas["CertificationPlan"];
    version_ids: Record<string, string>;
  };
  "CertificationReport": {
    checks: Array<OpenApiSchemas["CertificationCheck"]>;
    model_version: string;
    net_lower: number | null;
    net_upper: number | null;
    paths: Array<OpenApiSchemas["CertificationPath"]>;
    point_in_time_issues: Array<string>;
    trades: OpenApiSchemas["CertificationTradeStats"];
  };
  "CertificationSegment": {
    annualized: number;
    benchmark_drawdown_improvement: number;
    benchmark_excess: number;
    calmar: number | null;
    code: string;
    cost_rate_sum: number | null;
    cumulative: number;
    expected_shortfall: number;
    fill_ratio: number | null;
    market_beta: number | null;
    max_drawdown: number;
    mean_cash_weight: number | null;
    mean_net: number;
    mean_turnover: number | null;
    risk_matched_excess: number;
    risk_vol_gap: number;
    sessions: number;
    sharpe: number | null;
    sortino: number | null;
    volatility: number;
  };
  "CertificationStamp": {
    active_from?: string | null;
    available_at: string;
    decision_at: string;
    evidence_id?: string | null;
    history: "historical" | "current_only";
    ingested_at: string;
    kind: "security_master" | "raw_prices" | "adjusted_prices" | "total_return_benchmark" | "executability" | "corporate_actions" | "rules" | "financials" | "forecasts" | "sector_membership" | "theme_membership" | "events" | "etf_listing" | "intraday";
    locator: string;
    observation_at: string;
    published_at?: string | null;
    revision_at?: string | null;
  };
  "CertificationSubmission": {
    calendar_reference_id?: string | null;
    origin: "synthetic" | "research_replay" | "managed";
    receipts?: Array<OpenApiSchemas["CertificationReceipt"]>;
    stamps?: Array<OpenApiSchemas["CertificationStamp"]>;
    support?: Record<string, string>;
    trades?: Array<OpenApiSchemas["CertificationTrade"]>;
    trials: Record<string, unknown>;
  };
  "CertificationTrade": {
    entry_day: string;
    exit_day: string;
    industry?: string | null;
    mae?: number | null;
    mfe?: number | null;
    net: number;
    net_pnl?: number | null;
    regime?: string | null;
  };
  "CertificationTradeBucket": {
    count: number;
    mean_net: number;
  };
  "CertificationTradeStats": {
    breakdown: Record<string, Record<string, OpenApiSchemas["CertificationTradeBucket"]>>;
    count: number;
    lower_mean_net: number | null;
    mean_held_sessions: number | null;
    mean_mae: number | null;
    mean_mfe: number | null;
    mean_net: number | null;
    payoff: number | null;
    profit_factor: number | null;
    top_gain_fraction: number | null;
    win_rate: number | null;
  };
  "CertificationTrial": {
    code: string;
    comparison_version_id?: string | null;
    description: string;
    parameter_overrides?: Record<string, unknown>;
    role: "primary" | "benchmark" | "risk_benchmark" | "neighbor" | "ablation" | "interaction" | "cost_stress";
  };
  "CertificationWindow": {
    end: string;
    start: string;
  };
  "ChartTurnoverAveragesRead": {
    amount: Record<string, number | null>;
    volume: Record<string, number | null>;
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
  "CompanyAnnouncementRead": {
    date_only: boolean;
    id: string;
    published_at: string;
    source_url: string | null;
    title: string;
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
  "CsrcPolicyNotice": {
    published_at: string;
    title: string;
    url: string;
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
  "DailyFamilyRoute": {
    active_paper_count: number;
    family: "fundamental_revaluation" | "sector_etf_rotation" | "leadership_momentum" | "market_rebound" | "stock_reversal" | "sentiment_events";
    market_fit: "priority" | "observe" | "pause" | null;
    status: "paused" | "observe" | "experiment" | "paper" | "needs_evidence" | "review";
    version_count: number;
  };
  "DailyFund-Input": {
    day: string;
    known_at: string;
    nav: number | string | null;
    shares: number | string | null;
    source_id: string;
    symbol: string;
    units_status: "verified" | "converted" | "unknown";
  };
  "DailyFund-Output": {
    day: string;
    known_at: string;
    nav: string | null;
    shares: string | null;
    source_id: string;
    symbol: string;
    units_status: "verified" | "converted" | "unknown";
  };
  "DailyMarket": {
    blocker?: "market_data" | "market_confirmation" | "market_risk" | null;
    breadth20?: number | null;
    breadth_sample?: number | null;
    dispersion?: number | null;
    dispersion_band?: "high" | "low" | null;
    engine_version?: string | null;
    environment?: "M1" | "M2" | "M3" | "M4" | "M5" | "M0" | "M6" | null;
    leaders?: Array<OpenApiSchemas["DailyMarketLeader"]>;
    retention?: number | null;
    risk?: "low" | "normal" | "high" | "veto" | "unknown" | null;
    status: "loading" | "ok" | "incomplete" | "unconfigured" | "unavailable";
    trade_date?: string | null;
  };
  "DailyMarketLeader": {
    name: string;
    relative_log_return20: number;
    symbol: string;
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
  "DailyRoutine": {
    last_entry: OpenApiSchemas["DailyRoutineRead"] | null;
    period_start: string;
    phase: "pre_open" | "intraday" | "post_close" | "weekly" | "monthly" | "quarterly";
  };
  "DailyRoutineCreate": {
    note: string;
    phase: "pre_open" | "intraday" | "post_close" | "weekly" | "monthly" | "quarterly";
  };
  "DailyRoutinePage": {
    items: Array<OpenApiSchemas["DailyRoutineRead"]>;
    next_cursor: string | null;
  };
  "DailyRoutineRead": {
    decision: "cash" | "research";
    families?: Array<OpenApiSchemas["DailyFamilyRoute"]>;
    id: string;
    market: OpenApiSchemas["DailyMarket"];
    note: string;
    period_start: string;
    phase: "pre_open" | "intraday" | "post_close" | "weekly" | "monthly" | "quarterly";
    reason?: "market_risk" | "market_data" | "market_confirmation" | "no_qualified_edge" | "case_review_required" | "qualified_research" | null;
    recorded_at: string;
    snapshot_hash: string;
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
  "Decision": {
    action: "review" | "reject";
    decision_id?: string | null;
    note?: string;
    revision: number;
  };
  "DecisionCreate": {
    account_id: string;
    evidence_hash: string;
    opportunity_id?: string | null;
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
    opportunity?: OpenApiSchemas["FrozenOpportunity"] | null;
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
    opportunity_id?: string | null;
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
  "DisclosedStockPosition": {
    change_shares: string | null;
    disclosed_on: string;
    entity: OpenApiSchemas["Entity"];
    float_ratio: string | null;
    holder: string;
    previous_report_on: string | null;
    report_on: string;
    shares: string;
  };
  "EarlyUptrendTiming": {
    already_detected: number;
    detected_later: number;
    median_lead_sessions: number | null;
    observed: number;
  };
  "EarningsBoardRead": {
    annual?: OpenApiSchemas["AnnualEPSRead"] | null;
    annual_status: "ok" | "partial" | "empty" | "unconfigured" | "permission" | "unavailable";
    forecast_status: "ok" | "partial" | "empty" | "unconfigured" | "permission" | "unavailable";
    quarterly?: OpenApiSchemas["QuarterlyEPSRead"] | null;
    quarterly_status: "ok" | "partial" | "empty" | "unconfigured" | "permission" | "unavailable";
  };
  "EarningsEventRead": {
    abnormal_overnight: string | null;
    close_location?: string | null;
    cohort_size?: number | null;
    confirmation: "pending" | "confirmed" | "unconfirmed";
    confirmation_path?: "first_session" | "follow_up_breakout" | null;
    disclosure_status: "selected" | "missing" | "conflict";
    event_available_at: string | null;
    feedback_car: Record<string, string | null>;
    first_disclosure_id: string | null;
    forecast_revision: string | null;
    forecast_revision_30?: string | null;
    holding_windows?: Array<number>;
    later_material_disclosures: number;
    next_session_open_at: string | null;
    overnight_return?: string | null;
    reaction_close_at: string | null;
    reaction_excess_return: string | null;
    revision_breadth_30?: string | null;
    signal_known_at: string | null;
    sue: string | null;
    sue_observations: number;
    sue_signal?: boolean | null;
    surprise: string | null;
    surprise_basis: "expected_eps" | "alternate_scale" | null;
    surprise_signal?: boolean | null;
    top_sue_quintile?: boolean | null;
    volume_ratio?: string | null;
  };
  "EarningsValuationRead": {
    cash_dividend_return: string;
    earnings_log_return: string;
    holding_return: string;
    price_log_return: string;
    price_return: string;
    valuation_log_return: string;
  };
  "EarningsValuationScenario": {
    cash_dividend_per_share: number | string;
    end_eps: number | string;
    end_pe: number | string;
    start_eps: number | string;
    start_pe: number | string;
  };
  "EdgeClustersRead": {
    confidence_lower: number | null;
    confidence_state: "insufficient" | "positive" | "negative" | "uncertain";
    confidence_upper: number | null;
    cycles: number;
    dates: number;
    dependent_blocks: number;
    effective_count: number;
    largest_theme_share: number | null;
    overlap_blocks: number;
    themes: number;
  };
  "EdgeContributionCorrelationRead": {
    correlation: number | null;
    left: string;
    right: string;
  };
  "EdgeContributionRead": {
    active_days: number;
    mean_allocation: number;
    mean_contribution: number;
    strategy: string;
  };
  "EdgeDistributionRead": {
    embargoed: number;
    missing_conditions: number;
    reference: OpenApiSchemas["EdgeDistributionSampleRead"];
    supplied: number;
    unmatched: number;
    validation: OpenApiSchemas["EdgeDistributionSampleRead"];
  };
  "EdgeDistributionSampleRead": {
    avg_loss: number | null;
    avg_win: number | null;
    benchmark_increment: number | null;
    benchmark_pairs: number;
    cash: number;
    clusters: OpenApiSchemas["EdgeClustersRead"];
    histogram: Array<OpenApiSchemas["EdgeReturnBinRead"]>;
    known_outcomes: number;
    matched: number;
    median_net_return?: number | null;
    net_expectancy: number | null;
    occupied_mean: number | null;
    payoff: number | null;
    positive_ratio: number | null;
    return_quantile_10?: number | null;
    return_quantile_90?: number | null;
    sample: string;
    tail_loss: number | null;
  };
  "EdgeEquityRead": {
    cash_weight: number;
    day: string;
    equity: number;
  };
  "EdgeEstimateRead": {
    as_of: string;
    benchmark_excess_return: number | null;
    calculation_version: string;
    certification_level?: "L0" | "L1" | "L2" | "L3" | "L4" | "L5" | "L6" | null;
    confidence_lower: number | null;
    confidence_upper: number | null;
    effective_sample_count: number | null;
    horizon: number;
    input_fingerprint: string | null;
    known_outcome_count: number;
    mean_net_return: number | null;
    median_net_return: number | null;
    positive_return_ratio: number | null;
    regime: "M0" | "M1" | "M2" | "M3" | "M4" | "M5" | "M6" | null;
    return_quantile_10: number | null;
    return_quantile_90: number | null;
    sample_count: number;
    strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2" | null;
    strategy_version?: string | null;
    transaction_cost_model: string;
    validation_status: "insufficient" | "historical_holdout" | "prospective" | "synthetic" | "source_unavailable";
  };
  "EdgeHealthPointRead": {
    end: string;
    false_breakout_rate: number | null;
    fill_rate: number | null;
    historical_blocks: number;
    measured_sessions: number;
    net_ev: number | null;
    payoff: number | null;
    percentile: number | null;
    regimes: Record<string, number>;
    rolling_rank_ic: number | null;
    signals_per_session: number | null;
    slippage_bps: number | null;
    start: string;
    status: "insufficient" | "normal" | "watch" | "pause" | "review";
    tail_loss: number | null;
  };
  "EdgeHealthRead": {
    reference_ev: number | null;
    state: "insufficient" | "normal" | "watch" | "pause" | "review";
    window_sessions: number;
    windows: Array<OpenApiSchemas["EdgeHealthPointRead"]>;
  };
  "EdgePortfolioRead": {
    correlations: Array<OpenApiSchemas["EdgeContributionCorrelationRead"]>;
    drawdown: number | null;
    equity: Array<OpenApiSchemas["EdgeEquityRead"]>;
    mean_cash_weight: number | null;
    missing_sessions: number;
    net_return: number | null;
    state: "complete" | "incomplete";
    strategy: Array<OpenApiSchemas["EdgeContributionRead"]>;
  };
  "EdgeReturnBinRead": {
    count: number;
    lower: number | null;
    upper: number | null;
  };
  "EdgeSampleInput": {
    at: string;
    benchmark_return: number | null;
    cash?: boolean;
    conditions_known_at: string;
    cycle: string;
    event: string;
    exit_on: string;
    net_return: number | null;
    occupied_sessions: number | null;
    outcome_known_at: string | null;
    regime: "M0" | "M1" | "M2" | "M3" | "M4" | "M5" | "M6";
    strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
    theme: string;
    values?: Record<string, number | null>;
  };
  "Entity": {
    aliases?: Array<string>;
    group: string;
    id: string;
    name: string;
    tier: string;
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
  "EtfShareObservation": {
    change_shares: string | null;
    day: string;
    shares: string | null;
  };
  "EventBoardRead": {
    announcement_status: "ok" | "partial" | "empty" | "unconfigured" | "permission" | "unavailable";
    announcements?: Array<OpenApiSchemas["CompanyAnnouncementRead"]>;
    configured_themes?: number;
    scanned_themes?: number;
    theme_date?: string | null;
    theme_status: "ok" | "partial" | "empty" | "unconfigured" | "permission" | "unavailable";
    themes?: Array<OpenApiSchemas["ThemeExpansionRead"]>;
  };
  "EventScoreInput": {
    market_response: number;
    novelty: number;
    reliability: number;
    remaining_space: number;
    significance: number;
    transmission: number;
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
  "ExitComparisonRead": {
    arm: string;
    capture: number | null;
    closed: number;
    early: number;
    giveback: number | null;
    mean_net_return: number | null;
    paired: number;
    paired_delta: number | null;
    portfolio: OpenApiSchemas["ProtectionPortfolioRead"];
    recovery_covered: number;
    recovery_rate: number | null;
    unresolved: number;
    x1: number;
  };
  "ExitOutcomeRead": {
    arm: string;
    capture: number | null;
    execution: OpenApiSchemas["HoldingExecutionRead"];
    giveback: number | null;
    gross_r: number | null;
    price_drawdown: number | null;
    recovered: boolean | null;
    trigger: OpenApiSchemas["TriggerRead"] | null;
  };
  "ExpectancyRead": {
    break_even_win_rate: string | null;
    expected_net_return: string;
    payoff_ratio: string | null;
    recovery: Array<OpenApiSchemas["LossRecovery"]>;
  };
  "ExpectancyScenario": {
    average_loss_percent: number | string;
    average_win_percent: number | string;
    round_trip_cost_percent: number | string;
    win_rate_percent: number | string;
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
    manual_balances?: OpenApiSchemas["ManualBalances"] | null;
    period_end: string | null;
    period_start: string | null;
    portfolio_id: string;
    postings: Array<OpenApiSchemas["FactPostingRead"]>;
    review_version: number;
    row_count: number;
    rows: Array<OpenApiSchemas["FactRow"]>;
    source_file_name: string;
    source_kind?: "statement" | "manual";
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
    source_kind?: "statement" | "manual";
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
  "FactorCatalogEntryRead": {
    category: OpenApiSchemas["FactorCategoryRead"];
    consolidated?: Array<OpenApiSchemas["FactorConsolidationRead"]>;
    coverage: OpenApiSchemas["FactorCoverageRead"];
    definition: OpenApiSchemas["FactorSummaryRead"] | null;
    factor_id: string;
    is_default_definition: boolean;
    object_types: Array<"stock" | "etf" | "market_board" | "industry_board" | "theme_board" | "custom_board">;
    value_transform: "log" | "log1p" | null;
    window: string | null;
  };
  "FactorCatalogRead": {
    categories: Array<OpenApiSchemas["FactorCategoryRead"]>;
    daily_evaluations?: Record<string, OpenApiSchemas["FactorDailySummary"]>;
    entries: Array<OpenApiSchemas["FactorCatalogEntryRead"]>;
    evaluation_missing_inputs?: Record<string, Array<string>>;
    research_card_counts: Record<string, number>;
    source_identity: string;
    window_templates?: Array<OpenApiSchemas["FactorWindowTemplateRead"]>;
  };
  "FactorCategoryRead": {
    code: string;
    description: string;
    group_code: string;
    group_name: string;
    name: string;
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
  "FactorConsolidationRead": {
    preferred: string;
    previous: string;
    previous_category: OpenApiSchemas["FactorCategoryRead"];
    previous_code: string | null;
    previous_label: string | null;
    reason: string;
  };
  "FactorCorrelationCellRead": {
    common_count: number;
    correlation: number | null;
    section_count: number;
    status: "available" | "no_overlap" | "insufficient" | "constant";
    used_count: number;
  };
  "FactorCorrelationClusterRead": {
    members: Array<number>;
    minimum_absolute_correlation: number;
  };
  "FactorCorrelationColumnRead": {
    definition_id: string | null;
    eligible_count: number;
    factor_id: string;
    message?: string | null;
    name: string;
    status: "available" | "no_data" | "unsupported";
    value_transform?: string | null;
    window?: string | null;
  };
  "FactorCorrelationRead": {
    as_of?: string | null;
    clusters?: Array<OpenApiSchemas["FactorCorrelationClusterRead"]>;
    columns?: Array<OpenApiSchemas["FactorCorrelationColumnRead"]>;
    increment?: OpenApiSchemas["FactorIncrementRead"] | null;
    matrix?: Array<Array<OpenApiSchemas["FactorCorrelationCellRead"]>>;
    message?: string | null;
    method: "spearman" | "pearson";
    mode?: "cross_section" | "time_series" | null;
    scope?: OpenApiSchemas["FactorCorrelationScopeRead"] | null;
    state: "available" | "no_data" | "unsupported";
    threshold: number;
  };
  "FactorCorrelationScopeRead": {
    end: string;
    groups: Array<string>;
    object_type: "stock" | "etf" | "market_board" | "industry_board" | "theme_board" | "custom_board";
    start: string;
    symbols: Array<string>;
  };
  "FactorCoverageRead": {
    code: string;
    field: string | null;
    formula: string;
    name: string;
    note: string;
    status: "registered" | "fixed_cross_section" | "missing_dependencies";
    usage_tags?: Array<"predictor" | "risk" | "control">;
  };
  "FactorDailySummary": {
    checked_at: string;
    closed_through?: string | null;
    coverage_rate?: number | null;
    covered_entity_count?: number | null;
    evaluated_at?: string | null;
    evaluation_id?: string | null;
    expansion?: "running" | "limited" | "retry" | null;
    first_ic_date?: string | null;
    horizon?: number;
    ic?: number | null;
    ic_positive_ratio?: number | null;
    ic_section_count?: number | null;
    ic_values?: Array<number | null>;
    latest_pair_date?: string | null;
    long_short_return?: number | null;
    market_wide?: boolean | null;
    missing_metrics?: Array<string> | null;
    mode?: string | null;
    monotonicity?: number | null;
    object_type?: string | null;
    paired_count?: number | null;
    pearson_icir?: number | null;
    pool_count?: number | null;
    pool_preview?: Array<string>;
    rank_counts?: Array<number>;
    rank_dates?: Array<string>;
    rank_ic?: number | null;
    rank_ic_interval?: Array<number> | null;
    rank_ic_p_value?: number | null;
    rank_ic_positive_ratio?: number | null;
    rank_ic_q_value?: number | null;
    rank_icir?: number | null;
    rank_series?: Array<number>;
    sample_end?: string | null;
    sample_start?: string | null;
    spread_values?: Array<number | null>;
    state: "available" | "sampled" | "insufficient" | "no_data" | "unsupported" | "pending" | "failed";
    top_bucket_target_turnover?: number | null;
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
    consolidation?: OpenApiSchemas["FactorConsolidationRead"] | null;
    coverage: OpenApiSchemas["FactorCoverageRead"];
    dependencies: Array<OpenApiSchemas["FactorDependencyRead"]>;
    eligibility_lag_sessions: number;
    etf_dependencies: Array<OpenApiSchemas["FactorDependencyRead"]>;
    factor: OpenApiSchemas["FactorSummaryRead"];
    fields: Array<OpenApiSchemas["SourceApiFieldRead"]>;
    hypothesis: string | null;
    invalidation_conditions: Array<string>;
    knowledge_time_field: string;
    metadata: OpenApiSchemas["FactorMetadataRead"];
    minimum_observations: number;
    object_types: Array<"stock" | "etf" | "market_board" | "industry_board" | "theme_board" | "custom_board">;
    output_column: string;
    parameter_options?: Array<OpenApiSchemas["FactorParameterOptionRead"]>;
    parameters: Record<string, unknown>;
    source_identity: string;
    version: number;
    window_end_lag: number;
    window_length: number;
    window_template?: OpenApiSchemas["FactorWindowTemplateRead"] | null;
    window_unit: string;
  };
  "FactorIncrementRead": {
    baseline_rank_ic?: number | null;
    baseline_rmse?: number | null;
    candidate: number;
    delta_rank_ic?: number | null;
    evidence_id?: string | null;
    expanded_rank_ic?: number | null;
    expanded_rmse?: number | null;
    holdout_start: string;
    horizon: number;
    message?: string | null;
    scored_days: number;
    status: "available" | "no_data" | "unsupported";
    test_days: number;
    test_rows: number;
    train_days: number;
    train_rows: number;
  };
  "FactorLifecycleEventRead": {
    action: string;
    actor_subject: string;
    context: Record<string, unknown>;
    created_at: string;
    previous_stage: "candidate" | "implemented" | "validated" | "approved" | "monitoring" | "paused" | "deprecated" | null;
    reason: string;
    revision: number;
    stage: "candidate" | "implemented" | "validated" | "approved" | "monitoring" | "paused" | "deprecated";
  };
  "FactorLifecycleListRead": {
    records: Array<OpenApiSchemas["FactorLifecycleRead"]>;
    studies: Array<OpenApiSchemas["FactorLifecycleStudyRead"]>;
  };
  "FactorLifecycleRead": {
    definition_id: string;
    events: Array<OpenApiSchemas["FactorLifecycleEventRead"]>;
    id: string;
    next_review_at: string | null;
    policy: OpenApiSchemas["FactorMonitoringPolicy"] | null;
    revision: number;
    scope_hash: string;
    stage: "candidate" | "implemented" | "validated" | "approved" | "monitoring" | "paused" | "deprecated";
    study: OpenApiSchemas["FactorLifecycleStudyRead"] | null;
  };
  "FactorLifecycleStudyRead": {
    created_at: string;
    cutoff: string;
    evaluation_id: string;
    id: string;
    metrics: Record<string, number | string | null>;
    scope: OpenApiSchemas["FactorLifecycleStudyScopeRead"];
  };
  "FactorLifecycleStudyScopeRead": {
    benchmark: string;
    bucket_count: number;
    definition_hash: string;
    definition_id: string;
    definition_version: number;
    direction: number;
    end: string;
    factor_id: string;
    group_codes: Array<string>;
    group_kind: string | null;
    group_known_at: string | null;
    holdout_start: string | null;
    horizon: number;
    market_environment: string;
    object_type: string;
    sample_dates: Array<string>;
    sample_end: string;
    sample_start: string;
    standard_versions: Record<string, string>;
    start: string;
    statement_use: string;
    symbols: Array<string>;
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
  "FactorMetadataRead": {
    availability_rule: string | null;
    candidate_horizons: Array<number>;
    description: string;
    expected_direction: "positive" | "negative" | "conditional" | "non_monotonic" | "unknown";
    factor_id: string;
    input_missing_policies: Array<"error" | "drop_output" | "propagate" | "constant">;
    intermediate_factors: Array<string>;
    native_frequency: string | null;
    observation_timing: "end_of_day" | "market_open" | null;
    output_frequency: string | null;
    requires_history_start: boolean;
    research_status: "draft" | "evaluated" | "approved" | "deprecated";
    roles: Array<"alpha_candidate" | "risk_exposure" | "control" | "environment" | "trend_indicator">;
    sources: Array<OpenApiSchemas["FactorReferenceRead"]>;
    warmup_sessions: number | null;
  };
  "FactorMonitoringPolicy": {
    interval_days: number;
    max_coverage_drop: number;
    max_iqr_shift: number;
    max_rank_ic_drop: number;
  };
  "FactorMonitoringPublicationRead": {
    alerts: Array<string>;
    baseline: string;
    changes: Record<string, number | null>;
    observation: string;
    versions_changed: boolean;
  };
  "FactorPageRead": {
    end: string;
    next_cursor: string | null;
    observed_through: string;
    source_retrieved_at: string | null;
    start: string;
    symbols: Array<string>;
  };
  "FactorParameterComparisonRead": {
    common_samples: Array<OpenApiSchemas["FactorParameterSamplesRead"]>;
    horizons: Array<number>;
    mode: "cross_section" | "time_series";
    registered_count: number;
    sample_start?: string | null;
    selected_definition: string;
    variants: Array<OpenApiSchemas["FactorParameterVariantRead"]>;
  };
  "FactorParameterOptionRead": {
    definition_id: string;
    label: string;
  };
  "FactorParameterSamplesRead": {
    horizon: number;
    paired_count: number;
  };
  "FactorParameterVariantRead": {
    coverage_rate?: number | null;
    definition_id: string;
    label: string;
    message?: string | null;
    metrics?: Array<OpenApiSchemas["FactorResearchHorizonRead"]>;
    status: "available" | "no_data" | "no_labels" | "no_variation" | "unsupported";
  };
  "FactorPreviewSelectionCreate": {
    horizon?: 1 | 5 | 20 | 60 | null;
    object_type?: "stock" | "etf" | "market_board" | "industry_board" | "theme_board" | "custom_board" | null;
    view?: "complete" | "report" | "values";
  };
  "FactorPriceOverlayRead": {
    definition_hash: string;
    feature_versions: Array<string>;
    name: string;
    rows: Array<OpenApiSchemas["FactorValueRowRead"]>;
    unit: string;
  };
  "FactorPublicationDetail": {
    comparison?: OpenApiSchemas["FactorCorrelationRead"] | null;
    created_at: string;
    id: string;
    kind: "study" | "comparison" | "monitoring";
    monitoring?: OpenApiSchemas["FactorMonitoringPublicationRead"] | null;
    scope: OpenApiSchemas["FactorPublicationScope"];
    study?: OpenApiSchemas["FactorResearchRead"] | null;
    subjects: Array<string>;
  };
  "FactorPublicationScope": {
    end: string;
    group_codes?: Array<string>;
    groups?: Array<string>;
    horizon?: number | null;
    object_type: "stock" | "etf" | "market_board" | "industry_board" | "theme_board" | "custom_board";
    start: string;
    symbols: Array<string>;
  };
  "FactorPublicationSummary": {
    created_at: string;
    id: string;
    kind: "study" | "comparison" | "monitoring";
    scope: OpenApiSchemas["FactorPublicationScope"];
    subjects: Array<string>;
  };
  "FactorReferenceRead": {
    title: string;
    url: string | null;
  };
  "FactorResearchChartsRead": {
    coverage: Array<OpenApiSchemas["FactorResearchCoveragePointRead"]>;
    latest_pair_date: string | null;
    paired_count: number;
    rank_ic_histogram: Array<OpenApiSchemas["FactorResearchHistogramBinRead"]>;
    rank_ic_rolling: Array<OpenApiSchemas["FactorResearchRollingPointRead"]>;
    rolling_sections: number;
    scatter: Array<OpenApiSchemas["FactorResearchPairRead"]>;
  };
  "FactorResearchChecksRead": {
    market_applicability: "pending";
    net_of_costs: "pending";
  };
  "FactorResearchCoveragePointRead": {
    date: string;
    expected_count: number;
    mature_count: number;
    valid_count: number;
  };
  "FactorResearchCoverageRead": {
    abnormal_count?: number | null;
    abnormal_rate?: number | null;
    coverage_rate: number | null;
    covered_entity_count?: number | null;
    decision_timing?: "market_open" | "end_of_day";
    expected_count: number;
    late_count: number;
    missing_count?: number | null;
    missing_rate?: number | null;
    missing_timestamp_count: number;
    timing_status: "passed" | "excluded" | "not_checked";
    valid_count: number;
  };
  "FactorResearchEconomicsRead": {
    top_bucket_target_turnover?: number | null;
    turnover_transition_count?: number;
  };
  "FactorResearchEvaluationRead": {
    charts?: OpenApiSchemas["FactorResearchChartsRead"] | null;
    checks?: OpenApiSchemas["FactorResearchChecksRead"] | null;
    comparison_sample?: "common" | "per_horizon";
    coverage?: OpenApiSchemas["FactorResearchCoverageRead"] | null;
    cutoff?: string | null;
    economics?: OpenApiSchemas["FactorResearchEconomicsRead"] | null;
    evaluation_id?: string | null;
    group_returns?: Array<OpenApiSchemas["FactorResearchGroupRead"]>;
    holdout_start?: string | null;
    horizon: number;
    horizon_comparison?: Array<OpenApiSchemas["FactorResearchHorizonRead"]>;
    ic?: number | null;
    ic_positive_ratio?: number | null;
    ic_section_count?: number;
    ic_series?: Array<OpenApiSchemas["FactorResearchICRead"]>;
    independence?: OpenApiSchemas["FactorResearchIndependenceRead"] | null;
    long_short_return?: number | null;
    market_conditions?: Array<OpenApiSchemas["FactorResearchMarketConditionRead"]>;
    market_segments?: Array<OpenApiSchemas["FactorResearchMarketSegmentRead"]>;
    mode?: "cross_section" | "time_series" | null;
    monotonicity?: number | null;
    paired_count: number;
    parameter_comparison?: OpenApiSchemas["FactorParameterComparisonRead"] | null;
    parameter_comparison_message?: string | null;
    pearson_icir?: number | null;
    rank_ic?: number | null;
    rank_ic_interval?: Array<number> | null;
    rank_ic_p_value?: number | null;
    rank_ic_positive_ratio?: number | null;
    rank_ic_q_value?: number | null;
    rank_icir?: number | null;
    sample_end?: string | null;
    sample_start?: string | null;
  };
  "FactorResearchFeasibilityRead": {
    elapsed_seconds?: number | null;
    standard_source_count?: number | null;
  };
  "FactorResearchGroupRead": {
    excess_returns?: Record<string, number> | null;
    long_short_return?: number | null;
    returns: Record<string, number>;
    sample_date: string;
  };
  "FactorResearchHistogramBinRead": {
    count: number;
    lower: number;
    upper: number;
  };
  "FactorResearchHorizonRead": {
    horizon: number;
    ic?: number | null;
    ic_positive_ratio?: number | null;
    ic_section_count?: number;
    long_short_return?: number | null;
    paired_count: number;
    pearson_icir?: number | null;
    rank_ic?: number | null;
    rank_ic_interval?: Array<number> | null;
    rank_ic_p_value?: number | null;
    rank_ic_positive_ratio?: number | null;
    rank_ic_q_value?: number | null;
    rank_icir?: number | null;
  };
  "FactorResearchICRead": {
    cross_section: string;
    ic: number;
    observation_count: number;
    rank_ic: number;
  };
  "FactorResearchIndependenceRead": {
    cross_section_count: number;
    rank_correlation?: number | null;
    reference_definition: string;
    residual_variance_share?: number | null;
  };
  "FactorResearchMarketConditionRead": {
    benchmark: string;
    condition: "up" | "flat" | "down";
    cross_section_count: number;
    rank_ic: number;
  };
  "FactorResearchMarketSegmentRead": {
    axis: "industry" | "size";
    cross_section_count: number;
    group: string;
    paired_count: number;
    rank_ic: number;
  };
  "FactorResearchPairRead": {
    date: string;
    entity_id: string;
    forward_return: number;
    percentile?: number | null;
    value: number;
  };
  "FactorResearchRead": {
    closed_through?: string | null;
    definition_hash?: string | null;
    evaluated_at?: string | null;
    evaluation?: OpenApiSchemas["FactorResearchEvaluationRead"] | null;
    evaluation_message?: string | null;
    expansion?: "running" | "retry" | null;
    feasibility?: OpenApiSchemas["FactorResearchFeasibilityRead"] | null;
    horizon_views?: Array<OpenApiSchemas["FactorResearchEvaluationRead"]>;
    message?: string | null;
    rows: Array<OpenApiSchemas["FactorResearchRowRead"]>;
    sample_gaps?: Array<OpenApiSchemas["FactorResearchSampleGapRead"]>;
    sample_profile?: "recent" | "expanded" | "sampled" | null;
    scope?: OpenApiSchemas["FactorResearchScopeRead"] | null;
    state: "available" | "no_data" | "unsupported" | "pending";
    value_rows_total?: number | null;
  };
  "FactorResearchRollingPointRead": {
    date: string;
    rank_ic: number;
  };
  "FactorResearchRowRead": {
    entity_id: string;
    sample_date: string;
    value: number | null;
  };
  "FactorResearchSampleGapRead": {
    message?: string | null;
    missing_inputs: Array<string>;
    object_type: "stock" | "etf" | "market_board" | "industry_board" | "theme_board" | "custom_board";
  };
  "FactorResearchScopeRead": {
    benchmark?: string | null;
    direction?: number;
    end: string;
    group_codes?: Array<string>;
    holdout_start?: string | null;
    horizon?: number | null;
    market_environment?: "all" | "benchmark_up" | "benchmark_flat" | "benchmark_down";
    market_wide?: boolean;
    object_type: "stock" | "etf" | "market_board" | "industry_board" | "theme_board" | "custom_board";
    start: string;
    symbols?: Array<string>;
  };
  "FactorRunSummary": {
    direction: -1 | 1;
    factor: string;
    horizon: 1 | 5;
  };
  "FactorSampleInput": {
    at: string;
    benchmark_return: number | null;
    exit_on: string;
    feature_known_at: string;
    gross_return: number | null;
    industry: string | null;
    label_known_at: string | null;
    market_cap: number | null;
    net_return: number | null;
    parameter?: string;
    regime: "M0" | "M1" | "M2" | "M3" | "M4" | "M5" | "M6";
    security: string;
    value: number | null;
  };
  "FactorSummaryRead": {
    availability_reason: string | null;
    category: OpenApiSchemas["FactorCategoryRead"];
    definition_hash: string;
    description: string;
    meaning?: string | null;
    name: string;
  };
  "FactorTransformCreate": {
    exposures?: Array<string>;
    factor: string;
    lookback?: number | null;
    method: "RAW" | "LOG" | "LAG" | "DELTA" | "CHANGE" | "TS_MEAN" | "TS_STD" | "TS_SLOPE" | "TS_RANK" | "TS_ZSCORE" | "CS_RANK" | "CS_ZSCORE" | "IND_RANK" | "IND_NEUTRAL" | "RESIDUALIZE" | "MISSING_FLAG";
    name: string;
    taxonomy_version?: string | null;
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
  "FactorWindowTemplateRead": {
    default_field: string;
    key: string;
    variants: Array<OpenApiSchemas["FactorWindowVariantRead"]>;
  };
  "FactorWindowVariantRead": {
    code: string;
    field: string;
    label: string;
    name: string;
    value: string;
  };
  "FailureCategory": "INPUT" | "INFRASTRUCTURE" | "TIMEOUT" | "PROGRAM" | "PERMISSION";
  "FinancialMembershipRead": {
    evidence_id: string;
    ingested_at: string;
    known_at: string;
    level: number;
    object: OpenApiSchemas["FinancialObjectRead"];
    provider: string;
    scheme_version: string | null;
    source_hash: string;
    valid_from: string;
    valid_to: string | null;
  };
  "FinancialObjectRead": {
    capabilities: Array<"tradable" | "market_series" | "constituents" | "classifiable" | "fundamentals" | "exposure">;
    code: string | null;
    kind: "company" | "stock" | "etf" | "fund" | "index" | "industry" | "theme" | "universe" | "portfolio" | "time_series" | "bond" | "depositary_receipt" | "other";
    name: string;
    namespace: string;
    role: "security" | "collection" | "index" | "observation" | "entity" | "portfolio" | "unclassified";
    trading_access: "direct" | "through_constituents" | "none" | "unverified";
  };
  "FinancingContract": {
    contract_id: string;
    maturity: string;
    opened: string;
    principal: number | string;
    status: "active" | "pending" | "extended" | "rejected";
    symbol: string;
  };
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
    return_summary?: OpenApiSchemas["BacktestReturnSummary"] | null;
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
  "Flow": {
    assets_change_cny?: string | null;
    day: string;
    delta_units?: string | null;
    estimated_cny?: string | null;
    issue?: string | null;
    nav?: string | null;
    nav_return?: number | null;
    percentile?: number | null;
    relative_size?: number | null;
    shares?: string | null;
    source_ids?: Array<string>;
    symbol: string;
    windows_cny?: Record<string, string | null> | null;
  };
  "FlowDay": {
    cny: string | null;
    day: string;
    expected: number;
    observed: number;
  };
  "FlowGroup": {
    cny: string | null;
    cumulative5_cny: string | null;
    expected: number;
    index: string;
    observed: number;
  };
  "FrozenCodeRead": {
    adapter_hash: string | null;
    environment_hash: string;
    execution_environment_id: string;
    source_commit: string | null;
    source_tree_sha256: string | null;
    wealth_quant_version: string | null;
  };
  "FrozenDatasetComponentRead": {
    content_hash: string;
    definition_hash: string | null;
    kind: "features" | "labels" | "universes";
    name: string;
    version_ids: Array<string>;
  };
  "FrozenDatasetRead": {
    as_of: string;
    components: Array<OpenApiSchemas["FrozenDatasetComponentRead"]> | null;
    configuration_hash: string;
    configuration_id: string;
    dataset_id: string;
    end: string;
    input_versions: Array<OpenApiSchemas["DatasetInputVersion"]>;
    name: string;
    slot: string;
    snapshot_id: string;
    source_versions: Array<string>;
    start: string;
  };
  "FrozenExecutionRead": {
    additional_delay_sessions: number;
    assumptions_hash: string;
    fees: Array<OpenApiSchemas["FrozenFeeRead"]>;
    impact_coefficient_bps: string;
    maximum_impact_bps: string;
    maximum_volume_participation: string;
    policy_hash: string;
    random_seed: number;
    rule_book_hash: string;
    rules_known_at: string;
    scenario_hash: string;
    schema_version: string;
    slippage_bps: string;
  };
  "FrozenFeeRead": {
    category: string;
    fee_code: string;
    fee_hash: string;
    minimum_amount: string | null;
    rate_bps: string | null;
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
  "FrozenMarketRead": {
    archive: OpenApiSchemas["RealMarketSource"] | null;
    asset_id: string;
    dataset_id: string;
    first_session: string;
    last_session: string;
    market_snapshot_hash: string;
    policy: "synthetic_sse_main_v1" | "archived_sse_main_v1";
    price_version: string;
    session_rule_hash: string | null;
  };
  "FrozenOpportunity": {
    counterargument: string;
    event_hash: string;
    falsification: string;
    headline: string;
    hypothesis_id: string;
    hypothesis_version: number;
    id: string;
    project_id: string;
    reason: string;
    recorded_at: string;
    revision: number;
    state: "observed" | "researching" | "confirming" | "review" | "paper" | "monitoring" | "invalidated" | "closed" | "reviewed";
    symbol: string;
    thesis: string;
  };
  "FrozenResearchValidation": {
    artifact_id: string;
    benchmark: string;
    end: string;
    mode: "out_of_sample" | "forward";
    parameter_overrides?: Record<string, unknown>;
    parameters_hash: string;
    start: string;
    strategy_version_id: string;
    training_end?: string | null;
  };
  "FrozenStrategyRead": {
    artifact_id: string;
    code: OpenApiSchemas["FrozenCodeRead"];
    id: string;
    implementation_hash: string;
    logical_time: string;
    name: string;
    parameters: Record<string, string | boolean | number | null>;
    random_seed: number;
    revision: number;
    snapshot_hash: string;
    version: string;
  };
  "Fund": {
    effective_on: string;
    index: string;
    name: string;
    role?: "monitor" | "control";
    style: string;
    symbol: string;
  };
  "FundamentalRepricingRead": {
    implied_eps: string;
    implied_eps_growth: string | null;
    price: string;
    relative_change: string;
  };
  "FundamentalRepricingScenario": {
    current_eps?: number | string | null;
    future_eps: number | string;
    pe: number | string;
    reference_price: number | string;
  };
  "FundamentalReview": {
    blockers: Array<string>;
    links?: Record<string, "pending" | "supported" | "contested">;
    method: string;
    method_code: "A1-V0" | "A1-V1" | "A1-V2" | "A1-V3" | "A1-V4" | "A1-V5" | "A1-EXP01" | "A1-EXP02" | "A1-EXP03" | "A1-EXP04" | "A1-EXP05" | "A1-EXP06" | "A1-EXP07" | "industry_hold" | "trend" | "fundamental_only" | "complete" | "fixed_dynamic_exit" | "A2-EXP01" | "A2-EXP02" | "A2-EXP03" | "A2-EXP04" | "A2-EXP05" | "A2-EXP06";
    mode: "A1" | "A2";
    state: "collecting" | "contested" | "paper_tracking" | "research_review" | "risk_warning" | "exit_review";
  };
  "FusionArmRead": {
    arm: "q" | "qh" | "h";
    complete_sessions: number;
    discipline_covered: number;
    discipline_rate: number | null;
    discipline_violations: number;
    drawdown: number | null;
    mean_selected_return: number | null;
    missed_return_mean: number | null;
    missed_unknown: number;
    net_return: number | null;
    opportunities_per_session: number;
    positive_missed: number;
    research_minutes: number;
    selected: number;
    selected_outcomes: number;
    tail_loss: number | null;
    worst_discipline_day_rate: number | null;
  };
  "FusionAudit": {
    authenticity: OpenApiSchemas["FusionFinding"];
    materiality: OpenApiSchemas["FusionFinding"];
    pricing: OpenApiSchemas["FusionFinding"];
    source: OpenApiSchemas["FusionFinding"];
    timeliness: OpenApiSchemas["FusionFinding"];
  };
  "FusionBatch": {
    cases: Array<OpenApiSchemas["FusionCaseInput"]>;
    source_id: string;
  };
  "FusionCaseInput": {
    case_id: string;
    decision_until: string;
    evidence_ids: Array<string>;
    formed_at: string;
    quant_known_at: string;
    quant_selected: boolean;
    risk_veto: boolean;
    risk_veto_reason?: string | null;
    title: string;
  };
  "FusionCaseRead": {
    case_id: string;
    cohort_evidence_id: string | null;
    decision_until: string | null;
    evidence: Array<OpenApiSchemas["FusionEvidenceRead"]>;
    formed_at: string | null;
    judgment: OpenApiSchemas["FusionJudgmentRead"] | null;
    quant_known_at: string | null;
    quant_selected: boolean | null;
    risk_veto: boolean | null;
    risk_veto_reason: string | null;
    state: "awaiting" | "late" | "recorded" | "missing";
    title: string;
  };
  "FusionCreate": {
    calendar: Array<string>;
    execution_costs: string;
    horizon: number;
    human_protocol: string;
    hypothesis_id: string;
    mode: "blind" | "forward";
    quant_rule: string;
    strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
    title: string;
    universe: string;
  };
  "FusionEvidenceRead": {
    available: boolean;
    category: "fact" | "inference" | "opinion" | "question";
    direction: "support" | "oppose";
    id: string | null;
    known_at: string | null;
    lag_minutes: number;
    reference_id: string | null;
    reference_title: string | null;
    statement: string;
    title: string;
  };
  "FusionFinding": {
    rationale: string;
    status: "supported" | "uncertain" | "contradicted";
  };
  "FusionJudgment": {
    audit: OpenApiSchemas["FusionAudit"];
    counterargument: string;
    decision: "include" | "exclude" | "defer";
    minutes: number;
    open_question: string;
  };
  "FusionJudgmentRead": {
    audit: OpenApiSchemas["FusionAudit"];
    counterargument: string;
    decision: "include" | "exclude" | "defer";
    minutes: number;
    open_question: string;
    recorded_at: string;
  };
  "FusionLedger": {
    day: string;
    h: number | null;
    known_at: string;
    q: number | null;
    qh: number | null;
  };
  "FusionOutcome": {
    attempted_arms: Array<"q" | "qh" | "h"> | null;
    case_id: string;
    if_selected_net_return: number | null;
    known_at: string | null;
  };
  "FusionReplay": {
    as_of: string;
    evidence_id: string;
    ledger: Array<OpenApiSchemas["FusionLedger"]>;
    origin: "synthetic" | "project_evidence";
    outcomes: Array<OpenApiSchemas["FusionOutcome"]>;
  };
  "FusionReportRead": {
    arms: Array<OpenApiSchemas["FusionArmRead"]>;
    hybrid_filtered: number;
    hybrid_missing_judgment: number;
    hybrid_negative_avoided: number;
    hybrid_positive_missed: number;
    hybrid_unknown: number;
    incremental_net_return: number | null;
    judgments: number;
    opportunities: number;
    portfolio_sessions: number;
    risk_vetoes: number;
    selection_sessions: number;
    version: string;
  };
  "FusionStudyDetail": {
    calendar: Array<string>;
    cases: Array<OpenApiSchemas["FusionCaseRead"]>;
    created_at: string;
    end: string;
    execution_costs: string;
    fingerprint: string | null;
    horizon: number;
    human_protocol: string;
    hypothesis_id: string;
    hypothesis_title: string;
    id: string;
    mode: "blind" | "forward";
    quant_rule: string | null;
    report: OpenApiSchemas["FusionReportRead"] | null;
    result_evidence_id: string | null;
    result_origin: "project_evidence" | "synthetic" | null;
    sealed_at: string | null;
    sources_available: boolean;
    start: string;
    strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
    title: string;
    universe: string;
  };
  "FusionStudyPage": {
    items: Array<OpenApiSchemas["FusionStudyRead"]>;
    next_cursor: string | null;
  };
  "FusionStudyRead": {
    created_at: string;
    end: string;
    hypothesis_id: string;
    hypothesis_title: string;
    id: string;
    mode: "blind" | "forward";
    result_origin: "project_evidence" | "synthetic" | null;
    sealed_at: string | null;
    start: string;
    strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
    title: string;
  };
  "FutuBookLevelRead": {
    order_count: number | null;
    price: number;
    quantity: number;
  };
  "FutuDailyBarRead": {
    amount: number | null;
    bar_time: string;
    close: number;
    high: number;
    low: number;
    open: number;
    previous_close: number | null;
    trade_date: string;
    turnover_averages?: OpenApiSchemas["ChartTurnoverAveragesRead"] | null;
    volume: number | null;
    volume_price?: OpenApiSchemas["VolumePricePointRead"] | null;
  };
  "FutuDailyBarsRead": {
    adjustment: "raw" | "forward_adjusted" | "backward_adjusted";
    observation: OpenApiSchemas["FutuObservationMeta"];
    rows: Array<OpenApiSchemas["FutuDailyBarRead"]>;
    symbol: string;
  };
  "FutuDepthPart_FutuOrderBookRead_": {
    received_at?: string | null;
    rows?: Array<OpenApiSchemas["FutuOrderBookRead"]>;
    source_id?: string | null;
    source_revision?: number | null;
    status?: "ready" | "unavailable" | "permission" | "limited" | "not_loaded" | "unsupported";
  };
  "FutuDepthPart_FutuTickRead_": {
    received_at?: string | null;
    rows?: Array<OpenApiSchemas["FutuTickRead"]>;
    source_id?: string | null;
    source_revision?: number | null;
    status?: "ready" | "unavailable" | "permission" | "limited" | "not_loaded" | "unsupported";
  };
  "FutuMarketDepthRead": {
    market_open: boolean;
    order_book: OpenApiSchemas["FutuDepthPart_FutuOrderBookRead_"];
    recent_trades: OpenApiSchemas["FutuDepthPart_FutuTickRead_"];
    refresh_at: string | null;
    symbol: string;
    time_zone: string;
  };
  "FutuMinuteAvailability": {
    kind?: "stock" | "fund" | "index" | null;
    market_open?: boolean | null;
    next_session_change_at?: string | null;
    status?: "available" | "unsupported" | "source_unavailable";
    symbol?: string | null;
    time_zone?: string | null;
  };
  "FutuMinuteBarsRead": {
    adjustment: "raw" | "forward_adjusted" | "backward_adjusted";
    adjustment_anchor: string | null;
    delayed?: boolean;
    live_permission_denied?: boolean;
    market_open: boolean;
    next_before: string | null;
    observation: OpenApiSchemas["FutuObservationMeta"];
    refresh_at: string | null;
    rows: Array<OpenApiSchemas["FutuMinuteChartBarRead"]>;
    symbol: string;
    time_zone: string;
    trade_date: string | null;
  };
  "FutuMinuteChartBarRead": {
    amount: number | null;
    amplitude: number | null;
    bar_time: string;
    close: number;
    cumulative_amount: number | null;
    cumulative_volume: number | null;
    endpoint: "cur_kline" | "history_kline";
    high: number;
    low: number;
    minute_of_day: number;
    moving_averages?: Record<string, number | null> | null;
    open: number;
    previous_close: number | null;
    received_at: string;
    trade_date: string;
    traded_average_price: number | null;
    turnover_averages?: OpenApiSchemas["ChartTurnoverAveragesRead"] | null;
    volume: number | null;
    volume_price?: OpenApiSchemas["VolumePricePointRead"] | null;
  };
  "FutuMinuteVolumeAverageRead": {
    average_cumulative_volume: number | null;
    change_vs_ma5: number | null;
    change_vs_previous: number | null;
    ma5_change_percentile: number | null;
    minute: number;
    percentile_sample_count: number;
    previous_cumulative_volume: number | null;
    sample_count: number;
  };
  "FutuMinuteVolumeBaselineRead": {
    delayed?: boolean;
    intraday_volume_price?: Record<string, OpenApiSchemas["MinuteVolumePricePointRead"]>;
    loading_history?: boolean;
    lookback: number;
    minimum_samples: number;
    percentile_lookback: number;
    points: Array<OpenApiSchemas["FutuMinuteVolumeAverageRead"]>;
    previous_trade_date: string | null;
    sampled_dates: Array<string>;
    source_id: string;
    source_revision: number;
    trade_date: string;
  };
  "FutuObservationMeta": {
    converter_ref: string;
    item_code: string;
    received_at: string;
    source?: "富途开放平台";
    source_id: string;
    source_revision: number;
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
  "FutuOrderBookRead": {
    asks: Array<OpenApiSchemas["FutuBookLevelRead"]>;
    bids: Array<OpenApiSchemas["FutuBookLevelRead"]>;
    exchange: string;
    observed_at: string | null;
  };
  "FutuSnapshotRead": {
    amount: number | null;
    high: number | null;
    last: number | null;
    low: number | null;
    name: string | null;
    observed_at: string;
    open: number | null;
    previous_close: number | null;
    symbol: string;
    trade_date: string;
    volume: number | null;
  };
  "FutuSnapshotsRead": {
    missing_symbols: Array<string>;
    observation: OpenApiSchemas["FutuObservationMeta"];
    rows: Array<OpenApiSchemas["FutuSnapshotRead"]>;
  };
  "FutuTickRead": {
    amount: number | null;
    price: number;
    quantity: number;
    sequence: string;
    side: "buy" | "sell" | "neutral" | "unknown";
    tick_type: string | null;
    traded_at: string;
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
  "GlobalMacroIssueRead": {
    source: string;
    status: "unavailable" | "delayed" | "unconfigured";
  };
  "GlobalMacroRead": {
    curves?: Array<OpenApiSchemas["SovereignCurveRead"]>;
    issues?: Array<OpenApiSchemas["GlobalMacroIssueRead"]>;
    quotes?: Array<OpenApiSchemas["GlobalQuoteRead"]>;
    section: "assets" | "rates" | "futures" | "balance";
    series?: Array<OpenApiSchemas["MacroSeriesRead"]>;
    status: "ok" | "partial" | "unavailable";
    treasury?: OpenApiSchemas["TreasuryStructureRead"] | null;
  };
  "GlobalQuoteRead": {
    asset: string;
    change_pct: number | null;
    code: string;
    name: string;
    observed_at: string | null;
    price: number | null;
    unit: string;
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
  "HealthSessionInput": {
    attempted: number;
    breakouts: number;
    day: string;
    false_breakouts: number;
    fills: number;
    known_at: string;
    net_return: number | null;
    rank_ic?: number | null;
    regime: "M0" | "M1" | "M2" | "M3" | "M4" | "M5" | "M6";
    regime_known_on: string;
    signals: number;
    slippage_bps?: number | null;
    strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
  };
  "HealthStatus": "OK" | "DEGRADED" | "FAILED";
  "HoldingBarInput-Input": {
    close: number | string;
    close_known_at: string;
    corporate_action: boolean;
    day: string;
    lower: number | string;
    open_known_at: string;
    opening: number | string;
    source_version: string;
    suspended: boolean;
    symbol: string;
    upper: number | string;
    volume_basis: number;
    volume_known_at: string;
  };
  "HoldingBarInput-Output": {
    close: string;
    close_known_at: string;
    corporate_action: boolean;
    day: string;
    lower: string;
    open_known_at: string;
    opening: string;
    source_version: string;
    suspended: boolean;
    symbol: string;
    upper: string;
    volume_basis: number;
    volume_known_at: string;
  };
  "HoldingBound": {
    cap: OpenApiSchemas["HoldingCap-Output"];
    earlier_named_units: string | null;
    issue?: string | null;
    lower_units: string | null;
    minimum_reduction: string | null;
    named_source_ids: Array<string>;
    upper_units: string | null;
  };
  "HoldingCandidateInput-Input": {
    case_id: string;
    discovered_at: string;
    mode: "stock_open" | "stock_minute" | "equity_etf_open";
    risk_price: number | string;
    symbol: string;
  };
  "HoldingCandidateInput-Output": {
    case_id: string;
    discovered_at: string;
    mode: "stock_open" | "stock_minute" | "equity_etf_open";
    risk_price: string;
    symbol: string;
  };
  "HoldingCap-Input": {
    earlier_on: string;
    entity_ids: Array<string>;
    excludes_link_fund: boolean;
    includes_all_target_accounts: boolean;
    institutional_units: number | string;
    known_at: string;
    report_on: string;
    same_share_basis: boolean;
    source_id: string;
    symbol: string;
    total_units: number | string;
  };
  "HoldingCap-Output": {
    earlier_on: string;
    entity_ids: Array<string>;
    excludes_link_fund: boolean;
    includes_all_target_accounts: boolean;
    institutional_units: string;
    known_at: string;
    report_on: string;
    same_share_basis: boolean;
    source_id: string;
    symbol: string;
    total_units: string;
  };
  "HoldingCaseRead": {
    case_id: string;
    confirmation?: OpenApiSchemas["HoldingConfirmationInput"] | null;
    confirmation_deadline: string | null;
    confirmation_sessions: number | null;
    confirmation_state: string;
    confirmed_at: string | null;
    discovered_at: string;
    entry: OpenApiSchemas["HoldingEntryRead"] | null;
    feedback: Array<OpenApiSchemas["HoldingFeedbackRead"]>;
    risk_distance: string | null;
    risk_price: string;
    symbol: string;
    variants: Array<OpenApiSchemas["HoldingVariantRead"]>;
  };
  "HoldingCohortInput-Input": {
    as_of: string;
    calendar: Array<string>;
    candidates: Array<OpenApiSchemas["HoldingCandidateInput-Input"]>;
    evidence_id: string;
  };
  "HoldingCohortInput-Output": {
    as_of: string;
    calendar: Array<string>;
    candidates: Array<OpenApiSchemas["HoldingCandidateInput-Output"]>;
    evidence_id: string;
  };
  "HoldingComparisonRead": {
    cash: number;
    entered: number;
    horizon: number;
    mean_holding_sessions: number | null;
    mean_net: number | null;
    measured: number;
    paired_count: number;
    paired_delta: number | null;
    shortened: number;
    unknown: number;
    variant: "baseline" | "fixed_time" | "time_price" | "time_residual";
  };
  "HoldingConfirmationInput": {
    case_id: string;
    decision: "passed" | "rejected";
    evidence_id: string;
    known_at: string;
    observed_at: string;
    reason: string;
  };
  "HoldingCreate": {
    confirmation_rule: string;
    cost?: OpenApiSchemas["LeadingReplayCostInput-Input"];
    design?: "historical" | "prospective";
    holding_hypothesis: string;
    hypothesis_id: string;
    policy?: OpenApiSchemas["HoldingPolicyInput"] | null;
    strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
    title: string;
  };
  "HoldingEntryRead": {
    fees?: string | null;
    filled_at: string | null;
    identity: string | null;
    price: string | null;
    quantity: number;
    reason: string | null;
    scheduled_at: string;
    status: string;
  };
  "HoldingExecutionRead": {
    entry: OpenApiSchemas["HoldingEntryRead"];
    exit_at: string | null;
    exit_price: string | null;
    fees: string;
    net_return: string | null;
    reason: string | null;
    remaining: number;
    scheduled_exit_at: string | null;
    sold: number;
    status: string;
  };
  "HoldingExposure": {
    bucket: string;
    entity: string;
    purpose: "market_stability" | "strategic" | "long_term" | "unknown";
    report_on: string;
    scope: "listed_etf" | "top_shareholders" | "top_float_shareholders";
    securities: number;
    share_of_disclosed: number | null;
    value_cny: string | null;
    valued: number;
  };
  "HoldingFeedbackInput-Input": {
    case_id: string;
    close: number | string;
    corporate_action?: boolean;
    day: string;
    high: number | string;
    known_at: string;
    low: number | string;
    model_known_at?: string | null;
    model_version?: string | null;
    range_start: string;
    residual?: number | null;
    residual_start?: string | null;
    source_version: string;
  };
  "HoldingFeedbackInput-Output": {
    case_id: string;
    close: string;
    corporate_action?: boolean;
    day: string;
    high: string;
    known_at: string;
    low: string;
    model_known_at?: string | null;
    model_version?: string | null;
    range_start: string;
    residual?: number | null;
    residual_start?: string | null;
    source_version: string;
  };
  "HoldingFeedbackRead": {
    bucket: string | null;
    close: string | null;
    close_r: number | null;
    decision_at: string | null;
    mae_r: number | null;
    mfe_r: number | null;
    ranges_observed: number;
    residual_sum: number | null;
    residuals_observed: number;
    sessions: number;
    state: string;
    through: string | null;
  };
  "HoldingInputs": {
    cohort: OpenApiSchemas["HoldingCohortInput-Output"];
    replay: OpenApiSchemas["HoldingReplayInput-Output"] | null;
  };
  "HoldingLandmarkRead": {
    bucket: string;
    mean_forward_return: number | null;
    observations: number;
    resolved: number;
    window: number;
  };
  "HoldingPolicyInput": {
    confirmation_limit: number;
    feedback_windows: Array<number>;
    holding_windows: Array<number>;
    price_floor_r?: number;
    residual_floor?: number;
    review_after: number;
  };
  "HoldingRead": {
    change: string;
    delta_units: string | null;
    entity_id: string | null;
    market_value: string | null;
    missing_on?: string | null;
    missing_source?: string | null;
    observation: OpenApiSchemas["NamedHolding-Output"];
    previous_source?: string | null;
    ratio: number | null;
    tier: string | null;
  };
  "HoldingReplayInput-Input": {
    as_of: string;
    confirmations?: Array<OpenApiSchemas["HoldingConfirmationInput"]>;
    daily?: Array<OpenApiSchemas["HoldingBarInput-Input"]>;
    evidence_id: string;
    feedback?: Array<OpenApiSchemas["HoldingFeedbackInput-Input"]>;
    instruments?: Array<OpenApiSchemas["LeadingExecutionStockInput"]>;
    marks?: Array<OpenApiSchemas["SentimentDailyMarkInput-Input"]>;
    origin: "synthetic" | "project_evidence";
    queues?: Array<OpenApiSchemas["SentimentQueueInput-Input"]>;
    quotes?: Array<OpenApiSchemas["SentimentMinuteInput-Input"]>;
  };
  "HoldingReplayInput-Output": {
    as_of: string;
    confirmations?: Array<OpenApiSchemas["HoldingConfirmationInput"]>;
    daily?: Array<OpenApiSchemas["HoldingBarInput-Output"]>;
    evidence_id: string;
    feedback?: Array<OpenApiSchemas["HoldingFeedbackInput-Output"]>;
    instruments?: Array<OpenApiSchemas["LeadingExecutionStockInput"]>;
    marks?: Array<OpenApiSchemas["SentimentDailyMarkInput-Output"]>;
    origin: "synthetic" | "project_evidence";
    queues?: Array<OpenApiSchemas["SentimentQueueInput-Output"]>;
    quotes?: Array<OpenApiSchemas["SentimentMinuteInput-Output"]>;
  };
  "HoldingReportRead": {
    cases: Array<OpenApiSchemas["HoldingCaseRead"]>;
    comparisons: Array<OpenApiSchemas["HoldingComparisonRead"]>;
    landmarks: Array<OpenApiSchemas["HoldingLandmarkRead"]>;
    version: string;
  };
  "HoldingStudyDetail": {
    candidate_count: number;
    cohort: OpenApiSchemas["HoldingCohortInput-Output"] | null;
    cohort_evidence_id: string | null;
    cohort_frozen_at: string | null;
    confirmation_rule: string;
    cost?: OpenApiSchemas["LeadingReplayCostInput-Output"];
    created_at: string;
    design?: "historical" | "prospective";
    evaluated_at: string | null;
    fingerprint: string | null;
    holding_hypothesis: string;
    hypothesis_id: string;
    hypothesis_title: string;
    id: string;
    observation_revision?: number | null;
    observed_through?: string | null;
    origin: "project_evidence" | "synthetic" | null;
    policy: OpenApiSchemas["HoldingPolicyInput"];
    report: OpenApiSchemas["HoldingReportRead"] | null;
    result_evidence_id: string | null;
    source_available: boolean | null;
    strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
    title: string;
  };
  "HoldingStudyPage": {
    items: Array<OpenApiSchemas["HoldingStudyRead"]>;
    next_cursor: string | null;
  };
  "HoldingStudyRead": {
    candidate_count: number;
    cohort_evidence_id: string | null;
    cohort_frozen_at: string | null;
    confirmation_rule: string;
    cost?: OpenApiSchemas["LeadingReplayCostInput-Output"];
    created_at: string;
    design?: "historical" | "prospective";
    evaluated_at: string | null;
    holding_hypothesis: string;
    hypothesis_id: string;
    hypothesis_title: string;
    id: string;
    origin: "project_evidence" | "synthetic" | null;
    policy: OpenApiSchemas["HoldingPolicyInput"];
    strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
    title: string;
  };
  "HoldingVariantRead": {
    decided_at: string | null;
    execution: OpenApiSchemas["HoldingExecutionRead"];
    horizon: number;
    planned_sessions: number | null;
    rule_state: string;
    variant: "baseline" | "fixed_time" | "time_price" | "time_residual";
  };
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
  "IndexComparisonRead": {
    source: "TuShare";
    status: "ok" | "delayed" | "empty" | "unavailable" | "unconfigured";
    symbol: "000001.SH" | "000300.SH" | "000852.SH" | "000688.SH" | "399006.SZ";
    used_previous_close: boolean;
    values: Record<string, number>;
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
  "IndustryAmplitudeWeightsRead": {
    industry_weight: number;
    last_label_end: string;
    market_weight: number;
    mature_dates: number;
  };
  "IndustryCoreFactorsRead": {
    name: string;
    persistence10: OpenApiSchemas["MarketCoreValueRead"];
    rs20: OpenApiSchemas["MarketCoreValueRead"];
    symbol: string;
  };
  "IndustryCostAmplitudeRead": {
    delta_interval?: Array<unknown> | null;
    gain_frozen: number;
    gain_market: number;
    gain_zero: number;
    mae: number;
    model: string;
    period: string;
    sections: number;
    target: "absolute" | "excess";
    zero_interval?: Array<unknown> | null;
  };
  "IndustryCostCalibrationRead": {
    amplitude: Array<OpenApiSchemas["IndustryCostAmplitudeRead"]>;
    amplitude_weights?: OpenApiSchemas["IndustryAmplitudeWeightsRead"] | null;
    as_of: string;
    horizon: 1 | 5 | 20 | 60;
    intervals: Array<OpenApiSchemas["IndustryCostIntervalRead"]>;
    latest_forecast: Array<OpenApiSchemas["RankedReturnForecastRead"]>;
    latest_intervals: Array<OpenApiSchemas["IndustryExecutionIntervalSnapshotRead"]>;
    next_open: string;
    portfolios: Array<OpenApiSchemas["IndustryCostPortfolioRead"]>;
    replay_start: string;
    seal_id: string;
    sealed_at: string;
  };
  "IndustryCostIntervalRead": {
    coverage: number;
    model: "frozen_scaled" | "rolling_quantiles" | "calibrated_quantiles";
    period: string;
    pinball: number;
    sections: number;
    target: "absolute" | "excess";
    width: number;
  };
  "IndustryCostPortfolioRead": {
    cost_bps: 10 | 20;
    delta_interval?: Array<unknown> | null;
    gross: number;
    model: "frozen_tree" | "incremental";
    net: number;
    period: string;
    phases: number;
    positive_phases: number;
    rounds: number;
    top_k: 3 | 5;
    turnover: number;
  };
  "IndustryExecutionAmplitudeRead": {
    gain_frozen: number;
    gain_market: number;
    gain_zero: number;
    mae: number;
    model: string;
    period: string;
    sections: number;
    target: "absolute" | "excess";
    zero_interval?: Array<unknown> | null;
  };
  "IndustryExecutionIntervalRead": {
    coverage: number;
    lower_breach: number;
    median_mae: number;
    model: "scaled" | "historical";
    period: string;
    pinball: number;
    sections: number;
    target: "absolute" | "excess";
    upper_breach: number;
    width: number;
  };
  "IndustryExecutionIntervalSnapshotRead": {
    absolute_q10: number;
    absolute_q50: number;
    absolute_q90: number;
    excess_q10: number;
    excess_q50: number;
    excess_q90: number;
    sector: string;
  };
  "IndustryExecutionRankRead": {
    gross: number;
    hit: number;
    max_rounds: number;
    min_rounds: number;
    model: string;
    net_10: number;
    net_20: number;
    period: string;
    phases: number;
    positive_phases_10: number;
    positive_phases_20: number;
    rank_ic: number;
    rank_ic_interval?: Array<unknown> | null;
    rounds: number;
    top_k: 3 | 5;
    turnover: number;
  };
  "IndustryExecutionRankSnapshotRead": {
    rank: number;
    score: number;
    sector: string;
  };
  "IndustryExecutionStudyRead": {
    amplitude: Array<OpenApiSchemas["IndustryExecutionAmplitudeRead"]>;
    as_of: string;
    horizon: 1 | 5 | 20 | 60;
    intervals: Array<OpenApiSchemas["IndustryExecutionIntervalRead"]>;
    latest_intervals: Array<OpenApiSchemas["IndustryExecutionIntervalSnapshotRead"]>;
    latest_rank: Array<OpenApiSchemas["IndustryExecutionRankSnapshotRead"]>;
    next_open: string;
    policy: string;
    ranking: Array<OpenApiSchemas["IndustryExecutionRankRead"]>;
    replay_start: string;
    seal_id: string;
    sealed_at: string;
    source_market: string;
  };
  "IndustryForecastRead": {
    benchmark?: string | null;
    calibration_study?: OpenApiSchemas["IndustryCostCalibrationRead"] | null;
    execution_study?: OpenApiSchemas["IndustryExecutionStudyRead"] | null;
    forecast?: OpenApiSchemas["IndustryForecastSectionRead"] | null;
    input_messages?: Array<string>;
    message?: string | null;
    publication?: OpenApiSchemas["ModelPublicationRead"] | null;
    source_versions?: Array<string>;
    state: "available" | "no_data";
    universe_count?: number | null;
    versions?: Array<OpenApiSchemas["ModelPublicationRead"]>;
    walk_forward?: OpenApiSchemas["IndustryWalkForwardRead"] | null;
  };
  "IndustryForecastSectionRead": {
    features: Array<OpenApiSchemas["IndustryPanelFeatureRead"]>;
    horizon: number;
    last_label_end: string;
    lightgbm_message: string | null;
    median_return: number;
    model_hash: string;
    models: Array<OpenApiSchemas["IndustryModelForecastRead"]>;
    positive_count: number;
    rows: Array<OpenApiSchemas["RankedReturnForecastRead"]>;
    sample_date: string;
    scores: Array<OpenApiSchemas["IndustryModelScoreRead"]>;
    training_dates: number;
    training_rows: number;
    validation_dates: Array<string>;
  };
  "IndustryHorizonComparisonRead": {
    horizon: number;
    market_expected_return: number | null;
    message: string | null;
    rows: Array<OpenApiSchemas["IndustryOpportunityRowRead"]>;
  };
  "IndustryLevelTwoRead": {
    code: string;
    index_published: boolean;
    name: string;
    parent_code: string;
  };
  "IndustryModelForecastRead": {
    model: "ridge" | "lightgbm" | "baseline" | "expanding_index" | "enhanced_ridge" | "enhanced_lightgbm" | "restated_ridge" | "historical_median" | "market_only" | "robust_direct" | "layered" | "adaptive_blend" | "shrink_baseline" | "shrink_expanding_index" | "shrink_enhanced_ridge" | "shrink_enhanced_lightgbm" | "shrink_restated_ridge" | "without_breadth" | "without_turnover" | "without_valuation" | "momentum" | "calibrated_robust" | "market_residual";
    rows: Array<OpenApiSchemas["RankedReturnForecastRead"]>;
  };
  "IndustryModelScoreRead": {
    mae: number;
    model: "ridge" | "lightgbm";
    rank_ic: number | null;
    rank_ic_sections: number;
    rmse: number;
    samples: number;
    sections: number;
    target: "absolute" | "excess";
  };
  "IndustryModelTrainingRead": {
    features: Array<OpenApiSchemas["IndustryPanelFeatureRead"]>;
    last_label_end: string;
    model: "ridge" | "lightgbm" | "baseline" | "expanding_index" | "enhanced_ridge" | "enhanced_lightgbm" | "restated_ridge" | "historical_median" | "market_only" | "robust_direct" | "layered" | "adaptive_blend" | "shrink_baseline" | "shrink_expanding_index" | "shrink_enhanced_ridge" | "shrink_enhanced_lightgbm" | "shrink_restated_ridge" | "without_breadth" | "without_turnover" | "without_valuation" | "momentum" | "calibrated_robust" | "market_residual";
    training_dates: number;
    training_end: string;
    training_rows: number;
    training_start: string;
  };
  "IndustryOpportunityRowRead": {
    absolute_return: number;
    entity_id: string;
    relative_to_market_forecast: number;
  };
  "IndustryPanelFeatureRead": {
    coverage: number;
    label: string;
    name: string;
    scored_today: number;
    used: boolean;
  };
  "IndustryPortfolioProxyRead": {
    gross: number;
    hit: number;
    net: number;
    rounds: number;
  };
  "IndustryRankModelRead": {
    model: "momentum" | "ridge" | "ranker";
    rows: Array<OpenApiSchemas["IndustryRankRead"]>;
  };
  "IndustryRankRead": {
    entity_id: string;
    rank: number;
    score: number;
  };
  "IndustryRankingForecastRead": {
    models: Array<OpenApiSchemas["IndustryRankModelRead"]>;
    portfolios: Array<OpenApiSchemas["IndustryTopPortfolioRead"]>;
    ranker_last_label_end: string | null;
    ranker_message: string | null;
    ranker_training_dates: number;
    scores: Array<OpenApiSchemas["IndustryRankingScoreRead"]>;
    simulation_dates: Array<string>;
    validation_dates: Array<string>;
  };
  "IndustryRankingRead": {
    benchmark?: string | null;
    input_messages?: Array<string>;
    message?: string | null;
    publication?: OpenApiSchemas["ModelPublicationRead"] | null;
    report?: OpenApiSchemas["IndustryRankingReportRead"] | null;
    source_versions?: Array<string>;
    state: "available" | "no_data";
    universe_count?: number | null;
    versions?: Array<OpenApiSchemas["ModelPublicationRead"]>;
  };
  "IndustryRankingReportRead": {
    comparisons: Array<OpenApiSchemas["IndustryHorizonComparisonRead"]>;
    forecast: OpenApiSchemas["IndustryRankingForecastRead"] | null;
    horizon: number;
    message: string | null;
    round_trip_cost_bps: number;
    sample_date: string;
  };
  "IndustryRankingScoreRead": {
    model: "momentum" | "ridge" | "ranker";
    ndcg_3: number | null;
    ndcg_5: number | null;
    ndcg_dates: number;
    rank_ic: number | null;
    rank_ic_dates: number;
  };
  "IndustryRecoveryContextRead": {
    decision: OpenApiSchemas["RecoveryScenarioRead"];
    residual10?: number | null;
    state: OpenApiSchemas["ScopedRegimeRead"];
  };
  "IndustryRegimeScoreRead": {
    mae: number;
    rank_ic: number | null;
    sections: number;
    zero_mae: number;
  };
  "IndustryTopPortfolioRead": {
    cumulative_net_return: number;
    mean_gross_return: number;
    mean_net_excess: number;
    mean_net_return: number;
    model: "momentum" | "ridge" | "ranker";
    rounds: number;
    top_k: 1 | 3 | 5;
  };
  "IndustryWalkForwardRead": {
    baseline_publications: Record<string, string>;
    constituent_note: string;
    current_industries: number;
    history_end: string;
    history_start: string;
    holdout_start: string;
    legacy_industries: number;
    market_inputs?: Record<string, string>;
    protocol_note?: string | null;
    recommendation: string;
    refit_sessions: number;
    scores: Array<OpenApiSchemas["IndustryWalkForwardScoreRead"]>;
    training: Array<OpenApiSchemas["IndustryModelTrainingRead"]>;
  };
  "IndustryWalkForwardScoreRead": {
    first_day: string;
    folds: number;
    horizon: 1 | 5 | 20 | 60;
    industry_count: number;
    last_day: string;
    mae: number;
    mae_improvement_interval?: Array<unknown> | null;
    market_interval?: Array<unknown> | null;
    market_mae?: number | null;
    model: "ridge" | "lightgbm" | "baseline" | "expanding_index" | "enhanced_ridge" | "enhanced_lightgbm" | "restated_ridge" | "historical_median" | "market_only" | "robust_direct" | "layered" | "adaptive_blend" | "shrink_baseline" | "shrink_expanding_index" | "shrink_enhanced_ridge" | "shrink_enhanced_lightgbm" | "shrink_restated_ridge" | "without_breadth" | "without_turnover" | "without_valuation" | "momentum" | "calibrated_robust" | "market_residual";
    period: "overall" | "development" | "holdout";
    portfolios?: Record<string, OpenApiSchemas["IndustryPortfolioProxyRead"]>;
    rank_ic: number | null;
    rank_ic_improvement_interval?: Array<unknown> | null;
    rank_ic_sections: number;
    rank_icir: number | null;
    regimes?: Record<string, OpenApiSchemas["IndustryRegimeScoreRead"]>;
    rmse: number;
    samples: number;
    sections: number;
    sign_accuracy: number;
    target: "absolute" | "excess";
    top_bottom_spread: number;
    zero_interval?: Array<unknown> | null;
    zero_mae: number;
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
    factor_transforms?: Array<OpenApiSchemas["FactorTransformCreate"]>;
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
    window_templates?: Array<OpenApiSchemas["FactorWindowTemplateRead"]>;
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
    industry?: OpenApiSchemas["StockIndustryRead"] | null;
    listing_board?: OpenApiSchemas["StockListingBoard"] | null;
    name?: string | null;
    symbol: string;
    weight: number | null;
  };
  "InstrumentMarketDetailRead": {
    constituent_basis?: "weight_snapshot" | "industry_membership" | "equal_weight_sample" | "stock_group" | null;
    constituent_count?: number | null;
    constituents?: Array<OpenApiSchemas["InstrumentMarketConstituentRead"]>;
    fields?: Array<OpenApiSchemas["InstrumentMarketFieldRead"]>;
    industry?: OpenApiSchemas["StockIndustryRead"] | null;
    listing_board?: OpenApiSchemas["StockListingBoard"] | null;
    nav_history?: Array<OpenApiSchemas["InstrumentMarketNavRead"]>;
    observation_date?: string | null;
    published_date?: string | null;
    source?: "TuShare" | "Wind" | "WealthQuant";
    status: "ok" | "empty" | "unavailable" | "unconfigured" | "permission" | "unsupported";
    stock_themes?: OpenApiSchemas["StockThemeMembershipsRead"] | null;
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
    research_object: OpenApiSchemas["FinancialObjectRead"];
    symbol: string;
    tick_size: string;
  };
  "InstrumentResearchIdentity": {
    as_of: string;
    instrument_id: string;
    known_at: string;
    memberships: Array<OpenApiSchemas["FinancialMembershipRead"]>;
    object: OpenApiSchemas["FinancialObjectRead"];
  };
  "Intervention": {
    account_id?: string | null;
    action: "pause" | "resume" | "configure" | "rebuild" | "adjust" | "skip" | "restore" | "exit" | "restart" | "switch";
    due?: string | null;
    limit?: number | null;
    qty?: number | null;
    reason: string;
    rules?: OpenApiSchemas["LiveRules"] | null;
    strategy?: string | null;
    symbol?: string | null;
    version: number;
  };
  "IntradayFund-Input": {
    iopv?: number | string | null;
    iopv_at?: string | null;
    known_at: string;
    observed_at: string;
    price?: number | string | null;
    source_id: string;
    symbol: string;
    turnover: number | string;
  };
  "IntradayFund-Output": {
    iopv?: string | null;
    iopv_at?: string | null;
    known_at: string;
    observed_at: string;
    price?: string | null;
    source_id: string;
    symbol: string;
    turnover: string;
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
  "LeadingAssessmentRead": {
    as_of: string;
    benchmark: string;
    engine_version: string;
    feedback_windows: Array<number>;
    formed_on: string;
    holding_windows: Array<number>;
    market_state: "M0" | "M1" | "M2" | "M3" | "M4" | "M5" | "M6" | null;
    market_veto: boolean | null;
    sectors: Array<OpenApiSchemas["LeadingSectorRead"]>;
    stocks: Array<OpenApiSchemas["LeadingStockRead"]>;
  };
  "LeadingAttributionPointRead": {
    day: string;
    industry: number;
    market: number;
    other: number;
    residual: number;
    total: number;
  };
  "LeadingCohortDayRead": {
    cash: string;
    day: string;
    equity: string;
  };
  "LeadingComparisonRead": {
    cash: number;
    closed: number;
    fees: string;
    horizon: number;
    net_mean: string | null;
    observations: number;
    unresolved: number;
    variant: string;
  };
  "LeadingEventReturnRead": {
    bought: number;
    buy_on: string | null;
    entry_price?: string | null;
    execution_reason: string | null;
    exit_rule?: string | null;
    exit_trigger_on?: string | null;
    fees: string;
    horizon: number;
    net_return: string | null;
    peak_r?: number | null;
    protection_line?: number | null;
    remaining?: number | null;
    sell_on: string | null;
    sold: number;
    status: string;
  };
  "LeadingExecutionBarInput": {
    close: number | string;
    close_known_at: string;
    corporate_action: boolean;
    day: string;
    lower: number | string;
    open_known_at: string;
    opening: number | string;
    source_version?: string | null;
    suspended: boolean;
    symbol: string;
    upper: number | string;
    volume_basis: number;
    volume_known_at?: string | null;
  };
  "LeadingExecutionStockInput": {
    board: "main" | "star" | "chinext" | "beijing";
    exchange: "SSE" | "SZSE" | "BSE";
    known_at: string;
    risk_warning: boolean;
    symbol: string;
  };
  "LeadingFeedbackRead": {
    abnormal: Record<string, number | null>;
    extension_band: string | null;
    pullback_state: string | null;
    review_reasons: Array<string>;
    symbol: string;
  };
  "LeadingMarketInput": {
    close: number | null;
    day: string;
    known_at: string;
    regime?: "M0" | "M1" | "M2" | "M3" | "M4" | "M5" | "M6" | null;
    risk_veto?: boolean | null;
    styles?: Array<number | null>;
  };
  "LeadingOutcomeRead": {
    executions: Array<OpenApiSchemas["LeadingEventReturnRead"]>;
    signal_at: string | null;
    symbol: string;
    variant: string;
  };
  "LeadingPlan": {
    evidence_id: string;
    policy?: OpenApiSchemas["LeadingPolicyInput"];
    primary_shape: "C1" | "C2" | "C3";
    snapshot: OpenApiSchemas["LeadingSnapshotInput"];
  };
  "LeadingPolicyInput": {
    breadth_floor?: number | null;
    breakout_sessions?: number | null;
    confirmation_sessions?: 0 | 2 | 3 | null;
    estimation?: number | null;
    extension_limit?: number | null;
    feedback_sessions?: 2 | 3 | 5 | null;
    formation?: number | null;
    industry_top?: number | null;
    leave_one_out?: boolean | null;
    persistence_floor?: number | null;
    profile?: "legacy" | "c_core" | null;
    pullback_sessions?: number | null;
    stock_top?: number | null;
    style_count?: 0 | 1 | 2 | null;
    trailing_atr?: number | null;
  };
  "LeadingPortfolioRead": {
    candidates: number;
    equity: Array<OpenApiSchemas["LeadingCohortDayRead"]>;
    fees: string;
    horizon: number;
    net_return: string | null;
    opened: number;
    positions?: Record<string, number> | null;
    state: "coverage_gap" | "pending" | "closed" | "cash";
  };
  "LeadingReplayCostInput-Input": {
    broker_bps?: number | string;
    initial_cash?: number | string;
    min_commission?: number | string;
    participation?: number | string;
    quantity?: number;
    slippage_bps?: number | string;
  };
  "LeadingReplayCostInput-Output": {
    broker_bps?: string;
    initial_cash?: string;
    min_commission?: string;
    participation?: string;
    quantity?: number;
    slippage_bps?: string;
  };
  "LeadingReplayInput": {
    as_of: string;
    cost?: OpenApiSchemas["LeadingReplayCostInput-Input"];
    evidence_id: string;
    execution: Array<OpenApiSchemas["LeadingExecutionBarInput"]>;
    instruments: Array<OpenApiSchemas["LeadingExecutionStockInput"]>;
    market: Array<OpenApiSchemas["LeadingMarketInput"]>;
    sectors: Record<string, Array<OpenApiSchemas["LeadingSectorDayInput"]>>;
    sessions: Array<string>;
    stocks: Record<string, unknown>;
  };
  "LeadingReplayRead": {
    as_of: string;
    comparison: Array<OpenApiSchemas["LeadingComparisonRead"]>;
    effective_participation?: string | null;
    engine_version?: string | null;
    extension_comparison: Array<OpenApiSchemas["LeadingComparisonRead"]>;
    feedback: Array<OpenApiSchemas["LeadingFeedbackRead"]>;
    input_fingerprint: string;
    outcomes: Array<OpenApiSchemas["LeadingOutcomeRead"]>;
    portfolio?: Array<OpenApiSchemas["LeadingPortfolioRead"]>;
  };
  "LeadingReview": {
    candidate_count: number;
    evidence_id: string;
    formed_on: string;
    model_count: number;
    profile?: "legacy" | "c_core" | null;
    shape: "C1" | "C2" | "C3";
    state: "research" | "observe" | "cash" | "source_unavailable";
  };
  "LeadingSectorDayInput": {
    breadth20?: number | null;
    close: number | null;
    day: string;
    known_at: string;
  };
  "LeadingSectorInput": {
    bars: Array<OpenApiSchemas["LeadingSectorDayInput"]>;
    code: string;
    effective_on: string;
    effective_until?: string | null;
    index: string;
    known_at: string;
    name: string;
  };
  "LeadingSectorRead": {
    absolute20: number | null;
    acceleration: number | null;
    breadth20: number | null;
    breadth_change5?: number | null;
    code: string;
    cohort_size?: number | null;
    index: string;
    leader: boolean | null;
    name: string;
    persistence5?: number | null;
    phase?: "early" | "confirmed" | "expanding" | "climax" | "fading" | null;
    rank: number | null;
    rank_fraction?: number | null;
    rs10?: number | null;
    rs20: number | null;
    rs5?: number | null;
    rs60?: number | null;
    slope20: number | null;
    slope60: number | null;
  };
  "LeadingShapeRead": {
    blockers: Array<string>;
    entry_high?: number | null;
    entry_low?: number | null;
    next_open_at: string | null;
    origin: string | null;
    shape: "C1" | "C2" | "C3";
    signal_at: string | null;
    state: "candidate" | "pending" | "no_signal" | "insufficient";
    trigger_level?: number | null;
  };
  "LeadingSnapshotInput": {
    as_of: string;
    benchmark: string;
    calendar: Array<string>;
    formed_on: string;
    market: Array<OpenApiSchemas["LeadingMarketInput"]>;
    sectors: Array<OpenApiSchemas["LeadingSectorInput"]>;
    stocks: Array<OpenApiSchemas["LeadingStockInput"]>;
  };
  "LeadingStockDayInput": {
    close: number | null;
    crowded?: boolean | null;
    day: string;
    eligible?: boolean | null;
    high: number | null;
    known_at: string;
    leave_one_out_close?: number | null;
    low: number | null;
    negative_event?: boolean | null;
    raw_close?: number | null;
  };
  "LeadingStockInput": {
    bars: Array<OpenApiSchemas["LeadingStockDayInput"]>;
    effective_on: string;
    effective_until?: string | null;
    known_at: string;
    listed_on?: string | null;
    name: string;
    sector: string;
    symbol: string;
  };
  "LeadingStockRead": {
    acceleration: number | null;
    atr20: number | null;
    attribution?: Array<OpenApiSchemas["LeadingAttributionPointRead"]>;
    close: number | null;
    comparisons: Array<string>;
    extension: number | null;
    extension_band: "low" | "middle" | "high" | "extreme" | null;
    fit_end?: string | null;
    fit_start?: string | null;
    listing_sessions?: number | null;
    name: string;
    peer_count?: number | null;
    prior_high: number | null;
    raw_rank: number | null;
    residual: OpenApiSchemas["ResidualMomentumRead"] | null;
    rm60?: number | null;
    rm_fraction?: number | null;
    rm_rank: number | null;
    sector: string;
    shapes: Array<OpenApiSchemas["LeadingShapeRead"]>;
    slope20: number | null;
    slope60: number | null;
    symbol: string;
    trend_efficiency?: number | null;
    trend_quality?: number | null;
  };
  "LeadingStudyDetail": {
    plan: OpenApiSchemas["LeadingPlan"];
    result: OpenApiSchemas["LeadingAssessmentRead"];
    review: OpenApiSchemas["LeadingReview"];
  };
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
  "LiveOpening": {
    available?: number | string | null;
    cash: number | string;
    confirmed: true;
    credit?: number | string | null;
    debt?: number | string;
    start_on?: string | null;
    stocks?: Array<OpenApiSchemas["StartingStock"]>;
  };
  "LiveRules": {
    budget?: number;
    days?: number;
    loss?: number;
    take?: number;
  };
  "LocalRegimeRead": {
    kind?: "stock" | "fund";
    state?: OpenApiSchemas["ScopedRegimeRead"] | null;
    status?: "ok" | "pending" | "empty" | "unavailable" | "unconfigured";
    trade_date?: string | null;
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
  "LossRecovery": {
    loss_percent: string;
    required_return: string | null;
  };
  "MacroPointRead": {
    date: string;
    value: number;
  };
  "MacroSeriesRead": {
    code: string;
    frequency: string;
    name: string;
    points: Array<OpenApiSchemas["MacroPointRead"]>;
    source: string;
    source_url: string;
    unit: string;
  };
  "ManualBalances": {
    available_cash: string;
    cash_balance: string;
  };
  "ManualCashFlow": {
    amount: number | string;
    cash_flow_type: "deposit" | "withdrawal";
    external_id: string;
    kind: "cash_flow";
    occurred_at: string;
  };
  "ManualDividend": {
    entitlement_id?: string | null;
    external_id: string;
    gross_cash_amount: number | string;
    kind: "dividend";
    market: string;
    share_quantity_delta?: number | null;
    symbol: string;
    tax?: number | string;
  };
  "ManualFactBatch": {
    account_id: string;
    available_cash: number | string;
    broker?: OpenApiSchemas["BrokerCheck"] | null;
    cash_balance: number | string;
    entries: Array<OpenApiSchemas["ManualTrade"] | OpenApiSchemas["ManualDividend"] | OpenApiSchemas["ManualCashFlow"]>;
    portfolio_id: string;
    record_date: string;
    replaces_trade?: string | null;
  };
  "ManualTrade": {
    available_quantity?: number | string | null;
    commission?: number | string;
    external_id: string;
    financing_amount?: number | string | null;
    kind: "trade";
    market: string;
    other_fee?: number | string;
    price: number | string;
    quantity: number | string;
    side: "buy" | "sell";
    symbol: string;
    tax?: number | string;
    traded_at: string;
    transfer_fee?: number | string;
  };
  "Market": {
    breadth?: number | null;
    close?: number | null;
    day: string;
    drawdown60?: number | null;
    known_at: string;
    large_return?: number | null;
    low?: number | null;
    market_return?: number | null;
    new_low_ratio?: number | null;
    observed_at: string;
    opening?: number | null;
    source_id: string;
    stock_median?: number | null;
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
  "MarketAnomaliesRead": {
    baseline_rule: string;
    board_benchmark_days?: number;
    catalog_complete?: boolean;
    coverage?: Record<string, OpenApiSchemas["MarketAnomalyCoverage"]>;
    items?: Array<OpenApiSchemas["MarketAnomalyRead"]>;
    limit_analyzed?: number;
    limit_days?: number;
    limit_eligible?: number;
    opportunities_available?: boolean;
    rebound_rule_version?: number | null;
    rule_version?: number | null;
    rules: Array<OpenApiSchemas["MarketAnomalyRuleRead"]>;
    status: "waiting" | "running" | "partial" | "ready" | "unconfigured" | "unavailable";
    stock_amount_analyzed?: number;
    stock_box_breakout_analyzed?: number | null;
    stock_early_uptrend_analyzed?: number;
    stock_rebound_analyzed?: number | null;
    stock_rounding_analyzed?: number;
    stock_session_analyzed?: number;
    stock_turn_analyzed?: number;
    stock_uptrend_analyzed?: number;
    stock_volatility_analyzed?: number;
    stock_volume_analyzed?: number;
    stock_weekly_pullback_analyzed?: number | null;
    total?: number;
    trade_date?: string | null;
    trading_days?: Array<string>;
    updated_at?: string | null;
    volume_industry_scan?: OpenApiSchemas["MarketVolumeIndustryScanRead"] | null;
    weekly_pullback_valuation_status?: "ok" | "empty" | "unavailable" | "permission" | "unconfigured" | null;
  };
  "MarketAnomalyCoverage": {
    analyzed?: number;
    eligible?: number;
    pending?: number;
  };
  "MarketAnomalyRead": {
    absolute_threshold?: number | null;
    amount_ratio?: number | null;
    baseline_move?: number | null;
    box_breakout?: OpenApiSchemas["BoxBreakout"] | null;
    box_breakout_band?: "slow" | "moderate" | "fast" | null;
    box_from?: string | null;
    box_to?: string | null;
    breakout_date?: string | null;
    code: "first_limit_up" | "first_limit_down" | "limit_up_streak" | "limit_down_streak" | "surge" | "selloff" | "range_break_up" | "range_break_down" | "failed_break_up" | "failed_break_down" | "volatility_expansion" | "volatility_compression" | "rounding_bottom" | "rounding_top" | "gap_up" | "gap_down" | "intraday_fade" | "intraday_recovery" | "amount_spike" | "amount_dryup" | "relative_strength" | "relative_weakness" | "board_relative_strength" | "board_relative_weakness" | "index_breadth_divergence" | "range_turn_up" | "downtrend_rebound" | "sustained_uptrend" | "early_steady_uptrend" | "volume_spike_ma5" | "weekly_uptrend_pullback";
    constituent_down?: number | null;
    constituent_sample?: number | null;
    constituent_total?: number | null;
    constituent_up?: number | null;
    daily_volatility?: number | null;
    distance?: number | null;
    expected_return?: number | null;
    fit?: number | null;
    forecasts?: Array<OpenApiSchemas["UptrendForecast"]>;
    historical_cutoff?: number | null;
    intraday_excursion?: number | null;
    ma5_crossed_ma10?: boolean;
    ma5_crossed_ma20?: boolean;
    market_beta?: number | null;
    market_breadth?: number | null;
    market_residual?: number | null;
    market_return?: number | null;
    move?: number | null;
    name: string;
    opening_gap?: number | null;
    prior_range?: number | null;
    rebound?: OpenApiSchemas["ReboundEvidence"] | null;
    rebound_band?: "slow" | "moderate" | "fast" | null;
    rebound_date?: string | null;
    rebound_low_date?: string | null;
    recovered_fraction?: number | null;
    relative_return?: number | null;
    rising_days?: number | null;
    scope: "stock" | "market" | "industry" | "theme" | "custom";
    symbol: string;
    target: "stock" | "index" | "equal-weight" | "industry" | "theme" | "stock-group";
    trend?: "up" | "down" | "range" | "mixed" | null;
    trend_days?: number | null;
    trend_days_is_minimum?: boolean;
    uptrend_advancing_blocks?: number | null;
    uptrend_aligned_days?: number | null;
    uptrend_close_to_ma20?: number | null;
    uptrend_context?: OpenApiSchemas["MarketUptrendContextRead"] | null;
    uptrend_daily_rate?: number | null;
    uptrend_daily_volatility?: number | null;
    uptrend_max_daily_move?: number | null;
    uptrend_max_drawdown?: number | null;
    uptrend_path_efficiency?: number | null;
    uptrend_prior_return_20?: number | null;
    uptrend_prior_return_40?: number | null;
    uptrend_recent_daily_volatility?: number | null;
    uptrend_return_30?: number | null;
    uptrend_speed_band?: "slow" | "moderate" | "fast" | null;
    uptrend_stage?: "confirmed" | "structure_watch" | "pullback" | null;
    uptrend_started_on?: string | null;
    uptrend_top_two_gains_share?: number | null;
    uptrend_top_two_gains_share_30?: number | null;
    volatility_multiple?: number | null;
    volatility_now?: number | null;
    volatility_reference?: number | null;
    volume_industry?: OpenApiSchemas["MarketVolumeIndustryRead"] | null;
    volume_industry_level_two?: OpenApiSchemas["MarketVolumeIndustryRead"] | null;
    volume_ma20?: number | null;
    volume_ma5?: number | null;
    volume_price_is_low: boolean;
    volume_price_range?: OpenApiSchemas["VolumePriceRange"] | null;
    volume_ratio?: number | null;
    volume_shares?: number | null;
    volume_stock?: OpenApiSchemas["MarketVolumeStockRead"] | null;
    weekly_pullback?: OpenApiSchemas["WeeklyPullback"] | null;
    weekly_touch_date?: string | null;
    window: number;
  };
  "MarketAnomalyRuleRead": {
    code: "first_limit_up" | "first_limit_down" | "limit_up_streak" | "limit_down_streak" | "surge" | "selloff" | "range_break_up" | "range_break_down" | "failed_break_up" | "failed_break_down" | "volatility_expansion" | "volatility_compression" | "rounding_bottom" | "rounding_top" | "gap_up" | "gap_down" | "intraday_fade" | "intraday_recovery" | "amount_spike" | "amount_dryup" | "relative_strength" | "relative_weakness" | "board_relative_strength" | "board_relative_weakness" | "index_breadth_divergence" | "range_turn_up" | "downtrend_rebound" | "sustained_uptrend" | "early_steady_uptrend" | "volume_spike_ma5" | "weekly_uptrend_pullback";
    description: string;
    family: "limit" | "price" | "structure" | "volatility" | "session" | "liquidity" | "relative" | "opportunity";
    index_description?: string | null;
    label: string;
    profiles: Array<"stock" | "index">;
  };
  "MarketBenchmarkRead": {
    close: number | null;
    focus: string;
    group: "market" | "size" | "style" | "exchange";
    name: string;
    previous_close: number | null;
    publisher_type?: "exchange_or_index_provider" | "third_party" | null;
    recent_closes: Array<number>;
    source: "TuShare" | "Wind";
    status: "ok" | "delayed" | "empty" | "unavailable" | "unconfigured";
    symbol: string;
    trade_date: string | null;
  };
  "MarketBoxBreakoutEvaluationRead": {
    archived_sessions: number;
    confirmation_checks: Array<OpenApiSchemas["UptrendForecastCheck"]>;
    forecasts: Array<OpenApiSchemas["UptrendForecast"]>;
    observation_checks: Array<OpenApiSchemas["UptrendForecastCheck"]>;
    recorded: Array<OpenApiSchemas["UptrendOutcomeSummary"]>;
    replay: Array<OpenApiSchemas["UptrendOutcomeSummary"]>;
    rule_version: number;
    timing: OpenApiSchemas["BoxBreakoutTiming"];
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
    median_return?: number | null;
    suspended: number;
    trade_date: string;
    up: number;
    up_down_volume_ratio?: number | null;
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
  "MarketCandidateRead": {
    cadence_months: number;
    max_depth: number | null;
    min_child_samples: number | null;
    model: "ridge" | "lightgbm" | "logistic";
    num_leaves: number | null;
    penalty: number | null;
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
    candle_patterns?: Array<OpenApiSchemas["CandlePatternTagRead"]> | null;
    close: number | null;
    high: number | null;
    low: number | null;
    open: number | null;
    price_momentum_5: number | null;
    price_structure?: OpenApiSchemas["PriceStructurePointRead"] | null;
    rsi_20: number | null;
    sma_20: number | null;
    sma_5: number | null;
    trade_date: string;
    trend?: OpenApiSchemas["MarketTrendPointRead"] | null;
    trend_stages?: Array<OpenApiSchemas["TrendStageMarkRead"]> | null;
    turnover_averages?: OpenApiSchemas["ChartTurnoverAveragesRead"] | null;
    volume: number | null;
    volume_price?: OpenApiSchemas["VolumePricePointRead"] | null;
  };
  "MarketContext": {
    breadth: number | null;
    breadth_change5: number | null;
    large_return: number | null;
    market_repair: string;
    market_return: number | null;
    new_low_change5: number | null;
    source_id: string | null;
    stock_median: number | null;
    support_scope: string | null;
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
  "MarketDirectionBasisAuditRead": {
    actual_contracts: number;
    comparable_sessions: number;
    fixed_maturity_sessions: number;
    mapped_sessions: number;
    mapping_change_sessions: number;
    price_match_sessions: number;
    price_mismatch_sessions: number;
    same_contract_sessions: number;
    standard_quotes: number;
    valid_fixed_change_sessions: number;
  };
  "MarketDirectionBasisCalibrationBinRead": {
    actual: number;
    count: number;
    label: string;
    probability: number;
  };
  "MarketDirectionBasisCalibrationRead": {
    bins: Array<OpenApiSchemas["MarketDirectionBasisCalibrationBinRead"]>;
    high_actual: number | null;
    high_count: number;
    high_probability: number | null;
    matched_high_actual: number | null;
    matched_high_brier: number | null;
    matched_high_count: number;
    matched_high_probability: number | null;
  };
  "MarketDirectionBasisPhaseRead": {
    dates: number;
    delta: number;
    offset: number;
  };
  "MarketDirectionBasisReviewRead": {
    as_of: string;
    audit: OpenApiSchemas["MarketDirectionBasisAuditRead"];
    baselines: OpenApiSchemas["MarketDirectionNaiveScoresRead"];
    benchmark: string;
    comparisons: Array<OpenApiSchemas["MarketDirectionBasisTrialRead"]>;
    forward_mature_dates: number;
    index_count: number;
    panel_baselines: OpenApiSchemas["MarketDirectionNaiveScoresRead"];
    test_from: string;
    test_through: string;
    threshold: number;
  };
  "MarketDirectionBasisTailRead": {
    recall: number;
    samples: number;
  };
  "MarketDirectionBasisTrialRead": {
    active_folds: number;
    benchmark: OpenApiSchemas["MarketDirectionExperimentPairRead"];
    calibration: OpenApiSchemas["MarketDirectionBasisCalibrationRead"];
    latest_probability: number;
    model: string;
    name: string;
    panel: OpenApiSchemas["MarketDirectionExperimentPairRead"];
    panel_without_2025: OpenApiSchemas["MarketDirectionExperimentPairRead"];
    phases: Array<OpenApiSchemas["MarketDirectionBasisPhaseRead"]>;
    roll_free: OpenApiSchemas["MarketDirectionExperimentPairRead"];
    roll_window: OpenApiSchemas["MarketDirectionExperimentPairRead"];
    tail_2: OpenApiSchemas["MarketDirectionBasisTailRead"] | null;
    tail_5: OpenApiSchemas["MarketDirectionBasisTailRead"] | null;
    validation: OpenApiSchemas["MarketDirectionExperimentPairRead"];
    weak_breadth: OpenApiSchemas["MarketDirectionExperimentPairRead"];
    without_2025: OpenApiSchemas["MarketDirectionExperimentPairRead"];
    years: Array<OpenApiSchemas["MarketDirectionExperimentYearRead"]>;
  };
  "MarketDirectionBinaryCalibrationRead": {
    lower: number;
    mean_probability: number;
    observed_frequency: number;
    samples: number;
    upper: number;
  };
  "MarketDirectionBinaryForecastRead": {
    baseline: string;
    benchmark: string;
    candidate: string;
    default_release?: OpenApiSchemas["MarketDirectionDefaultReleaseRead"] | null;
    direction_basis_review?: OpenApiSchemas["MarketDirectionBasisReviewRead"] | null;
    direction_condition?: OpenApiSchemas["MarketDirectionConditionRead"] | null;
    direction_experiments?: OpenApiSchemas["MarketDirectionExperimentsRead"] | null;
    direction_factor_groups?: OpenApiSchemas["MarketDirectionFactorGroupRead"] | null;
    direction_optimization?: OpenApiSchemas["MarketDirectionOptimizationRead"] | null;
    direction_refinement?: OpenApiSchemas["MarketDirectionRefinementRead"] | null;
    direction_stock_transfer?: OpenApiSchemas["MarketDirectionStockTransferRead"] | null;
    direction_time_frequency?: OpenApiSchemas["MarketDirectionTimeFrequencyRead"] | null;
    direction_validation?: OpenApiSchemas["MarketDirectionValidationRead"] | null;
    features: Array<OpenApiSchemas["MarketDirectionFeatureRead"]>;
    history_end: string;
    history_start: string;
    horizon: 1 | 5 | 20 | 60;
    indices: Array<OpenApiSchemas["MarketDirectionBinaryIndexRead"]>;
    interval: OpenApiSchemas["MarketDirectionIntervalRead"];
    last_training_label_end: string;
    notes: Array<string>;
    overview: Array<OpenApiSchemas["MarketDirectionBinaryOverviewRead"]>;
    refits: Array<OpenApiSchemas["MarketDirectionRefitRead"]>;
    sample_date: string;
    target: "return_positive";
    test: Array<OpenApiSchemas["MarketDirectionScoreRead"]>;
    test_from: string;
    test_label_through: string;
    test_through: string;
    training_dates: number;
    training_pairs: number;
    validation: Array<OpenApiSchemas["MarketDirectionScoreRead"]>;
    validation_from: string;
    validation_through: string;
    verdict: "advantage" | "underperforms" | "inconclusive";
  };
  "MarketDirectionBinaryIndexRead": {
    baseline_probability_up: number;
    breakdown?: Array<OpenApiSchemas["MarketDirectionBreakdownRead"]>;
    calibration: Array<OpenApiSchemas["MarketDirectionBinaryCalibrationRead"]>;
    direction_comparison?: OpenApiSchemas["MarketDirectionIntervalRead"] | null;
    interval: OpenApiSchemas["MarketDirectionIntervalRead"];
    name: string;
    observed_frequency: number;
    probability_up: number;
    scores: Array<OpenApiSchemas["MarketDirectionScoreRead"]>;
    symbol: string;
  };
  "MarketDirectionBinaryOverviewRead": {
    accuracy?: number | null;
    baseline_accuracy?: number | null;
    horizon: 1 | 5 | 20 | 60;
    model?: string | null;
    probability_up: number;
    threshold?: number | null;
    verdict: "advantage" | "underperforms" | "inconclusive";
  };
  "MarketDirectionBreakdownRead": {
    after_accuracy: number;
    after_brier: number;
    before_accuracy: number;
    before_brier: number;
    days: number;
    label: string;
  };
  "MarketDirectionCalibrationRead": {
    direction: "up" | "down";
    lower: number;
    mean_probability: number;
    observed_frequency: number;
    samples: number;
    upper: number;
  };
  "MarketDirectionComparisonRead": {
    name: string;
    symbol: string;
    trade_date: string | null;
    windows: Record<string, OpenApiSchemas["MarketReturnSpreadRead"]>;
  };
  "MarketDirectionConditionGateRead": {
    active_dates: number;
    panel_active_rows: number;
    width: number | null;
  };
  "MarketDirectionConditionHorizonRead": {
    gate: OpenApiSchemas["MarketDirectionConditionGateRead"];
    horizon: 1 | 5 | 20 | 60;
    reference: string;
    scopes: Array<OpenApiSchemas["MarketDirectionConditionScopeRead"]>;
    test_from: string;
    test_through: string;
    threshold: number;
    trials: Array<OpenApiSchemas["MarketDirectionConditionTrialRead"]>;
  };
  "MarketDirectionConditionPhaseRead": {
    accuracy: number;
    brier: number;
    dates: number;
    offset: number;
  };
  "MarketDirectionConditionRead": {
    as_of: string;
    base_study_id: string;
    benchmark: string;
    forward: OpenApiSchemas["MarketDirectionProspectiveProgressRead"];
    horizons: Array<OpenApiSchemas["MarketDirectionConditionHorizonRead"]>;
    index_count: number;
    study_id: string;
  };
  "MarketDirectionConditionScopeRead": {
    dates: number;
    key: "main" | "panel" | "decline" | "q2_2024" | "decline_2024" | "weak";
    samples: number;
  };
  "MarketDirectionConditionTrialRead": {
    disagreement: OpenApiSchemas["MarketDirectionDisagreementRead"];
    intervals: OpenApiSchemas["MarketDirectionValidationIntervalsRead"];
    model: string;
    name: string;
    panel_disagreement: OpenApiSchemas["MarketDirectionDisagreementRead"];
    phases: Array<OpenApiSchemas["MarketDirectionConditionPhaseRead"]>;
    reference_disagreement: OpenApiSchemas["MarketDirectionDisagreementRead"];
    scores: Record<string, OpenApiSchemas["MarketDirectionFrequencyMetricsRead"]>;
    tail_5_recall: number;
    tail_5_samples: number;
  };
  "MarketDirectionDefaultReleaseRead": {
    approved_on: string;
    reference_report: string;
    selection: "historical_direction_accuracy";
    study_id: string;
  };
  "MarketDirectionDisagreementRead": {
    candidate_correct: number;
    disagreement_days: number;
    disagreements: number;
    net_correct: number;
    reference_correct: number;
    samples: number;
    switched_not_up: number;
    switched_up: number;
  };
  "MarketDirectionExperimentPairRead": {
    accuracy_delta?: OpenApiSchemas["MarketDirectionIntervalRead"] | null;
    baseline: OpenApiSchemas["MarketDirectionScoreRead"];
    brier_delta?: OpenApiSchemas["MarketDirectionIntervalRead"] | null;
    candidate: OpenApiSchemas["MarketDirectionScoreRead"];
  };
  "MarketDirectionExperimentRead": {
    benchmark: OpenApiSchemas["MarketDirectionExperimentPairRead"];
    fields_added: Array<OpenApiSchemas["MarketDirectionFeatureRead"]>;
    fields_removed: Array<OpenApiSchemas["MarketDirectionFeatureRead"]>;
    latest_baseline_probability: number;
    latest_probability: number;
    model: "direction_selection" | "regime_interactions" | "weak_market";
    panel: OpenApiSchemas["MarketDirectionExperimentPairRead"];
    validation: OpenApiSchemas["MarketDirectionExperimentPairRead"];
    weak_breadth?: OpenApiSchemas["MarketDirectionExperimentPairRead"] | null;
    years: Array<OpenApiSchemas["MarketDirectionExperimentYearRead"]>;
  };
  "MarketDirectionExperimentYearRead": {
    accuracy_delta?: OpenApiSchemas["MarketDirectionIntervalRead"] | null;
    baseline: OpenApiSchemas["MarketDirectionScoreRead"];
    brier_delta?: OpenApiSchemas["MarketDirectionIntervalRead"] | null;
    candidate: OpenApiSchemas["MarketDirectionScoreRead"];
    year: number;
  };
  "MarketDirectionExperimentsRead": {
    benchmark: string;
    comparisons: Array<OpenApiSchemas["MarketDirectionExperimentRead"]>;
    forward_mature_dates: number;
    frozen_through: string;
    index_count: number;
    test_from: string;
    test_through: string;
    threshold: number;
    validation_from: string;
    validation_through: string;
  };
  "MarketDirectionFactorGroupCoverageRead": {
    dates: number;
    description: string;
    first: string | null;
    key: string;
    last: string | null;
    name: string;
  };
  "MarketDirectionFactorGroupHorizonRead": {
    first: string;
    horizon: 1 | 5 | 20 | 60;
    last: string;
    reference: string;
    reference_key: string;
    threshold: number;
    trials: Array<OpenApiSchemas["MarketDirectionFactorGroupTrialRead"]>;
  };
  "MarketDirectionFactorGroupRead": {
    as_of: string;
    base_study_id: string;
    coverage: Array<OpenApiSchemas["MarketDirectionFactorGroupCoverageRead"]>;
    forward: OpenApiSchemas["MarketDirectionProspectiveProgressRead"];
    gaps: Array<string>;
    horizons: Array<OpenApiSchemas["MarketDirectionFactorGroupHorizonRead"]>;
    index_count: number;
    study_id: string;
  };
  "MarketDirectionFactorGroupScoresRead": {
    active_baseline: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"] | null;
    active_candidate: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"] | null;
    active_days: number;
    active_samples: number;
    baseline: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
    candidate: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
    disagreement: OpenApiSchemas["MarketDirectionDisagreementRead"];
    intervals: OpenApiSchemas["MarketDirectionValidationIntervalsRead"];
  };
  "MarketDirectionFactorGroupTrialRead": {
    fields: Array<string>;
    key: "risk_tail" | "crowding" | "limit_sentiment" | "valuation";
    name: string;
    scores: Record<string, OpenApiSchemas["MarketDirectionFactorGroupScoresRead"]>;
    verdict: "insufficient" | "promising" | "inconclusive";
    years: Array<OpenApiSchemas["MarketDirectionFactorGroupYearRead"]>;
  };
  "MarketDirectionFactorGroupYearRead": {
    active_days: number;
    baseline: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
    candidate: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
    year: number;
  };
  "MarketDirectionFeatureRead": {
    key: string;
    label: string;
  };
  "MarketDirectionForecastRead": {
    baseline: string;
    benchmark: string;
    candidate: string;
    features: Array<OpenApiSchemas["MarketDirectionFeatureRead"]>;
    history_end: string;
    history_start: string;
    horizon: 1 | 5 | 20 | 60;
    indices: Array<OpenApiSchemas["MarketDirectionIndexRead"]>;
    interval: OpenApiSchemas["MarketDirectionIntervalRead"];
    last_training_label_end: string;
    notes: Array<string>;
    overview: Array<OpenApiSchemas["MarketDirectionOverviewRead"]>;
    refits: Array<OpenApiSchemas["MarketDirectionRefitRead"]>;
    sample_date: string;
    test: Array<OpenApiSchemas["MarketDirectionScoreRead"]>;
    test_from: string;
    test_label_through: string;
    test_through: string;
    training_dates: number;
    training_pairs: number;
    validation: Array<OpenApiSchemas["MarketDirectionScoreRead"]>;
    validation_from: string;
    validation_through: string;
    verdict: "advantage" | "underperforms" | "inconclusive";
  };
  "MarketDirectionFrequencyHorizonRead": {
    baseline: OpenApiSchemas["MarketDirectionFrequencyNaiveRead"];
    comparisons: Array<OpenApiSchemas["MarketDirectionFrequencyTrialRead"]>;
    horizon: 1 | 5 | 20 | 60;
    native_through: string;
    test_from: string;
    test_through: string;
    threshold: number;
    validation_candidate: string;
  };
  "MarketDirectionFrequencyMetricsRead": {
    accuracy: number;
    auc: number | null;
    balanced_accuracy: number | null;
    brier: number;
    dates: number;
    log_loss: number;
    not_up_recall: number | null;
    samples: number;
    up_recall: number | null;
  };
  "MarketDirectionFrequencyNaiveRead": {
    always_not_up: number;
    always_up: number;
    random: number;
  };
  "MarketDirectionFrequencyScopesRead": {
    common: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
    native: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
    panel: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
    roll_free: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
    validation: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
    weak: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
    without_2025: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
  };
  "MarketDirectionFrequencyTrialRead": {
    interval: OpenApiSchemas["MarketDirectionIntervalRead"];
    model: string;
    name: string;
    scopes: OpenApiSchemas["MarketDirectionFrequencyScopesRead"];
  };
  "MarketDirectionIndexRead": {
    calibration: Array<OpenApiSchemas["MarketDirectionCalibrationRead"]>;
    interval: OpenApiSchemas["MarketDirectionIntervalRead"];
    name: string;
    reference: OpenApiSchemas["MarketDirectionProbabilitiesRead"];
    scores: Array<OpenApiSchemas["MarketDirectionScoreRead"]>;
    symbol: string;
    trained: OpenApiSchemas["MarketDirectionProbabilitiesRead"];
  };
  "MarketDirectionIntervalRead": {
    block_days: number;
    lower: number;
    mean: number;
    replications: number;
    upper: number;
  };
  "MarketDirectionNaiveScoresRead": {
    not_up: number;
    random: number;
    up: number;
  };
  "MarketDirectionOptimizationRead": {
    baseline_threshold: number;
    breakdown: Array<OpenApiSchemas["MarketDirectionBreakdownRead"]>;
    direction_comparison: OpenApiSchemas["MarketDirectionIntervalRead"];
    threshold: number;
    validation_trials: Array<OpenApiSchemas["MarketDirectionSelectionRead"]>;
  };
  "MarketDirectionOverviewRead": {
    horizon: 1 | 5 | 20 | 60;
    reference: OpenApiSchemas["MarketDirectionProbabilitiesRead"];
    trained: OpenApiSchemas["MarketDirectionProbabilitiesRead"];
    verdict: "advantage" | "underperforms" | "inconclusive";
  };
  "MarketDirectionProbabilitiesRead": {
    down: number;
    flat: number;
    up: number;
  };
  "MarketDirectionProspectiveHorizonRead": {
    benchmark_disagreement?: Record<string, OpenApiSchemas["MarketDirectionDisagreementRead"]>;
    horizon: 1 | 5 | 20 | 60;
    mature_dates: number;
    mature_predictions: number;
    metrics?: Record<string, OpenApiSchemas["MarketDirectionFrequencyMetricsRead"]>;
    pending_dates: number;
    pending_predictions: number;
  };
  "MarketDirectionProspectiveProgressRead": {
    first_recorded_at?: string | null;
    periods: Array<OpenApiSchemas["MarketDirectionProspectiveHorizonRead"]>;
    through?: string | null;
  };
  "MarketDirectionRead": {
    comparisons: Array<OpenApiSchemas["MarketDirectionComparisonRead"]>;
    rows: Array<OpenApiSchemas["MarketDirectionRowRead"]>;
    status: "loading" | "ok" | "unavailable";
    trade_date?: string | null;
  };
  "MarketDirectionRefinementRead": {
    baselines: OpenApiSchemas["MarketDirectionNaiveScoresRead"];
    benchmark: string;
    comparisons: Array<OpenApiSchemas["MarketDirectionRefinementTrialRead"]>;
    data_sources: Array<OpenApiSchemas["MarketDirectionRefinementSourceRead"]>;
    forward_mature_dates: number;
    frozen_through: string;
    index_count: number;
    panel_baselines: OpenApiSchemas["MarketDirectionNaiveScoresRead"];
    test_from: string;
    test_through: string;
    threshold: number;
  };
  "MarketDirectionRefinementSourceRead": {
    description: string;
    name: string;
    state: "available" | "unavailable" | "proxy";
  };
  "MarketDirectionRefinementTrialRead": {
    active_folds: number;
    benchmark: OpenApiSchemas["MarketDirectionExperimentPairRead"];
    fields_added: Array<OpenApiSchemas["MarketDirectionFeatureRead"]>;
    latest_probability: number;
    model: string;
    name: string;
    panel: OpenApiSchemas["MarketDirectionExperimentPairRead"];
    validation: OpenApiSchemas["MarketDirectionExperimentPairRead"];
    weak_breadth?: OpenApiSchemas["MarketDirectionExperimentPairRead"] | null;
    years: Array<OpenApiSchemas["MarketDirectionExperimentYearRead"]>;
  };
  "MarketDirectionRefitRead": {
    dates: number;
    fields: Array<string>;
    first_prediction: string;
    first_training: string;
    last_label_end: string;
    last_prediction: string;
    model: string;
    samples: number;
  };
  "MarketDirectionResearchRead": {
    forecast?: OpenApiSchemas["MarketDirectionBinaryForecastRead"] | OpenApiSchemas["MarketDirectionForecastRead"] | null;
    message?: string | null;
    publication?: OpenApiSchemas["ModelPublicationRead"] | null;
    source_versions?: Array<string>;
    state: "available" | "no_data";
    versions?: Array<OpenApiSchemas["ModelPublicationRead"]>;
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
  "MarketDirectionScoreRead": {
    accuracy: number | null;
    auc: number | null;
    balanced_accuracy?: number | null;
    brier: number;
    confident_accuracy: number | null;
    confident_coverage: number | null;
    dates: number;
    decision_coverage?: number | null;
    log_loss: number;
    model: string;
    not_up_recall?: number | null;
    samples: number;
    threshold?: number | null;
    up_recall?: number | null;
  };
  "MarketDirectionSelectionRead": {
    benchmark_accuracy: number;
    benchmark_brier: number;
    eligible: boolean;
    model: string;
    panel_accuracy: number;
    panel_brier: number;
    score: number;
    threshold: number;
  };
  "MarketDirectionStockTransferRead": {
    as_of: string;
    base_study_id: string;
    earliest_oof: string;
    forward: OpenApiSchemas["MarketDirectionProspectiveProgressRead"];
    horizons: Array<OpenApiSchemas["MarketDirectionTransferHorizonRead"]>;
    index_count: number;
    latest: OpenApiSchemas["MarketDirectionTransferFitRead"];
    membership: Array<OpenApiSchemas["MarketDirectionTransferMembershipRead"]>;
    scope: string;
    stock: OpenApiSchemas["MarketDirectionTransferStockRead"];
    study_id: string;
  };
  "MarketDirectionTimeFrequencyRead": {
    as_of: string;
    benchmark: string;
    folds: number;
    forward_mature_dates: number;
    history_end: string;
    history_start: string;
    horizons: Array<OpenApiSchemas["MarketDirectionFrequencyHorizonRead"]>;
    index_count: number;
  };
  "MarketDirectionTransferFitRead": {
    stock_folds: number;
    stock_rows_20: number;
    stock_rows_5: number;
  };
  "MarketDirectionTransferHorizonRead": {
    first: string;
    horizon: 1 | 5 | 20 | 60;
    last: string;
    threshold: number;
    transfer_effect: Record<string, OpenApiSchemas["MarketDirectionValidationIntervalsRead"]>;
    trials: Array<OpenApiSchemas["MarketDirectionTransferTrialRead"]>;
  };
  "MarketDirectionTransferMembershipRead": {
    index: string;
    known_at: string;
    members: number;
    probability_20: number | null;
    probability_5: number | null;
    scored: number;
    scored_weight: number;
    snapshot_date: string;
  };
  "MarketDirectionTransferStockRead": {
    dates: number;
    rows: number;
    start: string;
    stocks: number;
    through: string;
  };
  "MarketDirectionTransferTrialRead": {
    model: "published" | "market_ridge" | "aggregate_ridge" | "transfer_ridge";
    name: string;
    scopes: Record<string, OpenApiSchemas["MarketDirectionFrequencyMetricsRead"]>;
    years: Array<OpenApiSchemas["MarketDirectionValidationYearRead"]>;
  };
  "MarketDirectionValidationCohortRead": {
    dimension: string;
    label: string;
    metrics: Record<string, OpenApiSchemas["MarketDirectionFrequencyMetricsRead"]>;
  };
  "MarketDirectionValidationHorizonRead": {
    diagnostics?: Array<OpenApiSchemas["MarketDirectionValidationCohortRead"]>;
    horizon: 1 | 5 | 20 | 60;
    models: Array<OpenApiSchemas["MarketDirectionValidationTrialRead"]>;
    naive: OpenApiSchemas["MarketDirectionFrequencyNaiveRead"];
    native_through: string;
    prospective_models: Array<string>;
    test_from: string;
    test_through: string;
    threshold: number;
  };
  "MarketDirectionValidationIntervalsRead": {
    accuracy: OpenApiSchemas["MarketDirectionIntervalRead"];
    brier: OpenApiSchemas["MarketDirectionIntervalRead"];
  };
  "MarketDirectionValidationRead": {
    benchmark: string;
    forward: OpenApiSchemas["MarketDirectionProspectiveProgressRead"];
    frozen_through: string;
    horizons: Array<OpenApiSchemas["MarketDirectionValidationHorizonRead"]>;
    index_count: number;
    study_id: string;
  };
  "MarketDirectionValidationScopesRead": {
    common: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
    native: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
    panel: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
    validation: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
    weak: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
    without_2025: OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
  };
  "MarketDirectionValidationTrialRead": {
    against_ridge?: OpenApiSchemas["MarketDirectionValidationIntervalsRead"] | null;
    intervals: OpenApiSchemas["MarketDirectionValidationIntervalsRead"];
    model: string;
    name: string;
    positive_phases: number;
    scopes: OpenApiSchemas["MarketDirectionValidationScopesRead"];
    tail_5: OpenApiSchemas["MarketDirectionBasisTailRead"];
    weak_intervals?: OpenApiSchemas["MarketDirectionValidationIntervalsRead"] | null;
    years: Array<OpenApiSchemas["MarketDirectionValidationYearRead"]>;
  };
  "MarketDirectionValidationYearRead": {
    accuracy: number;
    auc: number | null;
    balanced_accuracy: number | null;
    brier: number;
    dates: number;
    log_loss: number;
    not_up_recall: number | null;
    samples: number;
    up_recall: number | null;
    year: number;
  };
  "MarketEarlyUptrendEvaluationRead": {
    archived_sessions?: number;
    checks?: Array<OpenApiSchemas["UptrendForecastCheck"]>;
    forecasts?: Array<OpenApiSchemas["UptrendForecast"]>;
    recorded?: Array<OpenApiSchemas["UptrendOutcomeSummary"]>;
    replay?: Array<OpenApiSchemas["UptrendOutcomeSummary"]>;
    timing: OpenApiSchemas["EarlyUptrendTiming"];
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
    hypothesis: "M2" | "M4" | null;
    id: "defensive_divergence" | "technology_rebound" | "communication_leadership";
    industries: Array<OpenApiSchemas["MarketExampleIndustryRead"]>;
    market: "M0" | "M1" | "M2" | "M3" | "M4" | "M5";
    metrics: Array<OpenApiSchemas["MarketExampleMetricRead"]>;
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
    regime_v5?: OpenApiSchemas["MarketRegimeV5Read"] | null;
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
    range_state?: "M3a" | "M3b" | "M3c" | null;
    reason: "confirmed" | "missing" | "conflict" | "undecided";
    rebound_stage?: "decline" | "exhaustion" | "repair" | "expansion" | "fade" | null;
    risk: "low" | "normal" | "high" | "veto" | "unknown";
    risk_triggers: Array<string>;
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
  "MarketEventIndexRead": {
    name: string;
    observed_on: string | null;
    price_available: boolean;
    status: "ok" | "partial" | "unconfigured" | "unavailable";
    symbol: string;
  };
  "MarketEventLinkRead": {
    correlation: number;
    first: string;
    known_on: string;
    paired_sessions: number;
    second: string;
  };
  "MarketEventMemberRead": {
    basis: OpenApiSchemas["RecoveryMeasurementRead"] | null;
    confirmation_on: string | null;
    ended_on: string | null;
    name: string;
    origin: string;
    phase: OpenApiSchemas["RecoveryPhasePointRead"];
    phase_measurements: Array<OpenApiSchemas["RecoveryMeasurementRead"]>;
    prices: Array<OpenApiSchemas["MarketEventPriceRead"]>;
    symbol: string;
    timeline: Array<OpenApiSchemas["RecoveryPhasePointRead"]>;
  };
  "MarketEventPriceRead": {
    day: string;
    rebased_close: number | null;
  };
  "MarketEventRulesRead": {
    correlation_window: number;
    maximum_origin_gap: number;
    minimum_correlation: number;
    minimum_pairs: number;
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
  "MarketExpandingCandidateRead": {
    feature_count: number;
    key: string;
    model: "ridge" | "elastic_net" | "lightgbm";
    months: number;
    penalty: number;
    scope: "single" | "local" | "panel";
  };
  "MarketExpandingDiagnosticRead": {
    block_days: number;
    lower: number;
    model: string;
    replications: number;
    upper: number;
  };
  "MarketExpandingIndexRead": {
    family: string;
    first_quote: string | null;
    first_sample: string | null;
    launch: string;
    name: string;
    observations: number;
    provider_code: string | null;
    symbol: string;
    test_samples: number;
    train_before_test: number;
  };
  "MarketExpandingPredictionRead": {
    name: string;
    panel_test_scores: Array<OpenApiSchemas["MarketExpandingScoreRead"]>;
    predictions: Record<string, number>;
    symbol: string;
    test_scores: Array<OpenApiSchemas["MarketExpandingScoreRead"]>;
  };
  "MarketExpandingRefitRead": {
    dates: number;
    fields: Array<string>;
    first_prediction: string;
    first_training: string;
    last_label_end: string;
    last_prediction: string;
    last_training: string;
    model: string;
    samples: number;
    schedule: number;
    scope: string;
  };
  "MarketExpandingScoreRead": {
    dates: number;
    direction_accuracy: number | null;
    mae: number | null;
    model: string;
    r2_oos: number | null;
    rmse: number | null;
    samples: number;
  };
  "MarketExpandingStudyRead": {
    candidates: Array<OpenApiSchemas["MarketExpandingCandidateRead"]>;
    diagnostic?: OpenApiSchemas["MarketExpandingDiagnosticRead"] | null;
    history_end: string;
    history_sessions: number;
    history_start: string;
    index_coverage: Array<OpenApiSchemas["MarketExpandingIndexRead"]>;
    index_results: Array<OpenApiSchemas["MarketExpandingPredictionRead"]>;
    legacy_overlap?: Array<OpenApiSchemas["MarketExpandingScoreRead"]>;
    notes: Array<string>;
    preferred_model: string;
    preferred_passes: boolean;
    refits: Array<OpenApiSchemas["MarketExpandingRefitRead"]>;
    test: Array<OpenApiSchemas["MarketExpandingScoreRead"]>;
    test_from: string;
    test_through: string;
    test_years: Array<OpenApiSchemas["MarketExpandingYearRead"]>;
    validation: Array<OpenApiSchemas["MarketExpandingScoreRead"]>;
    validation_from: string;
    validation_through: string;
  };
  "MarketExpandingYearRead": {
    scores: Array<OpenApiSchemas["MarketExpandingScoreRead"]>;
    year: number;
  };
  "MarketFavoriteCreate": {
    name: string;
  };
  "MarketFavoriteRead": {
    created_at: string;
    kind: "fund" | "index" | "market-board" | "industry" | "theme" | "stock-group" | "equal-weight";
    name: string;
    symbol: string;
  };
  "MarketFitRow": {
    market: "M1" | "M2" | "M3" | "M4" | "M5" | "M6";
    permissions: Record<string, "priority" | "observe" | "pause">;
  };
  "MarketForecastRead": {
    benchmark?: string | null;
    expanding?: OpenApiSchemas["MarketExpandingStudyRead"] | null;
    forecast?: OpenApiSchemas["MarketReturnForecastRead"] | null;
    message?: string | null;
    publication?: OpenApiSchemas["ModelPublicationRead"] | null;
    source_versions?: Array<string>;
    state: "available" | "no_data";
    structure?: OpenApiSchemas["MarketStructureStudyRead"] | null;
    study?: OpenApiSchemas["MarketWalkForwardStudyRead"] | null;
    versions?: Array<OpenApiSchemas["ModelPublicationRead"]>;
  };
  "MarketHistoryPageRead": {
    adjustment?: "raw" | "forward_adjusted" | "backward_adjusted";
    adjustment_anchor?: string | null;
    adjustment_basis?: number | null;
    adjustment_pending_on?: string | null;
    adjustment_status?: "ok" | "partial" | "missing" | "unavailable" | "permission" | null;
    analytics?: OpenApiSchemas["MarketPriceAnalyticsRead"] | null;
    kind: "index" | "stock" | "fund";
    latest_daily?: OpenApiSchemas["MarketMonitorBar"] | null;
    live_daily?: OpenApiSchemas["MarketLiveDailyRead"] | null;
    live_period?: OpenApiSchemas["MarketLivePeriodRead"] | null;
    live_refresh_at?: string | null;
    next_before?: string | null;
    rows: Array<OpenApiSchemas["MarketMonitorBar"]>;
    source: "TuShare" | "Wind";
    status: "ok" | "delayed" | "empty" | "unavailable" | "unconfigured";
    symbol: string;
    volume_forecast?: OpenApiSchemas["MarketVolumeForecastRead"] | null;
  };
  "MarketIndexRiskRead": {
    atr14_ratio: number | null;
    downside_volatility20: number | null;
    drawdown_percentile?: number | null;
    drawdowns: Record<string, number | null>;
    maximum_drawdown60?: number | null;
    regime: "low_vol_up" | "high_vol_up" | "low_vol_down" | "high_vol_down" | "flat" | null;
    return20: number | null;
    volatility20: number | null;
    volatility_baseline: number | null;
    volatility_percentile?: number | null;
  };
  "MarketIndustryDirectoryRead": {
    as_of?: string | null;
    level_one?: Record<string, string>;
    level_two?: Record<string, OpenApiSchemas["IndustryLevelTwoRead"]>;
    source?: "TuShare";
    status: "ok" | "partial" | "loading" | "unconfigured" | "unavailable" | "permission";
    stocks?: Record<string, OpenApiSchemas["StockIndustryDirectoryRow"]>;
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
  "MarketListingBoardRead": {
    board_index?: OpenApiSchemas["BoardIndexRead"] | null;
    catalog_date?: string | null;
    items: Array<OpenApiSchemas["MarketInstrumentMatchRead"]>;
    source?: "TuShare";
    source_id?: string | null;
    source_revision?: number | null;
    status: "ok" | "partial" | "unconfigured" | "unavailable";
    total?: number;
  };
  "MarketLiveDailyRead": {
    delayed?: boolean;
    estimated_adjustment?: boolean;
    market_open: boolean;
    method: "futu_minutes" | "futu_current_daily" | "futu_daily";
    observed_at: string;
    previous_trade_date?: string | null;
    raw_bar: OpenApiSchemas["MarketMonitorBar"];
    raw_only?: boolean;
    source_id: string;
    source_revision: number;
    trade_date: string;
  };
  "MarketLivePeriodRead": {
    delayed?: boolean;
    market_open: boolean;
    observed_at: string;
    period: "week" | "month" | "quarter" | "year";
    source_id: string;
    source_revision: number;
    trade_date: string;
  };
  "MarketMonitorBar": {
    amount?: number | null;
    candle_patterns?: Array<OpenApiSchemas["CandlePatternTagRead"]> | null;
    close: number;
    high: number;
    low: number;
    open: number;
    previous_close: number | null;
    price_phase?: OpenApiSchemas["PricePhasePointRead"] | null;
    price_structure?: OpenApiSchemas["PriceStructurePointRead"] | null;
    trade_date: string;
    trend?: OpenApiSchemas["MarketTrendPointRead"] | null;
    trend_stages?: Array<OpenApiSchemas["TrendStageMarkRead"]> | null;
    turnover_averages?: OpenApiSchemas["ChartTurnoverAveragesRead"] | null;
    volume: number | null;
    volume_price?: OpenApiSchemas["VolumePricePointRead"] | null;
  };
  "MarketMonitorRead": {
    checked_at: string;
    items: Array<OpenApiSchemas["MarketBenchmarkRead"]>;
    trade_date: string | null;
  };
  "MarketMonitorSeries": {
    adjustment?: "raw" | "forward_adjusted" | "backward_adjusted";
    adjustment_anchor?: string | null;
    adjustment_basis?: number | null;
    adjustment_pending_on?: string | null;
    adjustment_status?: "ok" | "partial" | "missing" | "unavailable" | "permission" | null;
    analytics?: OpenApiSchemas["MarketPriceAnalyticsRead"] | null;
    kind: "index" | "stock" | "fund";
    latest_daily?: OpenApiSchemas["MarketMonitorBar"] | null;
    live_daily?: OpenApiSchemas["MarketLiveDailyRead"] | null;
    live_period?: OpenApiSchemas["MarketLivePeriodRead"] | null;
    live_refresh_at?: string | null;
    rows: Array<OpenApiSchemas["MarketMonitorBar"]>;
    source: "TuShare" | "Wind";
    status: "ok" | "delayed" | "empty" | "unavailable" | "unconfigured";
    symbol: string;
    volume_forecast?: OpenApiSchemas["MarketVolumeForecastRead"] | null;
  };
  "MarketObservationRead": {
    benchmark_status?: "ok" | "delayed" | "empty" | "unavailable" | "unconfigured" | null;
    benchmark_symbol: string;
    observation?: OpenApiSchemas["MarketPriceObservationRead"] | null;
    residual?: OpenApiSchemas["MarketResidualObservationRead"] | null;
    source: "TuShare" | "Wind";
    status: "ok" | "delayed" | "empty" | "unavailable" | "unconfigured";
  };
  "MarketPageQuoteRead": {
    amount_cny?: number | null;
    amplitude?: number | null;
    change_cny?: number | null;
    close?: number | null;
    high?: number | null;
    low?: number | null;
    observed_at?: string | null;
    open?: number | null;
    previous_close?: number | null;
    return_ratio?: number | null;
    source: "Futu" | "TuShare";
    source_id?: string | null;
    source_revision?: number | null;
    trade_date: string;
    volume_shares?: number | null;
  };
  "MarketPageQuoteTarget": {
    kind: "index" | "stock" | "fund";
    symbol: string;
  };
  "MarketPageQuotesRead": {
    items?: Record<string, OpenApiSchemas["MarketPageQuoteRead"]>;
    market_open?: boolean;
    refresh_at?: string | null;
  };
  "MarketPageQuotesRequest": {
    targets: Array<OpenApiSchemas["MarketPageQuoteTarget"]>;
  };
  "MarketPhaseReturnScoreRead": {
    direction_accuracy: number | null;
    mae: number | null;
    model: string;
    r2_oos: number | null;
    rmse: number | null;
  };
  "MarketPriceAnalyticsRead": {
    maximum_drawdown_60: number | null;
    momentum_20: number | null;
    momentum_5: number | null;
    momentum_60: number | null;
    rsi_20: number | null;
    volatility_20: number | null;
  };
  "MarketPriceObservationRead": {
    amount: number | null;
    amount_ratio20: number | null;
    analytics: OpenApiSchemas["MarketPriceAnalyticsRead"];
    atr20: number | null;
    close: number;
    distance_to_high20: number | null;
    distance_to_high5: number | null;
    extension_atr20: number | null;
    intraday_log_return: number | null;
    latest_return: number | null;
    overnight_log_return: number | null;
    peak_drawdown60: number | null;
    prior_high20: number | null;
    prior_high5: number | null;
    relative_log_returns: Record<string, number | null>;
    trade_date: string;
    trend: OpenApiSchemas["MarketTrendPointRead"];
  };
  "MarketProbabilityScoreRead": {
    accuracy: number;
    brier: number;
    log_loss: number;
    model: "logistic" | "historical_rate";
    observed_rate: number;
    probability: number;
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
  "MarketReboundEvaluationRead": {
    archived_sessions: number;
    confirmation_checks: Array<OpenApiSchemas["UptrendForecastCheck"]>;
    forecasts: Array<OpenApiSchemas["UptrendForecast"]>;
    observation_checks: Array<OpenApiSchemas["UptrendForecastCheck"]>;
    recent_replay?: Array<OpenApiSchemas["UptrendOutcomeSummary"]>;
    recent_window_from?: string | null;
    recorded: Array<OpenApiSchemas["UptrendOutcomeSummary"]>;
    replay: Array<OpenApiSchemas["UptrendOutcomeSummary"]>;
    rule_version: number;
    timing: OpenApiSchemas["BoxBreakoutTiming"];
  };
  "MarketRecoveryEventRead": {
    confirmation_on: string | null;
    ended_on: string | null;
    event_id: string;
    links: Array<OpenApiSchemas["MarketEventLinkRead"]>;
    members: Array<OpenApiSchemas["MarketEventMemberRead"]>;
    origin: string;
    pending_correlation: boolean;
    phase: "PH0" | "PH1" | "PH2" | "PH3" | "FAIL" | "END";
  };
  "MarketRecoveryEventsRead": {
    active_events?: number;
    as_of?: string | null;
    confirmed_events?: number;
    events?: Array<OpenApiSchemas["MarketRecoveryEventRead"]>;
    indexes: Array<OpenApiSchemas["MarketEventIndexRead"]>;
    multi_index_events?: number;
    policy: OpenApiSchemas["MarketEventRulesRead"];
    start?: string | null;
    status: "ok" | "partial" | "unconfigured" | "unavailable";
  };
  "MarketReferenceRead": {
    code: string;
    country_code: string | null;
    currency: string;
    id: string;
    name: string;
    timezone: string;
  };
  "MarketRefitRead": {
    cadence_months: number;
    features: number;
    first_prediction: string;
    first_training: string;
    last_label_end: string;
    last_prediction: string;
    last_training: string;
    model: "ridge" | "lightgbm" | "logistic";
    samples: number;
  };
  "MarketRegimeV5Read": {
    broad_exit_breadth20: number;
    candidate_days: number;
    checks: Record<string, Record<string, boolean | null>>;
    confirmation_days: number;
    dimensions?: OpenApiSchemas["RegimeDimensionsRead"] | null;
    indicator_readings?: OpenApiSchemas["RegimeIndicatorReadings"] | null;
    labels: Array<"M0" | "M1" | "M2" | "M3" | "M4" | "M5" | "M6">;
    market: "M0" | "M1" | "M2" | "M3" | "M4" | "M5" | "M6";
    measurements: OpenApiSchemas["RegimeMeasurementsRead"];
    proposed: "M0" | "M1" | "M2" | "M3" | "M4" | "M5" | "M6";
    risk_rules?: OpenApiSchemas["MarketRiskRulesRead"] | null;
    rotation: OpenApiSchemas["RotationRead"];
    rules?: Record<string, Record<string, OpenApiSchemas["RegimeRuleRead"]>>;
    sectors: Array<OpenApiSchemas["ScopedRegimeRead"]>;
    themes?: Array<OpenApiSchemas["ScopedRegimeRead"]>;
    thresholds: Record<string, number>;
    transition: "stable" | "confirming" | "confirmed" | "hysteresis" | "missing" | "risk_override";
    version: string;
  };
  "MarketResidualObservationRead": {
    daily_acceleration?: number | null;
    industry_name?: string | null;
    industry_symbol?: string | null;
    momentum20?: number | null;
    momentum5?: number | null;
    previous_momentum5?: number | null;
    reversal10?: number | null;
    status: "ok" | "missing_industry" | "insufficient_history";
  };
  "MarketReturnFeatureRead": {
    available_today: boolean;
    label: string;
    name: string;
    training_coverage: number;
    used: boolean;
  };
  "MarketReturnForecastRead": {
    features: Array<OpenApiSchemas["MarketReturnFeatureRead"]>;
    horizon: number;
    last_training_label_end: string;
    lightgbm_message: string | null;
    models: Array<OpenApiSchemas["MarketReturnModelRead"]>;
    result_hash: string;
    sample_date: string;
    training_dates: number;
    validation: Array<OpenApiSchemas["MarketReturnValidationRead"]>;
  };
  "MarketReturnModelRead": {
    direction_accuracy: number | null;
    mae: number | null;
    model: "expanding_mean" | "rolling_mean" | "ewma" | "ridge" | "elastic_net" | "lightgbm";
    prediction: number;
    r2_oos: number | null;
    rmse: number | null;
  };
  "MarketReturnSpreadRead": {
    benchmark_return: number;
    equal_weight_return: number;
    opposite_directions: boolean;
    spread: number;
    start_date: string;
  };
  "MarketReturnValidationRead": {
    forecasts: Record<string, number>;
    label_end: string;
    realized_return: number;
    sample_date: string;
  };
  "MarketRiskForecastRead": {
    feature_count: number;
    horizon: number;
    last_training_label_end: string;
    loss_threshold: number;
    mean_predicted_loss_rate: number | null;
    messages: Array<string>;
    observed_loss_rate: number | null;
    observed_p10_rate: number | null;
    quantile_interval_coverage: number | null;
    result_hash: string;
    sample_date: string;
    scores: Array<OpenApiSchemas["MarketRiskScoreRead"]>;
    training_dates: number;
    training_loss_events: number;
    validation: Array<OpenApiSchemas["MarketRiskValidationRead"]>;
  };
  "MarketRiskPointRead": {
    index: OpenApiSchemas["MarketIndexRiskRead"];
    status: "normal" | "review" | "veto" | "insufficient";
    stocks: OpenApiSchemas["MarketStockRiskRead"];
    trade_date: string;
    triggers: Array<"limit_down" | "extreme_down" | "gap_correlation" | "drawdown" | "high_vol_down" | "missing">;
  };
  "MarketRiskPredictionRead": {
    benchmark?: string | null;
    forecast?: OpenApiSchemas["MarketRiskForecastRead"] | null;
    message?: string | null;
    publication?: OpenApiSchemas["ModelPublicationRead"] | null;
    source_versions?: Array<string>;
    state: "available" | "no_data";
    versions?: Array<OpenApiSchemas["ModelPublicationRead"]>;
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
  "MarketRiskScoreRead": {
    metric: "mae" | "pinball" | "brier";
    model: string;
    prediction: number;
    samples: number;
    score: number | null;
    task: "expected_return" | "volatility" | "quantiles" | "historical_quantiles" | "loss_probability" | "up_probability" | "adverse_excursion" | "maximum_drawdown";
  };
  "MarketRiskValidationRead": {
    adverse_excursion: number | null;
    forecasts: Record<string, Record<string, number>>;
    label_end: string;
    maximum_drawdown: number;
    realized_return: number;
    realized_volatility: number;
    sample_date: string;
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
  "MarketStockThemeDirectoryRead": {
    as_of?: string | null;
    by_stock?: Record<string, Array<string>>;
    checked_themes?: number;
    configured_themes?: number;
    directory_date?: string | null;
    source?: "TuShare";
    status: "loading" | "partial" | "ok" | "unconfigured";
    themes?: Record<string, OpenApiSchemas["StockThemeRead"]>;
  };
  "MarketStructureFeatureRead": {
    days: number;
    first: string | null;
    key: string;
    label: string;
    latest: number | null;
    selected_refits: number;
    used_latest: boolean;
  };
  "MarketStructureRead": {
    comparison_dates?: Array<string>;
    industries: OpenApiSchemas["SectorGroupRead"];
    industry_level_two?: OpenApiSchemas["SectorGroupRead"] | null;
    rank_dates: Array<string>;
    reference_returns: Record<string, number | null>;
    status: "loading" | "ok" | "incomplete" | "unconfigured" | "unavailable";
    styles: Array<OpenApiSchemas["MarketStyleRead"]>;
    themes: OpenApiSchemas["SectorGroupRead"];
    trade_date?: string | null;
  };
  "MarketStructureScoreGroupRead": {
    key: string;
    label: string;
    scores: Array<OpenApiSchemas["MarketExpandingScoreRead"]>;
  };
  "MarketStructureStudyRead": {
    as_of: string;
    candidate: string;
    features: Array<OpenApiSchemas["MarketStructureFeatureRead"]>;
    groups: Array<OpenApiSchemas["MarketStructureScoreGroupRead"]>;
    index_only_candidate: string;
    interval: OpenApiSchemas["MarketExpandingDiagnosticRead"];
    latest: Record<string, number>;
    notes: Array<string>;
    refits: number;
    snapshot: Record<string, number | null>;
    status: "improved" | "worse" | "inconclusive";
    stock_days: number;
    stock_history_start: string;
    validation: Array<OpenApiSchemas["MarketExpandingScoreRead"]>;
    yearly: Array<OpenApiSchemas["MarketStructureYearRead"]>;
  };
  "MarketStructureYearRead": {
    days: number;
    rmse_change: number;
    year: number;
  };
  "MarketStudyPhaseRead": {
    first_date: string;
    last_date: string;
    last_label_end: string;
    name: "validation" | "test";
    probability_metrics: Array<OpenApiSchemas["MarketProbabilityScoreRead"]>;
    refits: Array<OpenApiSchemas["MarketRefitRead"]>;
    return_metrics: Array<OpenApiSchemas["MarketPhaseReturnScoreRead"]>;
    samples: number;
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
    ma_patterns?: Array<OpenApiSchemas["MovingAveragePatternRead"]> | null;
    ma_repair: boolean | null;
    moving_averages: Record<string, number | null>;
    regression_r2: Record<string, number | null>;
    slope_regime: string | null;
    slopes: Record<string, number | null>;
  };
  "MarketTrialRead": {
    candidate: OpenApiSchemas["MarketCandidateRead"];
    metric: "rmse" | "brier";
    samples: number;
    score: number;
  };
  "MarketUptrendContextRead": {
    benchmark_return?: number | null;
    excess_return?: number | null;
    gain_since_low?: number | null;
    low_date?: string | null;
  };
  "MarketUptrendEvaluationRead": {
    archived_sessions?: number;
    as_of?: string | null;
    available_sessions?: number;
    breakout?: OpenApiSchemas["MarketBoxBreakoutEvaluationRead"] | null;
    checks?: Array<OpenApiSchemas["UptrendForecastCheck"]>;
    early?: OpenApiSchemas["MarketEarlyUptrendEvaluationRead"] | null;
    forecasts?: Array<OpenApiSchemas["UptrendForecast"]>;
    history_sessions?: number;
    rebound?: OpenApiSchemas["MarketReboundEvaluationRead"] | null;
    recorded?: Array<OpenApiSchemas["UptrendOutcomeSummary"]>;
    replay?: Array<OpenApiSchemas["UptrendOutcomeSummary"]>;
    rule_version: number;
    status: "waiting" | "unconfigured" | "ready";
    window_from?: string | null;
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
  "MarketVolumeForecastRead": {
    closes_at: string;
    estimated_close_volume: number;
    expected_progress: number;
    observed_at: string;
    sampled_dates: Array<string>;
    trade_date: string;
  };
  "MarketVolumeIndustryRead": {
    analyzed_members: number;
    breakout_members: number;
    breakout_ratio: number;
    code: string;
    level?: 1 | 2;
    name: string;
    total_members: number;
    volume_ratio: number;
  };
  "MarketVolumeIndustryScanRead": {
    leader?: OpenApiSchemas["MarketVolumeIndustryRead"] | null;
    market_volume_ratio?: number | null;
    price_history_unavailable?: number;
    qualifying_industries?: Array<OpenApiSchemas["MarketVolumeIndustryRead"]> | null;
    status: "pending" | "below_threshold" | "ready";
  };
  "MarketVolumeStockRead": {
    dividend_yield_ttm?: number | null;
    float_market_cap_cny?: number | null;
    gain_from_high_5d?: number | null;
    gain_from_low_5d?: number | null;
    pe_ttm?: number | null;
    return_5d?: number | null;
    turnover_rate?: number | null;
  };
  "MarketWalkForwardStudyRead": {
    history_end: string;
    history_start: string;
    initial_training_years: number;
    primary_return: "ridge" | "lightgbm";
    search_budget: number;
    selected: Array<OpenApiSchemas["MarketCandidateRead"]>;
    sessions: number;
    test: OpenApiSchemas["MarketStudyPhaseRead"];
    test_boundary: string;
    trials: Array<OpenApiSchemas["MarketTrialRead"]>;
    validation: OpenApiSchemas["MarketStudyPhaseRead"];
    validation_boundary: string;
  };
  "MinuteLocalComparisonRead": {
    agreement: "both_active" | "both_quiet" | "opposed" | null;
    direction: "up" | "down" | "flat" | null;
    relative_amount_5: number | null;
    relative_volume_1: number | null;
    relative_volume_5: number | null;
    typical_return_5: number | null;
    volume_state: "active" | "quiet" | "normal" | null;
  };
  "MinuteMicrostructureRead": {
    efficiency: number | null;
    elevated_minutes: number | null;
    participation: "pulse" | "persistent" | "mixed" | null;
    peak_volume_share: number | null;
    price_path: "directional" | "choppy" | null;
    vwap_location: "above" | "below" | "near_or_crossing" | null;
  };
  "MinuteVolumePricePointRead": {
    complete: boolean;
    direction: "up" | "down" | "flat" | null;
    local_comparison?: OpenApiSchemas["MinuteLocalComparisonRead"] | null;
    microstructure?: OpenApiSchemas["MinuteMicrostructureRead"] | null;
    phase: "opening" | "continuous" | "closing";
    range_high: number | null;
    range_low: number | null;
    relative_amount_5: number | null;
    relative_volume_1: number | null;
    relative_volume_5: number | null;
    return_5: number | null;
    samples_1: number;
    samples_5: number;
    signals: Array<OpenApiSchemas["MinuteVolumePriceSignalRead"]>;
    typical_return_5: number | null;
    volume_percentile_5: number | null;
    volume_percentile_samples_5: number;
    volume_state: "active" | "quiet" | "normal" | null;
    vwap: number | null;
    vwap_deviation: number | null;
  };
  "MinuteVolumePriceRuleRead": {
    code: "range_breakout" | "range_breakdown" | "failed_breakdown" | "failed_breakout" | "vwap_reclaim" | "vwap_loss" | "breakout_retest" | "breakdown_retest";
    confirmation?: string | null;
    label: string;
    rule: string;
  };
  "MinuteVolumePriceRulesRead": {
    basis: string;
    classification: string;
    confirmation: string;
    dual_basis: string;
    local_basis: string;
    microstructure: string;
    retest: string;
    signals: Array<OpenApiSchemas["MinuteVolumePriceRuleRead"]>;
    vwap: string;
  };
  "MinuteVolumePriceSignalRead": {
    code: "range_breakout" | "range_breakdown" | "failed_breakdown" | "failed_breakout" | "vwap_reclaim" | "vwap_loss" | "breakout_retest" | "breakdown_retest";
    confirmation_price: number;
    confirmed_volume_ratio?: number | null;
    direction: "up" | "down";
    invalidation_price: number;
    label: string;
    observed_at: string;
    observed_volume_ratio?: number | null;
    origin_local_volume_ratio_5?: number | null;
    parent_confirmed_at?: string | null;
    parent_observed_at?: string | null;
    pulse_confirmation?: boolean;
    resolved_at: string | null;
    status: "watching" | "confirmed" | "failed" | "expired" | "interrupted";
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
    label: string;
    name: string;
    objective: string;
    parameters: OpenApiSchemas["RidgeParameters"];
    prediction_task_id?: string | null;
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
  "ModelPublicationRead": {
    horizon: number;
    id: string;
    model_versions: Array<string>;
    published_at: string;
    sample_date: string;
    source_versions: Array<string>;
    task: string;
    variant: string;
  };
  "ModelResultReference": {
    artifact_hash: string;
    byte_count: number;
    kind: "diagnostics";
    locator: string;
    manifest_hash: string;
    media_type: "application/json";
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
  "MovingAveragePatternRead": {
    code: "golden_cross" | "death_cross" | "turn_up" | "turn_down" | "flat" | "bullish_alignment" | "bearish_alignment" | "entangled" | "mixed" | "bullish_expansion" | "bearish_expansion" | "convergence" | "price_cross_up" | "price_cross_down" | "support" | "resistance" | "short_repair" | "short_weakening";
    confirmed_on: string | null;
    label: string;
    status: "observing" | "confirmed";
    windows: Array<number>;
  };
  "MovingAveragePatternRuleRead": {
    code: "golden_cross" | "death_cross" | "turn_up" | "turn_down" | "flat" | "bullish_alignment" | "bearish_alignment" | "entangled" | "mixed" | "bullish_expansion" | "bearish_expansion" | "convergence" | "price_cross_up" | "price_cross_down" | "support" | "resistance" | "short_repair" | "short_weakening";
    confirmation_rule: string | null;
    description: string;
    label: string;
    rule: string;
  };
  "NamedHolding-Input": {
    comparable_with_previous?: boolean;
    holder: string;
    industry?: string | null;
    known_at: string;
    price?: number | string | null;
    purpose: "market_stability" | "strategic" | "long_term" | "unknown";
    report_on: string;
    scope: "listed_etf" | "top_shareholders" | "top_float_shareholders";
    source_id: string;
    symbol: string;
    total_units?: number | string | null;
    units: number | string;
    valuation_basis?: "close" | "nav" | null;
  };
  "NamedHolding-Output": {
    comparable_with_previous?: boolean;
    holder: string;
    industry?: string | null;
    known_at: string;
    price?: string | null;
    purpose: "market_stability" | "strategic" | "long_term" | "unknown";
    report_on: string;
    scope: "listed_etf" | "top_shareholders" | "top_float_shareholders";
    source_id: string;
    symbol: string;
    total_units?: string | null;
    units: string;
    valuation_basis?: "close" | "nav" | null;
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
  "OperatingQualityRead": {
    cash_flow_to_profit: string | null;
    gross_margin_change: string | null;
    inventory_growth: string | null;
    receivables_growth: string | null;
    recurring_profit: string | null;
    roic_change: string | null;
  };
  "OpportunityCheck": {
    code: "market_fit" | "certified_edge" | "profit_driver" | "right_confirmation" | "verified_facts" | "historical_risk" | "failure_condition" | "holding_exit" | "execution_feasibility" | "portfolio_human";
    reason: string;
    status: "passed" | "pending" | "blocked";
  };
  "OpportunityCreate": {
    auxiliary?: Array<"A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2">;
    confirmation_rule: string;
    counterargument: string;
    exit_rule: string;
    feedback_sessions: number;
    headline: string;
    holding_sessions: number;
    hypothesis_id: string;
    planned_protection_arm?: string | null;
    primary: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
    project_id: string;
    revenue_source: "enterprise_value_growth" | "information_repricing" | "industry_selection" | "trend_persistence" | "common_factor_recovery" | "idiosyncratic_reversal" | "short_term_behavioral_premium";
    risk_price: number | string;
    symbol: string;
  };
  "OpportunityDisposition": {
    expected_revision: number;
    links: OpenApiSchemas["OpportunityLinks"];
    reason: string;
    target: "observed" | "researching" | "confirming" | "review" | "paper" | "monitoring" | "invalidated" | "closed" | "reviewed";
  };
  "OpportunityEdgeRead": {
    effective_samples: number;
    health: "insufficient" | "normal" | "watch" | "pause" | "review" | null;
    net_expectancy: number | null;
    sample_count: number;
    study_id: string;
    tail_loss: number | null;
    title: string;
  };
  "OpportunityEvent": {
    checks: Array<OpenApiSchemas["OpportunityCheck"]>;
    edge?: OpenApiSchemas["OpportunityEdgeRead"] | null;
    links: OpenApiSchemas["OpportunityLinks"];
    market: OpenApiSchemas["DailyMarket"];
    paper_result?: OpenApiSchemas["OpportunityPaperResult"] | null;
    previous: "observed" | "researching" | "confirming" | "review" | "paper" | "monitoring" | "invalidated" | "closed" | "reviewed" | null;
    proofs?: Array<OpenApiSchemas["OpportunityProof"]>;
    reason: string;
    recorded_at: string;
    revision: number;
    target: "observed" | "researching" | "confirming" | "review" | "paper" | "monitoring" | "invalidated" | "closed" | "reviewed";
  };
  "OpportunityHoldingLink": {
    case_id: string;
    protection_arm?: string | null;
    protection_id?: string | null;
    study_id: string;
  };
  "OpportunityLinks": {
    attribution_conclusion_id?: string | null;
    attribution_evidence_id?: string | null;
    confirmation_id?: string | null;
    edge_study_id?: string | null;
    execution_id?: string | null;
    facts?: Array<string>;
    holding?: OpenApiSchemas["OpportunityHoldingLink"] | null;
    human_risk_conclusion_id?: string | null;
    return_conclusion_id?: string | null;
    risk?: OpenApiSchemas["OpportunityRiskLink"] | null;
    strategy_version_id?: string | null;
  };
  "OpportunityOriginal": {
    auxiliary?: Array<"A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2">;
    confirmation_rule: string;
    counterargument: string;
    exit_rule: string;
    falsification: string;
    feedback_sessions: number;
    headline: string;
    holding_sessions: number;
    hypothesis_id: string;
    hypothesis_title: string;
    hypothesis_version: number;
    instrument_id: string;
    instrument_name: string;
    observed_at: string;
    observed_market: OpenApiSchemas["DailyMarket"];
    planned_protection_arm?: string | null;
    predecessor_id?: string | null;
    primary: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
    project_id: string;
    revenue_source: "enterprise_value_growth" | "information_repricing" | "industry_selection" | "trend_persistence" | "common_factor_recovery" | "idiosyncratic_reversal" | "short_term_behavioral_premium";
    risk_price: string;
    symbol: string;
    thesis: string;
  };
  "OpportunityPage": {
    items: Array<OpenApiSchemas["OpportunitySummary"]>;
    next_cursor: string | null;
  };
  "OpportunityPaperResult": {
    entry_identity?: string | null;
    exited_at?: string | null;
    feedback?: OpenApiSchemas["HoldingFeedbackRead"] | null;
    filled_at?: string | null;
    net_return?: string | null;
    quantity?: number | null;
    remaining?: number | null;
    status: "entry" | "closed" | "unavailable";
  };
  "OpportunityProof": {
    category: "fact" | "inference" | "opinion" | "question";
    direction: "support" | "oppose";
    id: string;
    known_at: string;
    source_state: "unverified" | "available" | "unavailable" | "withdrawn";
    statement: string;
    title: string;
  };
  "OpportunityRead": {
    can_manage: boolean;
    checks: Array<OpenApiSchemas["OpportunityCheck"]>;
    edge?: OpenApiSchemas["OpportunityEdgeRead"] | null;
    headline: string;
    history: Array<OpenApiSchemas["OpportunityEvent"]>;
    holds_paper_slot: boolean;
    id: string;
    links: OpenApiSchemas["OpportunityLinks"];
    next_before: number | null;
    original: OpenApiSchemas["OpportunityOriginal"];
    paper_allowed: boolean;
    paper_result?: OpenApiSchemas["OpportunityPaperResult"] | null;
    primary: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
    project_id: string;
    proofs?: Array<OpenApiSchemas["OpportunityProof"]>;
    qualified_for_research: boolean;
    revision: number;
    state: "observed" | "researching" | "confirming" | "review" | "paper" | "monitoring" | "invalidated" | "closed" | "reviewed";
    symbol: string;
    transitions: Array<"observed" | "researching" | "confirming" | "review" | "paper" | "monitoring" | "invalidated" | "closed" | "reviewed">;
    updated_at: string;
  };
  "OpportunityRiskLink": {
    account_id: string;
    assessment_id: string;
    portfolio_id: string;
  };
  "OpportunitySummary": {
    headline: string;
    holds_paper_slot: boolean;
    id: string;
    primary: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
    project_id: string;
    revision: number;
    state: "observed" | "researching" | "confirming" | "review" | "paper" | "monitoring" | "invalidated" | "closed" | "reviewed";
    symbol: string;
    updated_at: string;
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
    opportunity?: OpenApiSchemas["FrozenOpportunity"] | null;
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
  "ParadigmUseRead": {
    paradigm: "time_series" | "cross_section";
    role: "primary" | "important" | "supporting";
  };
  "PeerBoardRead": {
    eligible_members?: number | null;
    industry_name?: string | null;
    industry_symbol?: string | null;
    member_count?: number | null;
    momentum?: OpenApiSchemas["PeerRankRead"] | null;
    required_sessions?: number;
    reversal?: OpenApiSchemas["PeerRankRead"] | null;
    status: "ok" | "partial" | "empty" | "unconfigured" | "permission" | "unavailable";
    trade_date?: string | null;
    verified_sessions?: number;
  };
  "PeerRankRead": {
    rank: number;
    sample_size: number;
    score: number;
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
    cash_adjustment?: string;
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
    cash_adjustment?: string | null;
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
  "Plan": {
    cap?: number;
    capital: number;
    confirmations?: number;
    end: string;
    financing?: boolean;
    gross_limit?: number;
    industry_cap?: number;
    name: string;
    portfolio_industry?: number;
    portfolio_stock?: number;
    start: string;
    trend?: boolean;
    weights: Record<string, number>;
  };
  "PolicyCapitalBasket": {
    index: string;
    style: string;
    symbols: Array<string>;
  };
  "PolicyCapitalCatalog": {
    baskets: Array<OpenApiSchemas["PolicyCapitalBasket"]>;
    entities: Array<OpenApiSchemas["Entity"]>;
    example?: OpenApiSchemas["PolicyCapitalInput-Output"] | null;
    example_report?: OpenApiSchemas["PolicyCapitalReport"] | null;
    import_enabled?: boolean;
  };
  "PolicyCapitalDetail": {
    packet: OpenApiSchemas["PolicyCapitalInput-Output"];
    report: OpenApiSchemas["PolicyCapitalReport"];
    snapshot: OpenApiSchemas["PolicyCapitalSaved"];
  };
  "PolicyCapitalEtfFeed": {
    checked_at?: string | null;
    expected_session?: string | null;
    items?: Array<OpenApiSchemas["EtfShareObservation"]>;
    latest_observation?: string | null;
    status: "ok" | "partial" | "empty" | "unconfigured" | "permission" | "unavailable";
    symbol: string;
  };
  "PolicyCapitalInput-Input": {
    as_of: string;
    benchmark_symbol?: string;
    calendar: Array<string>;
    caps?: Array<OpenApiSchemas["HoldingCap-Input"]>;
    cohort_start?: string | null;
    daily?: Array<OpenApiSchemas["DailyFund-Input"]>;
    day: string;
    events?: Array<OpenApiSchemas["PolicyEvent"]>;
    funds?: Array<OpenApiSchemas["Fund"]>;
    holdings?: Array<OpenApiSchemas["NamedHolding-Input"]>;
    intraday?: Array<OpenApiSchemas["IntradayFund-Input"]>;
    market?: Array<OpenApiSchemas["Market"]>;
    minute?: string;
    mode: "intraday" | "after_close";
    round_trip_bps?: number;
    sources?: Array<OpenApiSchemas["Source"]>;
    title: string;
  };
  "PolicyCapitalInput-Output": {
    as_of: string;
    benchmark_symbol?: string;
    calendar: Array<string>;
    caps?: Array<OpenApiSchemas["HoldingCap-Output"]>;
    cohort_start?: string | null;
    daily?: Array<OpenApiSchemas["DailyFund-Output"]>;
    day: string;
    events?: Array<OpenApiSchemas["PolicyEvent"]>;
    funds?: Array<OpenApiSchemas["Fund"]>;
    holdings?: Array<OpenApiSchemas["NamedHolding-Output"]>;
    intraday?: Array<OpenApiSchemas["IntradayFund-Output"]>;
    market?: Array<OpenApiSchemas["Market"]>;
    minute?: string;
    mode: "intraday" | "after_close";
    round_trip_bps?: number;
    sources?: Array<OpenApiSchemas["Source"]>;
    title: string;
  };
  "PolicyCapitalNoticesFeed": {
    checked_at?: string | null;
    items?: Array<OpenApiSchemas["CsrcPolicyNotice"]>;
    next_page?: number | null;
    scanned_from?: string | null;
    scanned_to?: string | null;
    status: "ok" | "partial" | "empty" | "unconfigured" | "permission" | "unavailable";
  };
  "PolicyCapitalPage": {
    items: Array<OpenApiSchemas["PolicyCapitalSaved"]>;
    next_cursor: string | null;
  };
  "PolicyCapitalReport": {
    anomalies: Array<OpenApiSchemas["Anomaly"]>;
    as_of: string;
    benchmark_symbol: string;
    bounds: Array<OpenApiSchemas["HoldingBound"]>;
    context: OpenApiSchemas["MarketContext"];
    day: string;
    events: Array<OpenApiSchemas["PolicyEvent"]>;
    evidence_states: Array<string>;
    exposures: Array<OpenApiSchemas["HoldingExposure"]>;
    factors: Array<OpenApiSchemas["ScoreFactor"]>;
    flow_history: Array<OpenApiSchemas["FlowDay"]>;
    flows: Array<OpenApiSchemas["Flow"]>;
    funds: Array<OpenApiSchemas["Fund"]>;
    groups: Array<OpenApiSchemas["FlowGroup"]>;
    holdings: Array<OpenApiSchemas["HoldingRead"]>;
    mode: "intraday" | "after_close";
    round_trip_bps: number;
    score: number | null;
    sources: Array<OpenApiSchemas["Source"]>;
    state: string;
    study: Array<OpenApiSchemas["StudyCell"]>;
    study_signal_days: Record<string, Array<string>>;
    total: OpenApiSchemas["FlowGroup"] | null;
    version: string;
  };
  "PolicyCapitalSaved": {
    as_of: string;
    created_at: string;
    fingerprint: string;
    id: string;
    mode: "intraday" | "after_close";
    model_version: string;
    score: number | null;
    state: string;
    title: string;
  };
  "PolicyCapitalStockFeed": {
    checked_at?: string | null;
    excluded_rows?: number;
    items?: Array<OpenApiSchemas["DisclosedStockPosition"]>;
    latest_report_on?: string | null;
    status: "ok" | "partial" | "empty" | "unconfigured" | "permission" | "unavailable";
    symbol: string;
  };
  "PolicyEvent": {
    entity_id?: string | null;
    id: string;
    kind: "support_policy" | "intention" | "confirmed_increase" | "confirmed_reduction";
    known_at: string;
    occurred_at: string;
    source_id: string;
    symbol?: string | null;
    title: string;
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
    items: Array<OpenApiSchemas["PortfolioRiskListEntry"]>;
    next_cursor?: string | null;
  };
  "PortfolioRiskListEntry": {
    created_at: string;
    history_exposures?: Array<OpenApiSchemas["RiskExposure"]> | null;
    history_metrics?: OpenApiSchemas["PortfolioRiskNative"] | null;
    id: string;
    valuation_id: string;
    valued_at: string;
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
  "PortfolioSessionInput": {
    allocations: Record<string, number>;
    cash_weight: number;
    contributions: Record<string, number>;
    day: string;
    known_at: string;
    net_return: number;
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
  "PredictionFamilyRead": {
    code: "M" | "G" | "F" | "S" | "O" | "R";
    name: string;
    tasks: Array<OpenApiSchemas["PredictionTaskRead"]>;
  };
  "PredictionReviewCreate": {
    max_positions: number;
    round_trip_cost_bps: number;
    run_ids: Array<string>;
    sample_date: string;
  };
  "PredictionReviewRead": {
    cash_weight: number;
    dataset_id: string;
    horizon: number;
    portfolio_member_high: number;
    portfolio_member_low: number;
    portfolio_net_return: number;
    portfolio_scenarios: Array<number>;
    prediction_hashes: Array<string>;
    result_hash: string;
    round_trip_cost_bps: number;
    rows: Array<OpenApiSchemas["SecurityForecastReviewRead"]>;
    sample_date: string;
    simulated_weights: Array<OpenApiSchemas["SimulatedForecastWeightRead"]>;
  };
  "PredictionTaskRead": {
    code: string;
    factor_categories: Array<string>;
    horizons: Array<number>;
    labels: Array<string>;
    name: string;
    paradigms: Array<OpenApiSchemas["ParadigmUseRead"]>;
    preparation: string;
    priority: "P0" | "P1" | "P2";
    research_level: 1 | 2 | 3 | 4 | 5;
    scope: "market" | "industry" | "theme" | "style" | "stock" | "etf" | "security";
    stage: "baseline" | "research" | "forecast";
    target: string;
    task_id: string;
  };
  "PreviewPointRead": {
    active_line: number | null;
    close: number;
    first_trigger: boolean;
    next_line: number | null;
    session: number;
  };
  "PriceLevelEventRead": {
    breakout_on: string | null;
    buffer: number;
    code: "breakout" | "breakdown" | "retest" | "throwback";
    confirmed_on: string | null;
    level: OpenApiSchemas["PriceLevelRead"];
    status: "observing" | "confirmed";
  };
  "PriceLevelRead": {
    kind: "swing_high" | "swing_low";
    known_on: string;
    origin_on: string;
    price: number;
    role_changed_on?: string | null;
  };
  "PricePhaseEventRead": {
    code: "base" | "shakeout" | "advance" | "distribution";
    confirmation_price: number;
    evidence: Array<OpenApiSchemas["PricePhaseEvidenceRead"]>;
    invalidation_price: number;
    label: string;
    origin_on: string;
    resolved_on: string | null;
    short_label: string;
    status: "observing" | "confirmed" | "failed" | "expired" | "interrupted";
  };
  "PricePhaseEvidenceRead": {
    label: string;
    unit: "percent" | "atr" | "ratio" | "count" | "price";
    value: number;
  };
  "PricePhasePointRead": {
    active: OpenApiSchemas["PricePhaseEventRead"] | null;
    events: Array<OpenApiSchemas["PricePhaseEventRead"]>;
    state: "insufficient" | "unclassified" | "active" | "conflict";
  };
  "PricePhaseRuleRead": {
    code: "base" | "shakeout" | "advance" | "distribution";
    confirmation: string;
    holding_limit: number;
    label: string;
    setup: string;
    short_label: string;
  };
  "PriceStructurePointRead": {
    bias: Record<string, number | null>;
    bullish_midpoint: OpenApiSchemas["CandleMidpointRead"] | null;
    events: Array<OpenApiSchemas["PriceLevelEventRead"]>;
    midpoint: OpenApiSchemas["CandleMidpointRead"] | null;
    previous_high: OpenApiSchemas["PriceLevelRead"] | null;
    previous_low: OpenApiSchemas["PriceLevelRead"] | null;
    resistance: OpenApiSchemas["PriceLevelRead"] | null;
    support: OpenApiSchemas["PriceLevelRead"] | null;
  };
  "PriceStructureRuleRead": {
    code: string;
    description: string;
    label: string;
    rule: string;
  };
  "ProfitMeasuresRead": {
    current_gain: number;
    giveback: number | null;
    peak_gain: number;
    price_drawdown: number;
    retained: number | null;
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
  "ProtectedCaseRead": {
    case_id: string;
    outcomes: Array<OpenApiSchemas["ExitOutcomeRead"]>;
    peak_complete: boolean;
    risk_distance: string;
    symbol: string;
    trace: Array<OpenApiSchemas["ProtectionDayRead"]>;
  };
  "ProtectionBarInput-Input": {
    close: number | string;
    corporate_action?: boolean;
    day: string;
    high: number | string;
    known_at: string;
    low: number | string;
    source_version: string;
    symbol: string;
  };
  "ProtectionBarInput-Output": {
    close: string;
    corporate_action?: boolean;
    day: string;
    high: string;
    known_at: string;
    low: string;
    source_version: string;
    symbol: string;
  };
  "ProtectionCreate": {
    objective: string;
    policy: OpenApiSchemas["ProtectionPolicy"];
    title: string;
  };
  "ProtectionDayRead": {
    atr: number | null;
    close: number | null;
    close_r: number | null;
    day: string;
    dims: Record<string, "positive" | "weak" | "broken" | "unknown">;
    edge: Array<string>;
    evidence_id?: string | null;
    giveback: number | null;
    lines: Array<OpenApiSchemas["TrailRead"]>;
    peak: number | null;
    price_continuous: boolean;
    price_drawdown: number | null;
    state: "H0" | "H1" | "H2" | "H3" | "H4";
    survival: Array<string>;
    trend: Array<string>;
    trend_streak: number;
  };
  "ProtectionDetail": {
    created_at: string;
    evaluated_at: string | null;
    evidence_id: string | null;
    fingerprint: string | null;
    holding_id: string;
    id: string;
    objective: string;
    origin: "project_evidence" | "synthetic" | null;
    policy: OpenApiSchemas["ProtectionPolicy"];
    reentries: Array<OpenApiSchemas["ReentryRead"]>;
    report: OpenApiSchemas["ProtectionReportRead"] | null;
    source_available: boolean | null;
    title: string;
  };
  "ProtectionEquityRead": {
    day: string;
    equity: number | null;
  };
  "ProtectionEvidenceInput": {
    case_id: string;
    day: string;
    dimensions?: Record<string, "positive" | "weak" | "broken" | "unknown">;
    evidence_id: string;
    hard_risks?: Array<"operating" | "liquidity" | "systemic" | "portfolio">;
    known_at: string;
    premises?: "positive" | "weak" | "broken" | "unknown";
  };
  "ProtectionPage": {
    items: Array<OpenApiSchemas["ProtectionStudyRead"]>;
    next_cursor: string | null;
  };
  "ProtectionPolicy": {
    atr_period: number;
    edge_dimensions: Array<"midterm" | "structure" | "relative" | "breadth" | "fundamental" | "feedback">;
    horizon: number;
    recovery_sessions: number;
    risk_limit_r: number;
    time_edge: "none" | "price" | "residual";
    trails: Array<OpenApiSchemas["TrailInput"]>;
    trend_dimensions: Array<"midterm" | "structure" | "relative" | "breadth" | "fundamental" | "feedback">;
    trend_minimum: number;
    trend_sessions: number;
  };
  "ProtectionPortfolioRead": {
    covered_sessions: number;
    drawdown: number | null;
    equity: Array<OpenApiSchemas["ProtectionEquityRead"]>;
    net_return: number | null;
    sessions: number;
    tail_loss: number | null;
  };
  "ProtectionPreset": {
    objective: string;
    policy: OpenApiSchemas["ProtectionPolicy"];
  };
  "ProtectionPreviewRead": {
    profit: OpenApiSchemas["ProfitMeasuresRead"];
    simulation: Array<OpenApiSchemas["PreviewPointRead"]>;
  };
  "ProtectionPreviewRequest": {
    entry?: number;
    peak?: number;
    price?: number;
    trail: OpenApiSchemas["TrailInput"];
  };
  "ProtectionReplay-Input": {
    as_of: string;
    bars: Array<OpenApiSchemas["ProtectionBarInput-Input"]>;
    evidence_id: string;
    origin: "synthetic" | "project_evidence";
    signals?: Array<OpenApiSchemas["ProtectionEvidenceInput"]>;
  };
  "ProtectionReplay-Output": {
    as_of: string;
    bars: Array<OpenApiSchemas["ProtectionBarInput-Output"]>;
    evidence_id: string;
    origin: "synthetic" | "project_evidence";
    signals?: Array<OpenApiSchemas["ProtectionEvidenceInput"]>;
  };
  "ProtectionReportRead": {
    candidate_count: number;
    cases: Array<OpenApiSchemas["ProtectedCaseRead"]>;
    comparisons: Array<OpenApiSchemas["ExitComparisonRead"]>;
    entered: number;
    version: string;
  };
  "ProtectionStudyRead": {
    created_at: string;
    evaluated_at: string | null;
    evidence_id: string | null;
    holding_id: string;
    id: string;
    objective: string;
    origin: "project_evidence" | "synthetic" | null;
    policy: OpenApiSchemas["ProtectionPolicy"];
    title: string;
  };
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
  "QuarterlyEPSRead": {
    actual_eps: string | null;
    period: string;
    published_on: string;
    sue: string | null;
    sue_samples: number;
  };
  "QueueSpecRead": {
    name: string;
    priority: number;
    scheduled_at: string;
  };
  "RankedReturnForecastRead": {
    entity_id: string;
    excess_rank: number;
    expected_excess_return: number;
    expected_return: number;
    rank: number;
  };
  "RealMarketOption": {
    asset_id: string;
    end: string;
    label: string;
    reference_id: string;
    start: string;
  };
  "RealMarketSource": {
    asset_id: string;
    calendar: string;
    dataset_id: string;
    end: string;
    execution: string;
    prices: string;
    start: string;
    trading: string;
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
  "ReboundEvidence": {
    age: number;
    close_to_ma10: number;
    close_to_ma20: number;
    followthrough_return?: number | null;
    invalidation_price?: number | null;
    low_price: number | null;
    low_sessions_ago: number;
    ma5_crossed_ma10: boolean;
    ma5_crossed_ma20: boolean;
    minimum_followthrough?: number | null;
    minimum_recovery: number;
    previous_return: number;
    recovery: number;
    stage: "observation" | "confirmed";
    trigger_price: number | null;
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
  "RecoveryAssessmentRead": {
    as_of: string;
    engine_version: string;
    episodes: Array<OpenApiSchemas["RecoveryEpisodeRead"]>;
    feedback_windows: Array<number>;
    holding_windows: Array<number>;
    index: string;
    instruments: Array<OpenApiSchemas["RecoveryInstrumentInput"]>;
    latest: OpenApiSchemas["RecoveryMeasurementRead"];
    name: string;
    observations: Array<OpenApiSchemas["RecoveryMeasurementRead"]>;
    repair_controls: Array<OpenApiSchemas["RecoverySignalRead"]>;
    scope: "D1" | "D2";
  };
  "RecoveryBarInput": {
    close: number | null;
    counts?: OpenApiSchemas["RecoveryCountsRead"] | null;
    day: string;
    etfs?: Array<OpenApiSchemas["RecoveryProductInput"]>;
    high: number | null;
    known_at: string;
    limit_down_ratio?: number | null;
    local_veto?: boolean | null;
    low: number | null;
    market?: OpenApiSchemas["RecoveryMarketInput"] | null;
    open?: number | null;
    review_passed?: boolean | null;
    systemic_veto?: boolean | null;
  };
  "RecoveryComparisonRead": {
    average_index_net_excess?: number | null;
    average_net_difference: number | null;
    average_net_return: number | null;
    cash: number;
    downside_quantile?: number | null;
    episodes: number;
    exited: number;
    fees: number;
    horizon: number;
    median_net_return?: number | null;
    paired_episodes: number;
    positive: number;
    reference_variant: string | null;
    unresolved: number;
    variant: string;
  };
  "RecoveryConfirmationEvidenceRead": {
    breadth_before: number | null;
    breadth_required: number | null;
    breadth_threshold: number;
    breakout_gap: number | null;
    conditions_met?: boolean | null;
    etf_symbol?: string | null;
    event_low?: number | null;
    event_origin?: string | null;
    event_peak?: number | null;
    geometry?: OpenApiSchemas["RecoveryGeometryRead"] | null;
    minimum_space_ratio: number;
    next_open?: string | null;
  };
  "RecoveryConstituentsInput": {
    closes: Record<string, unknown>;
    day: string;
    known_at: string;
    members: Array<string>;
  };
  "RecoveryCountsRead": {
    above_ma20: number;
    advance_eligible: number;
    advancing: number;
    breadth_eligible: number;
    low_eligible: number;
    members: number;
    new_low20: number;
  };
  "RecoveryDiagnosticsRead": {
    atr14: number | null;
    confirmation?: OpenApiSchemas["RecoveryConfirmationEvidenceRead"] | null;
    exhaustion?: OpenApiSchemas["RecoveryExhaustionEvidenceRead"] | null;
    frozen_residual3?: number | null;
    high?: number | null;
    lower_percentile: number | null;
    ma5: number | null;
    market_breadth_change5: number | null;
    market_no_new_low: boolean | null;
    new_low_mean3: number | null;
    open?: number | null;
    oversold?: OpenApiSchemas["RecoveryOversoldEvidenceRead"] | null;
    prior_new_low_mean3_max: number | null;
    residual10: number | null;
    residual_percentile: number | null;
    return10: number | null;
    return10_percentile: number | null;
    rolling_peak: number | null;
    sessions_without_new_low?: number | null;
    signed_drawdown60: number | null;
    space_ratio?: number | null;
    z10: number | null;
  };
  "RecoveryEnvironmentRuleRead": {
    code: "bull_trend" | "bull_pullback" | "range_panic" | "bear_acceleration" | "bear_rebound" | "isolated_selloff" | "permanent_impairment" | "liquidity_crisis" | "unclassified";
    d1: "priority" | "selective" | "observe" | "inactive" | "rotation" | "blocked" | "inapplicable";
    d2: "priority" | "selective" | "observe" | "inactive" | "rotation" | "blocked" | "inapplicable";
    evidence: string;
    label: string;
  };
  "RecoveryEpisodeRead": {
    confirmation_on: string | null;
    continuation_on: string | null;
    exhaustion_on: string | null;
    failure_on: string | null;
    failure_reasons: Array<string>;
    feedback: Array<OpenApiSchemas["RecoveryFeedbackRead"]>;
    origin: string;
    phase: "PH0" | "PH1" | "PH2" | "PH3";
    repair_low: number | null;
    residual3?: number | null;
    residual_alpha?: number | null;
    residual_beta?: number | null;
    signals: Array<OpenApiSchemas["RecoverySignalRead"]>;
    state: "observing" | "confirmed" | "continued" | "failed" | "expired" | "completed";
    timeline?: Array<OpenApiSchemas["RecoveryPhasePointRead"]>;
    unavailable_variants: Array<string>;
  };
  "RecoveryExecutionRequest": {
    expected_version: number;
  };
  "RecoveryExhaustionEvidenceRead": {
    amplitude: number | null;
    conditions_met?: boolean | null;
    decline_met: boolean | null;
    decline_ratio: number | null;
    decline_threshold: number;
    declining_amount_share: number | null;
    down_day_amount: number | null;
    event_low?: number | null;
    event_origin?: string | null;
    event_session?: number | null;
    event_valid?: boolean;
    mean_ceiling: number | null;
    minimum_stable_sessions: number;
    observation_limit: number;
    stable_met?: boolean | null;
  };
  "RecoveryFeedbackRead": {
    breadth_change: number | null;
    continued: boolean | null;
    day: string | null;
    horizon: number;
    index_return: number | null;
    new_low_change: number | null;
  };
  "RecoveryFillRead": {
    bought: number;
    buy_on: string | null;
    entry_price?: number | null;
    exit_reason?: string | null;
    exit_signal_on?: string | null;
    feedback_on?: string | null;
    feedback_passed?: boolean | null;
    fees: number;
    horizon: number;
    index_mae_r?: number | null;
    index_mfe_r?: number | null;
    index_net_excess?: number | null;
    issue_counts: Record<string, number>;
    net_return: number | null;
    planned_exit_on: string | null;
    protection_line?: number | null;
    protection_path?: Array<OpenApiSchemas["RecoveryProtectionPointRead"]>;
    remaining: number;
    sold: number;
    sold_on: string | null;
    status: string;
  };
  "RecoveryGeometryRead": {
    atr14: number;
    etf_maximum_entry: number | null;
    etf_stop: number | null;
    index_per_etf: number | null;
    low: number;
    maximum_entry: number;
    peak: number;
    reward_risk: number | null;
    stop: number;
    target: number;
  };
  "RecoveryInstrumentInput": {
    delisted_on?: string | null;
    index: string;
    kind: "broad_equity" | "sector_equity" | "other";
    known_at: string;
    listed_on: string;
    name: string;
    priority?: number;
    symbol: string;
    tracking_from: string;
    tracking_until?: string | null;
  };
  "RecoveryMarketContextRead": {
    industries: Array<OpenApiSchemas["IndustryRecoveryContextRead"]>;
    market: OpenApiSchemas["RecoveryScenarioRead"];
    market_date: string | null;
    market_regime: "M0" | "M1" | "M2" | "M3" | "M4" | "M5" | "M6" | null;
    market_status: "loading" | "ok" | "incomplete" | "unconfigured" | "unavailable";
    matrix: Array<OpenApiSchemas["RecoveryEnvironmentRuleRead"]>;
  };
  "RecoveryMarketInput": {
    breadth20?: number | null;
    close?: number | null;
    coverage?: number | null;
  };
  "RecoveryMeasurementRead": {
    advance_ratio: number | null;
    breadth20: number | null;
    breadth_change5: number | null;
    close: number | null;
    cutoff: string;
    day: string;
    diagnostics?: OpenApiSchemas["RecoveryDiagnosticsRead"] | null;
    drawdown60: number | null;
    gates: Record<string, boolean | null>;
    index_return: number | null;
    limit_down_change5: number | null;
    limit_down_ratio: number | null;
    local_veto: boolean | null;
    low: number | null;
    new_low20: number | null;
    new_low_change5: number | null;
    percentile: number | null;
    previous_high5: number | null;
    review_passed: boolean | null;
    samples: OpenApiSchemas["RecoveryCountsRead"] | null;
    slope60: number | null;
    systemic_veto: boolean | null;
  };
  "RecoveryMonitorRead": {
    coverage: "all_a" | "industry_members" | "index_snapshots" | "index_members_pending";
    membership_as_of?: string | null;
    name: string;
    price_sessions?: number;
    result?: OpenApiSchemas["RecoveryAssessmentRead"] | null;
    status: "ok" | "partial" | "unconfigured" | "unavailable";
    symbol: string;
    target_date?: string | null;
  };
  "RecoveryOutcomeRead": {
    market_cohort?: "rising" | "falling" | "range" | "unknown";
    origin: string;
    outcomes: Array<OpenApiSchemas["RecoveryFillRead"]>;
    signal: OpenApiSchemas["RecoverySignalRead"] | null;
    variant: string;
  };
  "RecoveryOversoldEvidenceRead": {
    breadth_limit: number;
    breadth_met: boolean | null;
    drawdown_band: "extreme" | "oversold" | "moderate" | "normal" | null;
    drawdown_limit: number;
    drawdown_met: boolean | null;
    drawdown_samples: number;
    history_sessions: number;
    residual_limit: number | null;
    residual_met: boolean | null;
    return_limit: number;
    return_met: boolean | null;
    return_samples: number;
    z10_band: "extreme" | "significant" | "ordinary" | "below_threshold" | null;
  };
  "RecoveryPhasePointRead": {
    day: string;
    phase: "PH0" | "PH1" | "PH2" | "PH3" | "FAIL" | "END";
    reason: string;
  };
  "RecoveryPlan": {
    evidence_id: string;
    policy?: OpenApiSchemas["RecoveryPolicyInput"];
    snapshot: OpenApiSchemas["RecoverySnapshotInput"];
  };
  "RecoveryPolicyInput": {
    advance_floor?: number | null;
    breadth_improvement?: number | null;
    confirmation_window?: number | null;
    drawdown_percentile?: number | null;
    failure_breadth?: number | null;
    minimum_coverage?: number | null;
    minimum_etf_amount20?: number | null;
    minimum_reward_risk?: number | null;
    percentile_sessions?: number | null;
    profile?: "legacy" | "d_core" | "d_state";
    reset_sessions?: number | null;
  };
  "RecoveryProductInput": {
    amount20?: number | null;
    close: number;
    quality_passed?: boolean | null;
    symbol: string;
    tradable: boolean;
  };
  "RecoveryProtectionPointRead": {
    day: string;
    line: number;
  };
  "RecoveryRadar": {
    items: Array<OpenApiSchemas["RecoveryRadarItem"]>;
    truncated: boolean;
  };
  "RecoveryRadarItem": {
    project_id: string;
    review: OpenApiSchemas["RecoveryReview"];
    version_id: string;
  };
  "RecoveryReplayInput": {
    as_of: string;
    bars?: Array<OpenApiSchemas["RecoveryBarInput"]>;
    constituents?: Array<OpenApiSchemas["RecoveryConstituentsInput"]>;
    conversions: Array<OpenApiSchemas["RotationConversionInput"]>;
    cost?: OpenApiSchemas["RotationReplayCostInput"];
    dividends: Array<OpenApiSchemas["RotationCashEventInput"]>;
    evidence_id: string;
    followup_sessions?: Array<string>;
    quotes: Array<OpenApiSchemas["RotationQuoteInput"]>;
    rules: Array<OpenApiSchemas["RotationTradingRuleInput"]>;
  };
  "RecoveryReplayRead": {
    as_of: string;
    comparisons: Array<OpenApiSchemas["RecoveryComparisonRead"]>;
    environment_comparisons?: Record<string, Array<OpenApiSchemas["RecoveryComparisonRead"]>>;
    index: string;
    initial_cash: number;
    input_fingerprint: string;
    outcomes: Array<OpenApiSchemas["RecoveryOutcomeRead"]>;
    scope: "D1" | "D2";
    updated: OpenApiSchemas["RecoveryAssessmentRead"];
  };
  "RecoveryReview": {
    breadth_change5?: number | null;
    confirmed_count: number;
    engine_version?: string | null;
    evidence_id: string;
    index: string;
    name: string;
    observed_on: string;
    phase: "PH0" | "PH1" | "PH2" | "PH3" | null;
    residual3?: number | null;
    reward_risk?: number | null;
    scope: "D1" | "D2";
    signed_drawdown60?: number | null;
    state: "cash" | "observe" | "research" | "source_unavailable";
  };
  "RecoveryScenarioRead": {
    d1: "priority" | "selective" | "observe" | "inactive" | "rotation" | "blocked" | "inapplicable";
    d2: "priority" | "selective" | "observe" | "inactive" | "rotation" | "blocked" | "inapplicable";
    reason: string;
    scenario: "bull_trend" | "bull_pullback" | "range_panic" | "bear_acceleration" | "bear_rebound" | "isolated_selloff" | "permanent_impairment" | "liquidity_crisis" | "unclassified";
  };
  "RecoverySignalRead": {
    earliest_open: string | null;
    formed_at: string;
    geometry?: OpenApiSchemas["RecoveryGeometryRead"] | null;
    symbol: string | null;
    variant: string;
  };
  "RecoverySnapshotInput": {
    as_of: string;
    bars: Array<OpenApiSchemas["RecoveryBarInput"]>;
    calendar: Array<string>;
    constituents?: Array<OpenApiSchemas["RecoveryConstituentsInput"]>;
    index: string;
    name: string;
    observed_on: string;
    products: Array<OpenApiSchemas["RecoveryInstrumentInput"]>;
    scope: "D1" | "D2";
  };
  "RecoveryStudyDetail": {
    plan: OpenApiSchemas["RecoveryPlan"];
    result: OpenApiSchemas["RecoveryAssessmentRead"];
    review: OpenApiSchemas["RecoveryReview"];
  };
  "ReentryCreate": {
    arm: string;
    case_id: string;
    evidence_id: string;
    new_case_id: string;
    new_study_id: string;
    pattern: "breakout" | "pullback";
    rationale: string;
  };
  "ReentryRead": {
    arm: string;
    case_id: string;
    confirmed_at: string;
    created_at: string;
    evidence_id: string;
    fee: string | null;
    fill_qty: number;
    filled_at: string | null;
    id: string;
    new_case_id: string;
    new_hypothesis_id: string;
    new_study_id: string;
    old_exit_at: string;
    pattern: "breakout" | "pullback";
    price_difference_cost: string | null;
    rationale: string;
    source_available: boolean;
    total_entry_cost: string | null;
  };
  "RefreshRequest": {
    refresh_token: string;
  };
  "RegimeDimensionsRead": {
    breadth: "wide" | "moderate" | "narrow" | "unknown";
    direction: "up" | "down" | "flat" | "mixed" | "unknown";
    dispersion: "high" | "low" | "unknown";
    persistence: "persistent" | "fast" | "mixed" | "unknown";
    repair: "repairing" | "exhaustion" | "drawdown" | "no_deep_drawdown" | "unknown";
    risk: "low" | "normal" | "high" | "veto" | "unknown";
  };
  "RegimeIndicatorReadings": {
    participation: "broad_up" | "broad_down" | "narrow_up" | "resilient_down" | "mixed" | "unknown";
    repair: "repair" | "easing" | "deteriorating" | "mixed" | "unknown";
    return_structure: "offsetting" | "overnight" | "intraday" | "balanced" | "unknown";
    stress: "both" | "volatility" | "drawdown" | "none" | "unknown";
    trend20: "steady_up" | "uneven_up" | "flat" | "steady_down" | "uneven_down" | "unknown";
    trend60: "steady_up" | "uneven_up" | "flat" | "steady_down" | "uneven_down" | "unknown";
  };
  "RegimeMeasurementsRead": {
    advance_eligible?: number | null;
    advance_ratio: number | null;
    benchmark_close_return?: number | null;
    benchmark_close_return20?: number | null;
    benchmark_intraday_return: number | null;
    benchmark_intraday_return20?: number | null;
    benchmark_overnight_return: number | null;
    benchmark_overnight_return20?: number | null;
    breadth: Record<string, OpenApiSchemas["BreadthShareRead"]>;
    breadth_change5: number | null;
    correlation20?: number | null;
    drawdown60: number | null;
    drawdown_percentile: number | null;
    limit_down_ratio: number | null;
    log_slope20: number | null;
    log_slope60: number | null;
    median_return: number | null;
    new_low_change5: number | null;
    new_low_eligible20?: number | null;
    new_low_ratio20: number | null;
    prior_drawdown?: number | null;
    r2_20: number | null;
    r2_60?: number | null;
    trend_rate20: number | null;
    trend_rate5?: number | null;
    trend_rate60: number | null;
    up_down_volume_ratio: number | null;
    volatility_percentile: number | null;
  };
  "RegimeRuleRead": {
    label: string;
    note?: string | null;
    observed?: number | null;
    operator?: "gt" | "lt" | "ge" | "le" | null;
    passed: boolean | null;
    threshold?: number | null;
    unit?: "percent" | "daily_rate" | "points" | "number";
  };
  "RegisterRequest": {
    display_name: string;
    email: string;
    password: string;
  };
  "RegisteredStockNameRead": {
    exchange: string;
    market: string;
    name: string;
    symbol: string;
  };
  "ResearchBacktestTrace": {
    asset_id?: string | null;
    distribution?: OpenApiSchemas["ResearchReturnDistribution"] | null;
    end: string;
    first_session_open_at: string;
    initial_cash?: string | null;
    market_policy: "synthetic_sse_main_v1" | "archived_sse_main_v1";
    parameters_hash: string;
    signal_generated_at: string;
    start: string;
    strategy_artifact_id: string;
    strategy_run_created_at: string;
    strategy_run_finished_at: string;
    strategy_version_id: string;
  };
  "ResearchConclusionCreate": {
    evidence_ids: Array<string>;
    evidence_level?: "market_observation" | "factor_study" | "strategy_backtest" | "out_of_sample_forward" | null;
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
    evidence_level?: "market_observation" | "factor_study" | "strategy_backtest" | "out_of_sample_forward" | null;
    fundamental_review?: OpenApiSchemas["FundamentalReview"] | null;
    hypothesis_id: string;
    id: string;
    invalidated_at: string | null;
    invalidation_condition: string;
    invalidation_reason: string | null;
    leading_review?: OpenApiSchemas["LeadingReview"] | null;
    predecessor_id?: string | null;
    recovery_review?: OpenApiSchemas["RecoveryReview"] | null;
    reversal_review?: OpenApiSchemas["ReversalReview"] | null;
    review: OpenApiSchemas["ResearchReviewRead"] | null;
    review_blockers: Array<string>;
    rotation_review?: OpenApiSchemas["RotationReview"] | null;
    scope: string;
    sentiment_review?: OpenApiSchemas["SentimentReview"] | null;
    status: "pending" | "approved" | "rejected" | "superseded" | "invalidated";
    successor_id: string | null;
    summary: string;
    superseded_at: string | null;
    superseded_by_id: string | null;
    title: string;
    validation_plan?: OpenApiSchemas["FrozenResearchValidation"] | null;
    version: number;
  };
  "ResearchConclusionPage": {
    items: Array<OpenApiSchemas["ResearchConclusionRead"]>;
    next_cursor: string | null;
  };
  "ResearchConclusionRead": {
    created_at: string;
    evidence_ids: Array<string>;
    evidence_level?: "market_observation" | "factor_study" | "strategy_backtest" | "out_of_sample_forward" | null;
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
  "ResearchDesk": {
    as_of: string;
    can_manage: boolean;
    counts: Record<string, number>;
    decision: "cash" | "research";
    definitions: Array<OpenApiSchemas["SubStrategyRead"]>;
    families: Array<OpenApiSchemas["DailyFamilyRoute"]>;
    market: OpenApiSchemas["DailyMarket"];
    reason: "market_risk" | "market_data" | "market_confirmation" | "no_qualified_edge" | "case_review_required" | "qualified_research";
    revenue_sources_by_family: Record<string, Array<"enterprise_value_growth" | "information_repricing" | "industry_selection" | "trend_persistence" | "common_factor_recovery" | "idiosyncratic_reversal" | "short_term_behavioral_premium">>;
    routine: Array<OpenApiSchemas["DailyRoutine"]>;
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
    category: "fact" | "inference" | "opinion" | "question";
    direction: "support" | "oppose";
    effective_on?: string | null;
    reference_id: string;
    statement: string;
    title: string;
  };
  "ResearchEvidenceLocator": {
    backtest?: OpenApiSchemas["ResearchBacktestTrace"] | null;
    category: "fact" | "inference" | "opinion" | "question";
    direction: "support" | "oppose";
    id: string;
    known_at: string;
    operation?: "factor.evaluate" | "strategy.run" | "backtest.fixed" | null;
    reference_id: string;
    run_id?: string | null;
    source_state: "unverified" | "available" | "unavailable" | "withdrawn";
    statement: string;
    title: string;
  };
  "ResearchEvidencePage": {
    items: Array<OpenApiSchemas["ResearchEvidenceRead"]>;
    next_cursor: string | null;
  };
  "ResearchEvidenceRead": {
    category: "fact" | "inference" | "opinion" | "question";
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
  "ResearchFactorRange": {
    code: string;
    lower?: number | null;
    upper?: number | null;
  };
  "ResearchHypothesisCreate": {
    basis_evidence_id?: string | null;
    expires_on: string;
    falsification: string;
    fundamental_plan?: OpenApiSchemas["A1ResearchPlan-Input"] | OpenApiSchemas["A2ResearchPlan-Input"] | null;
    leading_plan?: OpenApiSchemas["LeadingPlan"] | null;
    recovery_plan?: OpenApiSchemas["RecoveryPlan"] | null;
    reversal_plan?: OpenApiSchemas["ReversalPlan"] | null;
    rotation_plan?: OpenApiSchemas["RotationPlan"] | null;
    sentiment_plan?: OpenApiSchemas["SentimentPlan"] | null;
    statement: string;
    title: string;
    validation_plan?: OpenApiSchemas["ResearchValidationPlan"] | null;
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
    earnings_event?: OpenApiSchemas["EarningsEventRead"] | null;
    earnings_event_key?: string | null;
    expired_at: string | null;
    expires_at: string;
    expires_on: string;
    falsification: string;
    fundamental_plan?: OpenApiSchemas["A1ResearchPlan-Output"] | OpenApiSchemas["A2ResearchPlan-Output"] | null;
    fundamental_review?: OpenApiSchemas["FundamentalReview"] | null;
    id: string;
    industrial_assessment?: OpenApiSchemas["A2AssessmentRead"] | null;
    leading_review?: OpenApiSchemas["LeadingReview"] | null;
    operating_quality?: OpenApiSchemas["OperatingQualityRead"] | null;
    predecessor_id: string | null;
    recovery_review?: OpenApiSchemas["RecoveryReview"] | null;
    reversal_review?: OpenApiSchemas["ReversalReview"] | null;
    rotation_review?: OpenApiSchemas["RotationReview"] | null;
    sentiment_review?: OpenApiSchemas["SentimentReview"] | null;
    statement: string;
    status: "active" | "expired" | "falsified" | "superseded";
    successor_id: string | null;
    title: string;
    validation_plan?: OpenApiSchemas["FrozenResearchValidation"] | null;
    version: number;
  };
  "ResearchHypothesisSupersede": {
    basis_evidence_id: string;
    expires_on: string;
    falsification: string;
    fundamental_plan?: OpenApiSchemas["A1ResearchPlan-Input"] | OpenApiSchemas["A2ResearchPlan-Input"] | null;
    leading_plan?: OpenApiSchemas["LeadingPlan"] | null;
    reason: string;
    recovery_plan?: OpenApiSchemas["RecoveryPlan"] | null;
    reversal_plan?: OpenApiSchemas["ReversalPlan"] | null;
    rotation_plan?: OpenApiSchemas["RotationPlan"] | null;
    sentiment_plan?: OpenApiSchemas["SentimentPlan"] | null;
    statement: string;
    title: string;
    validation_plan?: OpenApiSchemas["ResearchValidationPlan"] | null;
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
    strategy_origin?: OpenApiSchemas["StrategyWatchSelection"] | null;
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
    strategy_origin?: OpenApiSchemas["StrategyWatchSelection"] | null;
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
    backtest?: OpenApiSchemas["ResearchBacktestTrace"] | null;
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
  "ResearchReturnDistribution": {
    flat_sessions: number;
    maximum_return: string;
    mean_net_return: string;
    minimum_return: string;
    negative_sessions: number;
    observations: number;
    positive_sessions: number;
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
  "ResearchValidationPlan": {
    benchmark: string;
    end: string;
    mode: "out_of_sample" | "forward";
    parameter_overrides?: Record<string, unknown>;
    start: string;
    strategy_version_id: string;
    training_end?: string | null;
  };
  "ResidualModelRead": {
    beta_split_change: number | null;
    industry_beta: number;
    industry_intercept?: number | null;
    industry_market_beta?: number | null;
    intercept: number;
    market_beta: number;
    observations: number;
    residual_lag1: number | null;
    residual_sigma: number;
    style_betas: Array<number>;
  };
  "ResidualMomentumRead": {
    cumulative_residual: number;
    daily_acceleration?: number | null;
    model: OpenApiSchemas["ResidualModelRead"];
    positive_ratio?: number | null;
    previous_rm5: number | null;
    raw: number;
    rm: number;
    rm10?: number | null;
    rm3?: number | null;
    rm5: number;
  };
  "ResidualReturnRead": {
    common_return: string;
    residual_return: string;
  };
  "ResidualReturnScenario": {
    industry_beta: number | string;
    industry_percent: number | string;
    market_beta: number | string;
    market_percent: number | string;
    stock_percent: number | string;
  };
  "ReversalAssessmentRead": {
    as_of: string;
    benchmark: string;
    engine_version: string;
    formed_on: string;
    holding_windows: Array<number>;
    scope: "E1" | "E2";
    stocks: Array<OpenApiSchemas["ReversalStockRead"]>;
  };
  "ReversalComparisonRead": {
    cash: number;
    closed: number;
    horizon: number;
    median_net_return?: string | null;
    net_mean: string | null;
    observations: number;
    paired: number;
    paired_net_difference: string | null;
    positive_closed?: number | null;
    reference_variant: string | null;
    unresolved: number;
    variant: string;
  };
  "ReversalEventInput": {
    event_id: string;
    evidence_id: string;
    impact_sessions: number | null;
    kind: "temporary_operation" | "one_off_loss" | "clarified_information" | "rumor" | "governance" | "structural_deterioration" | "non_information_selloff";
    known_at: string;
    occurred_at: string;
    rationale: string;
    symbol: string;
    verified: boolean;
  };
  "ReversalExecutionBarInput": {
    close: number | string;
    close_known_at: string;
    corporate_action: boolean;
    day: string;
    lower: number | string;
    open_known_at: string;
    opening: number | string;
    source_version: string;
    suspended: boolean;
    symbol: string;
    upper: number | string;
    volume_basis: number;
    volume_known_at: string;
  };
  "ReversalGeometryRead": {
    anticipated_upside: number;
    atr14: number;
    event_low: number;
    maximum_adjusted: number;
    minimum_adjusted: number;
    raw_ratio: number | null;
    recovery: number;
    residual: number;
    residual_low: number;
    residual_target: number;
    reward_risk: number | null;
    stop: number;
  };
  "ReversalOutcomeRead": {
    executions: Array<OpenApiSchemas["LeadingEventReturnRead"]>;
    exit_observed_on: string | null;
    exit_reason: string | null;
    matched_symbol?: string | null;
    signal: OpenApiSchemas["ReversalSignalRead"] | null;
    symbol: string;
    variant: string;
  };
  "ReversalPathRead": {
    day: string;
    expected: number;
    recovery: number | null;
    residual: number;
    stock: number;
  };
  "ReversalPhasePointRead": {
    day: string;
    phase: "PH0" | "PH1" | "PH2" | "PH3" | "PH4" | "PH5";
    reason: string;
  };
  "ReversalPlan": {
    events?: Array<OpenApiSchemas["ReversalEventInput"]>;
    evidence_id: string;
    policy?: OpenApiSchemas["ReversalPolicyInput"];
    scope: "E1" | "E2";
    snapshot: OpenApiSchemas["ReversalSnapshotInput"];
  };
  "ReversalPolicyInput": {
    confirmation_sessions?: number | null;
    convergence_fraction?: number | null;
    estimation?: number | null;
    leave_one_out?: boolean | null;
    market_floor5?: number | null;
    maximum_impact_sessions?: number | null;
    maximum_recovery?: number | null;
    maximum_residual?: number | null;
    maximum_z?: number | null;
    minimum_amount20?: number | null;
    minimum_float_value?: number | null;
    minimum_idiosyncratic?: number | null;
    minimum_listing_sessions?: number | null;
    minimum_observations?: number | null;
    minimum_recovery?: number | null;
    minimum_reward_risk?: number | null;
    minimum_universe?: number | null;
    profile?: "legacy" | "e_core";
    round_trip_cost?: number | null;
    sector_floor20?: number | null;
    sector_floor5?: number | null;
    style_count?: 0 | 1 | 2 | null;
    tail_fraction?: number | null;
  };
  "ReversalPortfolioRead": {
    attempted: number;
    exited: number;
    fees: string;
    filled_entries: number;
    horizon: number;
    net_return: string | null;
    remaining: Record<string, unknown>;
    request_hash: string | null;
    state: string;
  };
  "ReversalRadar": {
    items: Array<OpenApiSchemas["ReversalRadarItem"]>;
    truncated: boolean;
  };
  "ReversalRadarItem": {
    event_grade: string;
    event_tag: string | null;
    name: string;
    observed_on: string;
    phase: "PH0" | "PH1" | "PH2" | "PH3" | "PH4" | "PH5";
    project_id: string;
    recovery: number | null;
    state: string;
    symbol: string;
    version_id: string;
    z10: number;
  };
  "ReversalRadarStock": {
    event_grade: string;
    event_tag: string | null;
    name: string;
    phase: "PH0" | "PH1" | "PH2" | "PH3" | "PH4" | "PH5";
    recovery: number | null;
    state: string;
    symbol: string;
    z10: number;
  };
  "ReversalReplayInput": {
    as_of: string;
    cost?: OpenApiSchemas["LeadingReplayCostInput-Input"];
    events?: Array<OpenApiSchemas["ReversalEventInput"]>;
    evidence_id: string;
    execution: Array<OpenApiSchemas["ReversalExecutionBarInput"]>;
    instruments: Array<OpenApiSchemas["LeadingExecutionStockInput"]>;
    market: Array<OpenApiSchemas["LeadingMarketInput"]>;
    sectors: Record<string, Array<OpenApiSchemas["LeadingSectorDayInput"]>>;
    sessions: Array<string>;
    stocks: Record<string, unknown>;
  };
  "ReversalReplayRead": {
    as_of: string;
    comparison: Array<OpenApiSchemas["ReversalComparisonRead"]>;
    confirmation_complete: boolean;
    events: Array<OpenApiSchemas["ReversalEventInput"]>;
    input_fingerprint: string;
    outcomes: Array<OpenApiSchemas["ReversalOutcomeRead"]>;
    portfolio: Array<OpenApiSchemas["ReversalPortfolioRead"]>;
    scope: "E1" | "E2";
    updated: OpenApiSchemas["ReversalAssessmentRead"];
  };
  "ReversalReview": {
    candidate_count: number;
    evidence_id: string;
    formed_on: string;
    model_count: number;
    radar_stocks?: Array<OpenApiSchemas["ReversalRadarStock"]>;
    scope: "E1" | "E2";
    state: "cash" | "observe" | "research" | "source_unavailable";
    verified_event_evidence: Array<string>;
  };
  "ReversalScoreRead": {
    cumulative_residual: number;
    raw: number;
    raw_rank: number;
    raw_tail: boolean;
    residual_rank: number;
    residual_tail: boolean;
    rr: number;
    skip: number;
    universe: number;
    window: number;
  };
  "ReversalSignalRead": {
    at: string;
    earliest_open: string | null;
    event_evidence_id: string | null;
    event_id: string | null;
    event_known_at: string | null;
    geometry?: OpenApiSchemas["ReversalGeometryRead"] | null;
    shock_id?: string | null;
    variant: string;
  };
  "ReversalSnapshotInput": {
    as_of: string;
    benchmark: string;
    calendar: Array<string>;
    formed_on: string;
    market: Array<OpenApiSchemas["LeadingMarketInput"]>;
    sectors: Array<OpenApiSchemas["LeadingSectorInput"]>;
    stocks: Array<OpenApiSchemas["ReversalStockInput"]>;
  };
  "ReversalStockDayInput": {
    amount_yuan?: number | null;
    close: number | null;
    crowded?: boolean | null;
    day: string;
    eligible?: boolean | null;
    float_market_value?: number | null;
    high: number | null;
    known_at: string;
    leave_one_out_close?: number | null;
    low: number | null;
    negative_event?: boolean | null;
    raw_close?: number | null;
    sell_pressure_locked?: boolean | null;
  };
  "ReversalStockInput": {
    bars: Array<OpenApiSchemas["ReversalStockDayInput"]>;
    effective_on: string;
    effective_until?: string | null;
    known_at: string;
    listed_on?: string | null;
    name: string;
    sector: string;
    symbol: string;
  };
  "ReversalStockRead": {
    close: number | null;
    decisions: Record<string, boolean | null>;
    event_id: string | null;
    gates: Record<string, boolean | null>;
    model: OpenApiSchemas["ResidualModelRead"] | null;
    name: string;
    previous_high3: number | null;
    residual_previous: number | null;
    residual_today: number | null;
    scores: Record<string, OpenApiSchemas["ReversalScoreRead"]>;
    sector: string;
    sector_return20: number | null;
    sector_return5: number | null;
    signals: Array<OpenApiSchemas["ReversalSignalRead"]>;
    state: "candidate" | "pending" | "blocked" | "insufficient" | "no_signal" | "expired";
    symbol: string;
    trace?: OpenApiSchemas["ReversalTraceRead"] | null;
  };
  "ReversalStudyDetail": {
    plan: OpenApiSchemas["ReversalPlan"];
    result: OpenApiSchemas["ReversalAssessmentRead"];
    review: OpenApiSchemas["ReversalReview"];
  };
  "ReversalTraceRead": {
    amount20: number | null;
    event_grade: string;
    event_tag: string | null;
    geometry: OpenApiSchemas["ReversalGeometryRead"] | null;
    idiosyncratic_ratio: number | null;
    listing_sessions: number | null;
    market_return5: number | null;
    path: Array<OpenApiSchemas["ReversalPathRead"]>;
    percentile10: number | null;
    phase: "PH0" | "PH1" | "PH2" | "PH3" | "PH4" | "PH5";
    residual20: number | null;
    residual5: number | null;
    shock_id: string | null;
    timeline: Array<OpenApiSchemas["ReversalPhasePointRead"]>;
    z10: number | null;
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
  "RotationBenchmarkInput": {
    close?: number | null;
    code: string;
    known_at: string;
    price_basis?: "price" | "total_return" | null;
    rank_stability?: number | null;
    return20?: number | null;
    return60?: number | null;
  };
  "RotationCashEventInput": {
    asset_id: string;
    cash_per_share: number | string;
    event_id: string;
    ex_date: string;
    payment_date: string;
    record_date: string;
    source_version: string;
  };
  "RotationComparisonRead": {
    benchmark: string;
    benchmark_basis?: string | null;
    engine_version: string;
    market?: OpenApiSchemas["RotationMarketRead"] | null;
    products: Array<OpenApiSchemas["RotationProductRead"]>;
    scope: "industry" | "theme";
    trade_date: string;
    trend_paths?: Record<string, Array<OpenApiSchemas["RotationTrendPointRead"]>>;
    versions: Array<OpenApiSchemas["RotationVersionRead"]>;
  };
  "RotationConversionInput": {
    denominator: number;
    effective_on: string;
    numerator: number;
    rounding?: "exact" | "ceil_per_registered_holding" | "floor_per_registered_holding";
    source_version: string;
    symbol: string;
  };
  "RotationDailyDecisionRead": {
    blockers: Array<string>;
    holdings: Array<OpenApiSchemas["RotationHoldingRead"]>;
    market_veto: boolean | null;
    ranks: Record<string, number>;
    rebalance_due: boolean;
    state: "cash" | "observe" | "research";
    targets: Record<string, number>;
  };
  "RotationDailyRead": {
    cash: number;
    day: string;
    decision?: OpenApiSchemas["RotationDailyDecisionRead"] | null;
    equity: number | null;
  };
  "RotationETFInput": {
    amount20?: number | null;
    atr20?: number | null;
    aum?: number | null;
    close?: number | null;
    constituent_weights?: Record<string, number> | null;
    constituents_known_at?: string | null;
    delisted_on?: string | null;
    exposure_group: string;
    high?: number | null;
    index: string;
    index_sessions?: number | null;
    kind: "domestic_equity_sector" | "other";
    known_at: string;
    listed_on: string;
    listing_sessions?: number | null;
    mapping_from: string;
    mapping_until?: string | null;
    name: string;
    premium?: number | null;
    symbol: string;
    tracking_error?: number | null;
    tradable?: boolean | null;
    volatility20?: number | null;
  };
  "RotationExposurePairInput": {
    correlation60?: number | null;
    known_at: string;
    left: string;
    overlap?: number | null;
    right: string;
  };
  "RotationHoldingRead": {
    reasons: Array<string>;
    state: "keep" | "buffer" | "exit_review" | "data_review";
    symbol: string;
  };
  "RotationIndexBarInput": {
    close: number;
    high: number;
    known_at: string;
    low: number;
    open: number;
    session: number;
    trade_date: string;
  };
  "RotationIndexSourceInput": {
    bars: Array<OpenApiSchemas["RotationIndexBarInput"]>;
    code: string;
    source_version: string;
  };
  "RotationMarketPointInput": {
    breadth20: number;
    close: number;
    known_at: string;
    ma60: number;
    return20: number;
    session: number;
    trade_date: string;
  };
  "RotationMarketRead": {
    breadth20: number | null;
    dispersion20: number | null;
    observed_sectors: number;
    positive_sectors: number;
    rank_stability: number | null;
    return20: number | null;
    veto: boolean | null;
  };
  "RotationPlan": {
    evidence_id: string;
    policy?: OpenApiSchemas["RotationPolicyInput"];
    primary_version: "B-V0" | "B-V1" | "B-V2" | "B-V3" | "B-V4" | "B-V5" | "B-V6" | "B-V7" | "B-V8";
    snapshot: OpenApiSchemas["RotationSnapshotInput"];
  };
  "RotationPolicyInput": {
    allocation?: "equal" | "inverse_volatility" | null;
    anchor_session?: number | null;
    confirmation?: "none" | "breakout" | "pullback" | null;
    entry_count?: 3 | 5 | null;
    exit_breadth?: number | null;
    exit_rank?: number | null;
    max_abs_premium?: number | null;
    max_tracking_error?: number | null;
    min_amount20?: number | null;
    profile?: "legacy" | "b_core" | null;
    rebalance_sessions?: 5 | 10 | null;
  };
  "RotationProductRead": {
    amount20: number | null;
    aum?: number | null;
    blockers: Array<string>;
    exposure_group: string | null;
    index: string | null;
    index_sessions?: number | null;
    listing_sessions?: number | null;
    name: string;
    premium: number | null;
    sector: string | null;
    symbol: string;
    tracking_error: number | null;
  };
  "RotationQuoteInput": {
    adv_as_of: string;
    adv_yuan: number;
    at: string;
    available_at: string;
    lower: number | null;
    paused?: boolean | null;
    price: number;
    source_version: string;
    symbol: string;
    upper: number | null;
  };
  "RotationRead": {
    current_leaders?: Array<string>;
    dispersion20: number | null;
    expected_industries?: number | null;
    industries: number;
    positive_ratio: number | null;
    previous_leaders?: Array<string>;
    quadrant: "wide_persistent" | "wide_fast" | "narrow_persistent" | "narrow_fast" | null;
    rank_spearman: number | null;
    top_k: number;
    top_k_retention: number | null;
  };
  "RotationReplayCostInput": {
    capital?: number;
    commission?: number;
    minimum_commission?: number;
    participation?: number;
    slippage_bps?: number;
  };
  "RotationReplayInput": {
    conversions: Array<OpenApiSchemas["RotationConversionInput"]>;
    cost?: OpenApiSchemas["RotationReplayCostInput"];
    dividends: Array<OpenApiSchemas["RotationCashEventInput"]>;
    evidence_id: string;
    quotes: Array<OpenApiSchemas["RotationQuoteInput"]>;
    rules: Array<OpenApiSchemas["RotationTradingRuleInput"]>;
    sessions: Array<string>;
    snapshots: Array<OpenApiSchemas["RotationSnapshotInput"]>;
  };
  "RotationReplayRead": {
    benchmark_return?: number | null;
    end: string;
    engine_version?: string;
    initial_cash: number;
    input_fingerprint: string;
    sessions: number;
    slippage_bps?: number | null;
    start: string;
    versions: Array<OpenApiSchemas["RotationReplayVersionRead"]>;
  };
  "RotationReplayVersionRead": {
    equity: Array<OpenApiSchemas["RotationDailyRead"]>;
    excess_vs_equal_weight: number | null;
    excess_vs_market?: number | null;
    execution_issues: Record<string, number>;
    fees: number;
    fills: number;
    final_positions: Record<string, number>;
    maximum_drawdown?: number | null;
    net_return: number | null;
    sharpe_zero_rate?: number | null;
    turnover: number;
    version: "B-V0" | "B-V1" | "B-V2" | "B-V3" | "B-V4" | "B-V5" | "B-V6" | "B-V7" | "B-V8";
  };
  "RotationReview": {
    candidate_count: number;
    evidence_id: string;
    holding_count: number;
    profile?: "legacy" | "b_core" | null;
    scope: "industry" | "theme";
    state: "cash" | "observe" | "research" | "source_unavailable";
    trade_date: string;
    version: "B-V0" | "B-V1" | "B-V2" | "B-V3" | "B-V4" | "B-V5" | "B-V6" | "B-V7" | "B-V8";
  };
  "RotationSectorInput": {
    atr20?: number | null;
    below_ma20_sessions?: number | null;
    breadth20?: number | null;
    breadth_change5?: number | null;
    close?: number | null;
    code: string;
    earnings_growth?: number | null;
    effective_on: string;
    forecast_revision?: number | null;
    indexes: Array<string>;
    intraday20?: number | null;
    known_at: string;
    ma20?: number | null;
    name: string;
    overnight20?: number | null;
    persistence?: number | null;
    primary_index: string;
    prior_high20?: number | null;
    prior_high3?: number | null;
    pullback_distance_atr?: number | null;
    relative10?: number | null;
    return20?: number | null;
    return60?: number | null;
    revision_breadth30?: number | null;
    risk_veto?: boolean | null;
    slope20?: number | null;
  };
  "RotationSectorRead": {
    absolute20?: number | null;
    absolute_log20: number | null;
    blockers: Array<string>;
    breadth20?: number | null;
    code: string;
    extension?: number | null;
    groups: Record<string, number>;
    index: string | null;
    name: string;
    rank: number | null;
    relative20?: number | null;
    relative60?: number | null;
    relative_log20: number | null;
    relative_log60: number | null;
    rule_codes?: Array<string>;
    score: number | null;
    slope20: number | null;
  };
  "RotationSnapshotInput": {
    as_of: string;
    benchmark: OpenApiSchemas["RotationBenchmarkInput"];
    exposure_pairs?: Array<OpenApiSchemas["RotationExposurePairInput"]>;
    held?: Array<string>;
    index_sources?: Array<OpenApiSchemas["RotationIndexSourceInput"]>;
    market_veto?: boolean | null;
    market_window?: Array<OpenApiSchemas["RotationMarketPointInput"]>;
    products: Array<OpenApiSchemas["RotationETFInput"]>;
    scope: "industry" | "theme";
    sectors: Array<OpenApiSchemas["RotationSectorInput"]>;
    session: number;
    trade_date: string;
  };
  "RotationStudyDetail": {
    plan: OpenApiSchemas["RotationPlan"];
    result: OpenApiSchemas["RotationComparisonRead"];
    review: OpenApiSchemas["RotationReview"];
  };
  "RotationTradingRuleInput": {
    available_on: string;
    cash_sessions: number;
    effective_from: string;
    effective_to: string;
    sell_sessions: number;
    source_version: string;
    subtype: string;
    symbol: string;
  };
  "RotationTrendPointRead": {
    day: string;
    industry: number;
    market: number;
  };
  "RotationVersionRead": {
    blockers?: Array<string>;
    holdings: Array<OpenApiSchemas["RotationHoldingRead"]>;
    market_veto: boolean | null;
    rebalance_due: boolean;
    sectors: Array<OpenApiSchemas["RotationSectorRead"]>;
    state: "cash" | "observe" | "research";
    targets: Record<string, number>;
    version: "B-V0" | "B-V1" | "B-V2" | "B-V3" | "B-V4" | "B-V5" | "B-V6" | "B-V7" | "B-V8";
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
  "ScopedRegimeRead": {
    absolute_return20: number | null;
    labels: Array<"M0" | "M1" | "M2" | "M3" | "M4" | "M5" | "M6">;
    name: string;
    relative_log_return20: number | null;
    rules?: Record<string, Record<string, OpenApiSchemas["RegimeRuleRead"]>>;
    strength_reading?: "up_and_leading" | "up_but_lagging" | "down_but_leading" | "down_and_lagging" | "flat" | "unknown";
    symbol: string;
    trend_rate20: number | null;
  };
  "ScoreFactor": {
    code: string;
    expected: number;
    observed: number;
    points: number | null;
    weight: number;
  };
  "SectorComparisonRead": {
    absolute: Record<string, Array<number | null>>;
    rank_change5: number | null;
    ranks: Array<number | null>;
    relative: Record<string, Array<number | null>>;
  };
  "SectorCoverageRead": {
    observed: number;
    positive: number;
  };
  "SectorGroupRead": {
    catalog_complete?: boolean | null;
    coverage?: Record<string, OpenApiSchemas["SectorCoverageRead"]>;
    expected?: number | null;
    rows: Array<OpenApiSchemas["SectorStructureRead"]>;
    top_k: number;
    top_k_retention5?: number | null;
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
    board_index?: OpenApiSchemas["BoardIndexRead"] | null;
    breadth_weakening?: boolean;
    comparison?: OpenApiSchemas["SectorComparisonRead"] | null;
    index_published?: boolean | null;
    internals: OpenApiSchemas["SectorInternalsRead"] | null;
    membership_date?: string | null;
    name: string;
    parent_code?: string | null;
    persistence: OpenApiSchemas["SectorPersistenceRead"];
    slope20?: number | null;
    strengths: Record<string, OpenApiSchemas["SectorStrengthRead"]>;
    symbol: string;
    trade_date: string | null;
  };
  "SecurityForecastReviewRead": {
    entity_id: string;
    gross_return: number;
    member_disagreement: number;
    member_high: number;
    member_low: number;
    net_return: number;
  };
  "SecurityNameDirectoryRead": {
    fund_date?: string | null;
    fund_symbols?: Array<string>;
    names: Record<string, string>;
    source_id?: string | null;
    source_revision?: number | null;
    status: "ok" | "partial" | "unconfigured" | "unavailable";
    stock_date?: string | null;
  };
  "SeedMarketReferenceResponse": {
    message: string;
    seeded: boolean;
  };
  "SentimentAssessmentRead": {
    as_of: string;
    candidates: Array<OpenApiSchemas["SentimentCandidateRead"]>;
    engine_version: string;
    events: Array<OpenApiSchemas["ThemeEventFeedbackRead"]>;
    formed_on: string;
    holding_windows: Array<number>;
    latest: OpenApiSchemas["SentimentMeasureRead"];
    observations: Array<OpenApiSchemas["SentimentMeasureRead"]>;
    scope: "F1" | "F2";
    segment: OpenApiSchemas["SentimentSegmentInput"];
  };
  "SentimentAttemptRead": {
    ahead: number | null;
    at: string;
    cancellations: number | null;
    execution_price: string | null;
    filled: number;
    possible_after_queue: number | null;
    price: string | null;
    queue_source?: string | null;
    queue_through?: string | null;
    quote_source?: string | null;
    reason: string | null;
    requested: number;
    side: "buy" | "sell";
    status: string;
    traded: number | null;
    visible: number | null;
  };
  "SentimentBarInput": {
    board: "main" | "star" | "chinext" | "beijing";
    close: number;
    high: number;
    limit_reference?: number | null;
    low: number;
    lower: number | null;
    opening: number;
    previous: number;
    risk_veto?: boolean | null;
    symbol: string;
    turnover_yuan: number | null;
    upper: number | null;
  };
  "SentimentBoardItem": {
    project_id: string;
    review: OpenApiSchemas["SentimentReview"];
    title: string;
    version_id: string;
  };
  "SentimentBoardRead": {
    items: Array<OpenApiSchemas["SentimentBoardItem"]>;
    truncated: boolean;
  };
  "SentimentCandidateRead": {
    event_id: string | null;
    gates: Record<string, boolean | null>;
    planned_open_at: string | null;
    relative_strength: number;
    return_ratio: number;
    score?: number | null;
    score_components?: Record<string, number | null> | null;
    signal_at: string | null;
    symbol: string;
    themes: Array<string>;
    turnover_yuan: number | null;
    variant_events?: Record<string, string> | null;
    variant_scores?: Record<string, number | null> | null;
    variant_themes?: Record<string, string> | null;
    variants: Record<string, boolean | null>;
  };
  "SentimentComparisonRead": {
    attempted: number;
    cash: number;
    completed: number;
    entered: number;
    horizon: number;
    net_difference: string | null;
    net_mean: string | null;
    overnight_count: number;
    overnight_mean: string | null;
    overnight_negative: number;
    paired_count: number;
    population: number;
    reference_variant: string | null;
    unresolved: number;
    variant: string;
  };
  "SentimentConfirmationInput": {
    at: string;
    known_at: string;
    median_turnover: number | string;
    opening: number | string;
    price: number | string;
    risk_veto: boolean | null;
    source_version: string;
    stop: number | string;
    strong_feedback: number | string;
    symbol: string;
    target: number | string;
    theme: string;
    theme_excess: number | string;
    turnover: number | string;
    vwap: number | string;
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
  "SentimentCycleRead": {
    active_median: number | null;
    active_tail: number | null;
    change1: number | null;
    change3: number | null;
    first_limit_ratio: number | null;
    max_streak: number | null;
    percentiles: Record<string, number | null>;
    reasons: Array<string>;
    score: number | null;
    sealed_gap_up_ratio?: number | null;
    sealed_median: number | null;
    sealed_positive_ratio?: number | null;
    sealed_severe_ratio?: number | null;
    state: "S0" | "S1" | "S2" | "S3" | "S4" | "S5" | "UNKNOWN";
    strong_ratio: number | null;
  };
  "SentimentDailyMarkInput-Input": {
    close: number | string;
    corporate_action: boolean;
    day: string;
    known_at: string;
    lower: number | string;
    opening: number | string;
    source_version: string;
    symbol: string;
    upper: number | string;
  };
  "SentimentDailyMarkInput-Output": {
    close: string;
    corporate_action: boolean;
    day: string;
    known_at: string;
    lower: string;
    opening: string;
    source_version: string;
    symbol: string;
    upper: string;
  };
  "SentimentDayInput": {
    bars: Array<OpenApiSchemas["SentimentBarInput"]>;
    benchmark_return?: number | null;
    day: string;
    known_at: string;
    portfolio_veto?: boolean | null;
    suspended: number;
    systemic_veto: boolean | null;
    universe: number;
  };
  "SentimentDecisionRead": {
    admitted: boolean | null;
    at: string | null;
    ceiling?: string | null;
    floor?: string | null;
    gates: Record<string, boolean | null>;
    known_at: string | null;
    source_version: string | null;
  };
  "SentimentExecutionCostInput": {
    broker_bps?: number | string;
    initial_cash?: number | string;
    min_commission?: number | string;
    participation?: number | string;
    quantity?: number;
    slippage_bps?: number | string;
  };
  "SentimentFillRead": {
    entry: OpenApiSchemas["SentimentAttemptRead"] | null;
    exit: OpenApiSchemas["SentimentAttemptRead"] | null;
    exit_attempts?: Array<OpenApiSchemas["SentimentAttemptRead"]>;
    exit_rule?: string | null;
    exit_signal_on?: string | null;
    fees: string;
    horizon: number;
    net_return: string | null;
    overnight: string | null;
    remaining: number;
    request_hash: string | null;
    status: string;
  };
  "SentimentMeasureRead": {
    active_limit_down: number | null;
    active_return: number | null;
    coverage: number | null;
    cycle?: OpenApiSchemas["SentimentCycleRead"] | null;
    day: string;
    down_percentile: number | null;
    down_rate: number | null;
    eligible: number;
    failed_rate: number | null;
    high_open_count: number;
    high_open_fade: number | null;
    issues: Record<string, number>;
    limit_down: number;
    opening_feedback: number | null;
    phase: "ice" | "repair" | "ferment" | "climax" | "retreat" | "mixed" | null;
    phase_evidence: Array<string>;
    portfolio_veto?: boolean | null;
    promotion_eligible: number;
    promotion_rate: number | null;
    promotion_unavailable: number;
    sealed: number;
    sealed_next_return: number | null;
    severe_loss: number | null;
    suspended: number;
    systemic_veto: boolean | null;
    theme_coverage: number | null;
    theme_hhi: number | null;
    themes: Array<OpenApiSchemas["ThemeMeasureRead"]>;
    touched: number;
    universe: number | null;
    up_percentile: number | null;
    up_rate: number | null;
  };
  "SentimentMinuteInput-Input": {
    ask: number | string | null;
    ask_shares: number;
    at: string;
    bid: number | string | null;
    bid_shares: number;
    buy_ceiling?: number | string | null;
    corporate_action?: boolean | null;
    known_at: string;
    lower: number | string;
    sell_floor?: number | string | null;
    source_version: string;
    suspended: boolean;
    symbol: string;
    upper: number | string;
  };
  "SentimentMinuteInput-Output": {
    ask: string | null;
    ask_shares: number;
    at: string;
    bid: string | null;
    bid_shares: number;
    buy_ceiling?: string | null;
    corporate_action?: boolean | null;
    known_at: string;
    lower: string;
    sell_floor?: string | null;
    source_version: string;
    suspended: boolean;
    symbol: string;
    upper: string;
  };
  "SentimentOutcomeRead": {
    confirmation?: OpenApiSchemas["SentimentDecisionRead"] | null;
    event_id: string | null;
    executions: Array<OpenApiSchemas["SentimentFillRead"]>;
    exit_reason: string | null;
    symbol: string;
    variant: string;
  };
  "SentimentPhaseRead": {
    evidence: Array<string>;
    state: "ice" | "repair" | "ferment" | "climax" | "divergence" | "retreat" | "mixed";
  };
  "SentimentPlan": {
    evidence_id: string;
    policy?: OpenApiSchemas["SentimentPolicyInput"];
    snapshot: OpenApiSchemas["SentimentSnapshotInput"];
  };
  "SentimentPolicyInput": {
    concentration_high?: number | null;
    confirmation_time?: "09:45" | "10:00" | "10:30";
    event_window?: number | null;
    history?: number | null;
    ice_window?: number | null;
    min_coverage?: number | null;
    min_strength?: number | null;
    min_theme_active?: number | null;
    min_turnover_yuan?: number | null;
    profile?: "legacy" | "f_core";
    submodule?: "F1A" | "F1B" | "F2A" | "F2B" | null;
  };
  "SentimentQueueInput-Input": {
    ahead: number;
    cancelled_ahead: number;
    complete: boolean;
    executed: number;
    known_at: string;
    order_at: string;
    price: number | string;
    side: "buy" | "sell";
    source_version: string;
    symbol: string;
    through_at: string;
  };
  "SentimentQueueInput-Output": {
    ahead: number;
    cancelled_ahead: number;
    complete: boolean;
    executed: number;
    known_at: string;
    order_at: string;
    price: string;
    side: "buy" | "sell";
    source_version: string;
    symbol: string;
    through_at: string;
  };
  "SentimentReplayInput": {
    as_of: string;
    confirmations?: Array<OpenApiSchemas["SentimentConfirmationInput"]>;
    cost?: OpenApiSchemas["SentimentExecutionCostInput"];
    events?: Array<OpenApiSchemas["ThemeEventInput"]>;
    evidence_id: string;
    instruments: Array<OpenApiSchemas["LeadingExecutionStockInput"]>;
    marks: Array<OpenApiSchemas["SentimentDailyMarkInput-Input"]>;
    observations?: Array<OpenApiSchemas["SentimentDayInput"]>;
    queues?: Array<OpenApiSchemas["SentimentQueueInput-Input"]>;
    quotes: Array<OpenApiSchemas["SentimentMinuteInput-Input"]>;
    sessions: Array<string>;
    themes?: Array<OpenApiSchemas["ThemeLinkInput"]>;
  };
  "SentimentReplayRead": {
    as_of: string;
    comparisons: Array<OpenApiSchemas["SentimentComparisonRead"]>;
    events: Array<OpenApiSchemas["ThemeEventInput"]>;
    input_fingerprint: string;
    outcomes: Array<OpenApiSchemas["SentimentOutcomeRead"]>;
    updated: OpenApiSchemas["SentimentAssessmentRead"];
  };
  "SentimentReview": {
    candidate_count: number;
    coverage?: number | null;
    cycle_score?: number | null;
    cycle_state?: "S0" | "S1" | "S2" | "S3" | "S4" | "S5" | "UNKNOWN" | null;
    engine_version?: string | null;
    event_evidence: Array<string>;
    evidence_id: string;
    formed_on: string;
    module_counts?: Record<string, number> | null;
    phase: "ice" | "repair" | "ferment" | "climax" | "retreat" | "mixed" | null;
    scope: "F1" | "F2";
    segment?: OpenApiSchemas["SentimentSegmentInput"] | null;
    state: "cash" | "observe" | "research" | "source_unavailable";
    verified_events?: number | null;
  };
  "SentimentSegmentInput": {
    band: "5" | "10" | "20" | "30";
    board: "main" | "star" | "chinext" | "beijing";
    rule_period: string;
  };
  "SentimentSnapshotInput": {
    as_of: string;
    calendar: Array<string>;
    events?: Array<OpenApiSchemas["ThemeEventInput"]>;
    formed_on: string;
    observations: Array<OpenApiSchemas["SentimentDayInput"]>;
    scope: "F1" | "F2";
    segment: OpenApiSchemas["SentimentSegmentInput"];
    themes?: Array<OpenApiSchemas["ThemeLinkInput"]>;
  };
  "SentimentStudyDetail": {
    plan: OpenApiSchemas["SentimentPlan"];
    result: OpenApiSchemas["SentimentAssessmentRead"];
    review: OpenApiSchemas["SentimentReview"];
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
  "SimulatedForecastWeightRead": {
    entity_id: string;
    weight: number;
  };
  "Source": {
    available_at: string;
    id: string;
    kind: "fund_report" | "exchange" | "regulator" | "issuer" | "vendor";
    location?: string;
    published_at: string;
    title: string;
    url: string;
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
  "SovereignCurveRead": {
    frames: Array<OpenApiSchemas["YieldFrameRead"]>;
    market: "CN" | "US" | "JP" | "US_REAL";
    name: string;
    source: string;
    source_url: string;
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
    storage_mode: "persisted" | "managed_observation" | "registered_document";
    storage_scope: "global" | "exchange" | "instrument" | "index" | "fund" | "market" | "series" | null;
    trigger: "on_request_materialized" | "on_request_observed" | "on_import";
  };
  "StandardDataValueOptionRead": {
    description?: string | null;
    label: string;
    value: string | number | boolean;
  };
  "Start": {
    account_id?: string | null;
    fee_account?: "credit" | "ordinary";
    mode: "live";
    opening?: OpenApiSchemas["LiveOpening"] | null;
    phase?: 1 | 2 | 3;
    strategy: string;
  };
  "StartingStock": {
    available?: number | null;
    bought: string;
    cost: number | string;
    price: number | string;
    qty: number;
    symbol: string;
  };
  "StatementUpload": {
    account_id: string;
    csv_content: string;
    portfolio_id: string;
    source_file_name: string;
  };
  "StockClusterCoverage": {
    checked_themes: number;
    clustered: number;
    configured_themes: number;
    eligible: number;
    industry_as_of: string | null;
    industry_classified: number;
    insufficient: number;
    theme_as_of: string | null;
    theme_classified: number;
    theme_complete?: boolean;
    unassigned: number;
  };
  "StockClusterDetail": {
    added: Array<string>;
    comparison: Array<OpenApiSchemas["StockClusterMemberRead"]>;
    members: Array<OpenApiSchemas["StockClusterMemberRead"]>;
    path_dates: Array<string>;
    removed: Array<string>;
    summary: OpenApiSchemas["StockClusterSummary"];
    total: number;
    trade_date: string;
  };
  "StockClusterLinkMember": {
    excess_path: Array<number>;
    level_one: string | null;
    level_two: string | null;
    name: string;
    symbol: string;
    theme_codes: Array<string>;
  };
  "StockClusterLinkRead": {
    correlation: number | null;
    earlier_correlation: number | null;
    earlier_observations: number | null;
    left: string;
    prior_correlation: number | null;
    prior_observations: number;
    recent_correlation: number | null;
    recent_observations: number;
    right: string;
    stable: boolean;
  };
  "StockClusterList": {
    algorithm_version?: number | null;
    coverage?: OpenApiSchemas["StockClusterCoverage"] | null;
    generated_at?: string | null;
    industries?: Array<OpenApiSchemas["StockClusterTag"]>;
    input_hash?: string | null;
    items?: Array<OpenApiSchemas["StockClusterSummary"]>;
    matches?: Array<OpenApiSchemas["StockClusterMatch"]>;
    overview?: Array<OpenApiSchemas["StockClusterMapPoint"]>;
    previous_trade_date?: string | null;
    status: "ok" | "waiting" | "unavailable" | "unconfigured";
    themes?: Array<OpenApiSchemas["StockClusterTag"]>;
    total?: number;
    trade_date?: string | null;
    trading_days?: Array<string>;
  };
  "StockClusterMapPoint": {
    correlation: number;
    excess1?: number | null;
    excess20: number | null;
    excess5: number | null;
    id: string;
    member_count: number;
    name: string;
    strength: "strong" | "weak" | "rebound" | "cooling" | "mixed";
  };
  "StockClusterMatch": {
    cluster_id?: string | null;
    cluster_name?: string | null;
    name: string;
    status: "clustered" | "unassigned" | "insufficient";
    symbol: string;
  };
  "StockClusterMemberRead": {
    correlation: number | null;
    earlier_correlation?: number | null;
    excess1?: number | null;
    excess20: number | null;
    excess5: number | null;
    excess_path: Array<number>;
    industry_similarity: number | null;
    level_one: string | null;
    level_two: string | null;
    name: string;
    peer_support?: number | null;
    price_similarity: number | null;
    prior_correlation?: number | null;
    recent_correlation?: number | null;
    similarity: number;
    symbol: string;
    theme_similarity: number | null;
    themes: Array<string>;
  };
  "StockClusterRelationships": {
    focus: string;
    links: Array<OpenApiSchemas["StockClusterLinkRead"]>;
    matrix_symbols: Array<string>;
    members: Array<OpenApiSchemas["StockClusterLinkMember"]>;
    themes: Record<string, string>;
  };
  "StockClusterSummary": {
    added_count: number;
    correlation: number;
    excess1?: number | null;
    excess20: number | null;
    excess5: number | null;
    id: string;
    industries: Array<OpenApiSchemas["StockClusterTag"]>;
    member_count: number;
    name: string;
    previous_id: string | null;
    removed_count: number;
    representative: string;
    representative_name: string;
    stable_pair_ratio?: number | null;
    strength: "strong" | "weak" | "rebound" | "cooling" | "mixed";
    themes: Array<OpenApiSchemas["StockClusterTag"]>;
  };
  "StockClusterTag": {
    code: string;
    count: number;
    name: string;
  };
  "StockGroupMarketRead": {
    analytics?: OpenApiSchemas["MarketPriceAnalyticsRead"] | null;
    base_date?: string | null;
    base_level?: number | null;
    member_count?: number | null;
    members?: Array<OpenApiSchemas["StockGroupMemberRead"]>;
    membership_date?: string | null;
    next_before?: string | null;
    price_history?: Array<OpenApiSchemas["StrategyHistoryPoint"]>;
    rows?: Array<OpenApiSchemas["StockGroupPointRead"]>;
    status: "ok" | "incomplete" | "empty" | "unconfigured" | "unavailable";
    trade_date?: string | null;
    valid_members?: number;
    weighting?: "equal" | "price";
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
  "StockGroupStructureRead": {
    breadth_history?: Record<string, Record<string, Record<string, number | null>>>;
    comparison_dates?: Array<string>;
    group: OpenApiSchemas["SectorGroupRead"];
    rank_dates?: Array<string>;
    reference_returns?: Record<string, number | null>;
    status: "ok" | "incomplete" | "empty" | "unconfigured" | "unavailable";
    trade_date?: string | null;
  };
  "StockIndustryDirectoryRow": {
    level_one?: string | null;
    level_two?: string | null;
    name: string;
  };
  "StockIndustryRead": {
    as_of?: string | null;
    level_one?: string | null;
    level_one_name?: string | null;
    level_two?: string | null;
    level_two_name?: string | null;
    status: "ok" | "partial" | "loading" | "unclassified";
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
  "StockRankingFeatureRead": {
    label: string;
    name: string;
    scored_today: number;
    training_coverage: number;
    used: boolean;
  };
  "StockRankingForecastRead": {
    eligible_today: number;
    features: Array<OpenApiSchemas["StockRankingFeatureRead"]>;
    horizon: number;
    last_training_label_end: string;
    model_message: string | null;
    models: Array<OpenApiSchemas["StockRankingModelRead"]>;
    sample_date: string;
    scores: Array<OpenApiSchemas["StockRankingMetricRead"]>;
    training_dates: number;
    training_groups?: number;
    training_rows: number;
    validation_dates: Array<string>;
    validation_fit_date: string | null;
  };
  "StockRankingMetricRead": {
    bottom_quintile_excess: number | null;
    model: "momentum" | "regressor" | "ranker";
    pairs: number;
    rank_ic: number | null;
    top_quintile_excess: number | null;
    valid_dates: number;
    valid_groups?: number;
  };
  "StockRankingModelRead": {
    model: "momentum" | "regressor" | "ranker";
    rows: Array<OpenApiSchemas["StockRankingRowRead"]>;
  };
  "StockRankingRead": {
    benchmark?: string | null;
    forecast?: OpenApiSchemas["StockRankingForecastRead"] | null;
    forward?: OpenApiSchemas["StockSelectionForwardRead"] | null;
    industry_history?: "observed" | "restated" | null;
    input_messages?: Array<string>;
    message?: string | null;
    optimization?: OpenApiSchemas["StockSelectionOptimizationRead"] | null;
    publication?: OpenApiSchemas["ModelPublicationRead"] | null;
    round_one?: OpenApiSchemas["StockSelectionAblationRead"] | null;
    source_versions?: Array<string>;
    state: "available" | "no_data" | "pending" | "failed";
    study?: OpenApiSchemas["StockSelectionStudyRead"] | null;
    versions?: Array<OpenApiSchemas["ModelPublicationRead"]>;
  };
  "StockRankingRowRead": {
    entity_id: string;
    industry_code?: string | null;
    rank: number;
    score: number;
  };
  "StockReturnComparisonRead": {
    dates: Array<string>;
    latest_training_label_end: string;
    scores: Array<OpenApiSchemas["StockReturnMetricRead"]>;
    training_cutoff: string;
  };
  "StockReturnForecastRead": {
    direct_validation: OpenApiSchemas["StockReturnComparisonRead"] | null;
    eligible_today: number;
    hierarchy_last_training_label_end: string | null;
    hierarchy_message: string | null;
    hierarchy_training_dates: number;
    hierarchy_training_rows: number;
    horizon: number;
    last_training_label_end: string;
    matched_validation: OpenApiSchemas["StockReturnComparisonRead"] | null;
    rows: Array<OpenApiSchemas["StockReturnPredictionRead"]>;
    sample_date: string;
    training_dates: number;
    training_rows: number;
  };
  "StockReturnMetricRead": {
    dates: number;
    direction_accuracy: number;
    mae: number;
    mean_error: number;
    model: "direct" | "hierarchical" | "zero";
    pairs: number;
    rmse: number;
  };
  "StockReturnPredictionRead": {
    direct: number;
    entity_id: string;
    hierarchical: number | null;
    industry_code: string | null;
    industry_excess: number | null;
    market_return: number | null;
    stock_excess: number | null;
  };
  "StockReturnRead": {
    benchmark?: string | null;
    forecast?: OpenApiSchemas["StockReturnForecastRead"] | null;
    industry_history?: "observed" | "restated" | null;
    message?: string | null;
    publication?: OpenApiSchemas["ModelPublicationRead"] | null;
    source_versions?: Array<string>;
    state: "available" | "no_data" | "pending" | "failed";
    versions?: Array<OpenApiSchemas["ModelPublicationRead"]>;
  };
  "StockRiskCalibrationRead": {
    dates: Array<string>;
    error_p05: number;
    error_p95: number;
    evaluation_dates: Array<string>;
    evaluation_pairs: number;
    nominal_coverage: number;
    observed_coverage: number;
    residual_pairs: number;
  };
  "StockRiskFoldRead": {
    reference_training_dates: number;
    reference_training_pairs: number;
    training_dates: number;
    training_label_end: string;
    training_pairs: number;
    training_start: string;
    validation_dates: Array<string>;
  };
  "StockRiskForecastRead": {
    calibration: OpenApiSchemas["StockRiskCalibrationRead"] | null;
    calibration_scores: Array<OpenApiSchemas["StockRiskMetricRead"]>;
    eligible_today: number;
    horizon: number;
    limit_training_events: number;
    limit_training_pairs: number;
    loss_threshold: number;
    reference_training_dates: number;
    reference_training_pairs: number;
    rows: Array<OpenApiSchemas["StockRiskPredictionRead"]>;
    sample_date: string;
    scores: Array<OpenApiSchemas["StockRiskMetricRead"]>;
    training_dates: number;
    training_label_end: string;
    training_pairs: number;
    training_start: string;
    validation_dates: Array<string>;
    validation_folds: Array<OpenApiSchemas["StockRiskFoldRead"]>;
    validation_training_label_end: string | null;
  };
  "StockRiskMetricRead": {
    dates: number;
    model: string;
    observed: number;
    pairs: number;
    predicted_mean: number;
    score: number;
    statistic: "mae" | "brier" | "pinball";
  };
  "StockRiskPredictionRead": {
    entity_id: string;
    limit_down_calibrated: number | null;
    limit_down_probability: number | null;
    loss_logistic: number | null;
    loss_probability: number | null;
    loss_probability_calibrated: number | null;
    maximum_adverse_excursion: number | null;
    p05: number | null;
    p05_calibrated: number | null;
    p10: number | null;
    p10_calibrated: number | null;
    uncertainty_high: number | null;
    uncertainty_low: number | null;
    volatility: number | null;
    volatility_ewma: number | null;
  };
  "StockRiskRead": {
    forecast?: OpenApiSchemas["StockRiskForecastRead"] | null;
    message?: string | null;
    publication?: OpenApiSchemas["ModelPublicationRead"] | null;
    source_versions?: Array<string>;
    state: "available" | "no_data" | "pending" | "failed";
    versions?: Array<OpenApiSchemas["ModelPublicationRead"]>;
  };
  "StockSearchItemRead": {
    name: string | null;
    symbol: string;
  };
  "StockSearchRead": {
    items?: Array<OpenApiSchemas["StockSearchItemRead"]>;
    status: "ok" | "unconfigured" | "unavailable";
  };
  "StockSelectionAblationRead": {
    account_end: string;
    conclusion: string;
    evidence_notes: Array<string>;
    exposure_tolerance: number;
    first_date: string;
    freeze_hash: string;
    last_date: string;
    pairs: number;
    rebalances: number;
    sections: number;
    versions: Array<OpenApiSchemas["StockSelectionAblationVersionRead"]>;
    weak_account_days: number;
    weak_sections: number;
  };
  "StockSelectionAblationVersionRead": {
    drawdown: number;
    exposure_gap: number;
    features: number;
    fees: number;
    model: "frozen" | "deduplicated" | "head_labels" | "industry";
    model_hashes: Array<string>;
    net_delta: number;
    net_return: number;
    rank_ic: number;
    top60_precision: number;
    top60_quintile_rate: number;
    top60_quote_coverage: number;
    weak_net_return: number;
    weak_top60_precision: number;
  };
  "StockSelectionCandidateRead": {
    depth: number;
    l2: number;
    leaves: number;
    min_leaf: number;
    model: "regressor" | "ranker";
    months: number;
  };
  "StockSelectionCostSensitivityRead": {
    cost_bps: number;
    dates: number;
    gross_excess: number;
    model: "momentum" | "regressor" | "ranker";
    net_excess: number;
    net_p10_excess: number;
    net_positive_share: number;
    observed_weight: number;
    price_basis: "close" | "next_open";
    priced_dates: number;
    traded_weight: number;
  };
  "StockSelectionDiagnosticDayRead": {
    bottom_hit: number;
    eligible: number;
    model: "momentum" | "regressor" | "ranker";
    pairs: number;
    quintiles: Array<number>;
    rank_ic: number | null;
    sample_date: string;
    top_coverage: number;
    top_hit: number;
  };
  "StockSelectionDiagnosticMetricRead": {
    bottom_hit: number;
    dates: number;
    model: "momentum" | "regressor" | "ranker";
    monotonic_share: number;
    pairs: number;
    positive_share: number | null;
    quintiles: Array<number>;
    rank_ic: number | null;
    rank_icir: number | null;
    segment: string;
    top_hit: number;
    top_minus_bottom: number;
  };
  "StockSelectionDiagnosticsRead": {
    costs: Array<OpenApiSchemas["StockSelectionCostSensitivityRead"]>;
    daily: Array<OpenApiSchemas["StockSelectionDiagnosticDayRead"]>;
    hac_lags: number;
    horizon: number;
    inference: Array<OpenApiSchemas["StockSelectionInferenceRead"]>;
    metrics: Array<OpenApiSchemas["StockSelectionDiagnosticMetricRead"]>;
    min_hac_dates: number;
  };
  "StockSelectionExposureRead": {
    dividend_rank_ic: number | null;
    exposure_gap: number;
    low_vol_large_rank_ic: number | null;
    max_drawdown: number;
    model: "frozen" | "deduplicated" | "relative_amount" | "grouped_rank";
    net_return: number;
    rank_ic: number;
    small_cap_share: number;
    top60_precision: number;
    trend_rank_ic: number | null;
    weak_max_drawdown: number;
    weak_net_return: number;
  };
  "StockSelectionForwardAccountRead": {
    blocked_orders: number;
    capacity_basis: "opening_auction" | "lagged_adv_stress";
    fees: number;
    filled_orders: number;
    max_drawdown: number;
    model: string;
    net_return: number;
    valuation_complete: boolean;
  };
  "StockSelectionForwardRankingRead": {
    dates: number;
    model: string;
    pairs: number;
    rank_ic: number | null;
  };
  "StockSelectionForwardRead": {
    message?: string | null;
    report?: OpenApiSchemas["StockSelectionForwardReportRead"] | null;
    state: "available" | "no_data" | "pending" | "failed";
  };
  "StockSelectionForwardReportRead": {
    account: Array<OpenApiSchemas["StockSelectionForwardAccountRead"]>;
    as_of: string;
    blockers: Array<string>;
    frozen_through: string;
    horizon: number;
    observations: number;
    paired_ranking_dates: number;
    ranking: Array<OpenApiSchemas["StockSelectionForwardRankingRead"]>;
    readiness: "collecting" | "execution_unverified" | "review" | "no_increment";
    verified_securities: number;
  };
  "StockSelectionHorizonRead": {
    examples: Array<OpenApiSchemas["StockSelectionHorizonSecurityRead"]>;
    forecasts: number;
    horizon: 60 | 120 | 250;
    last_formation_date: string;
    pairs: number;
    ranked: Array<OpenApiSchemas["StockSelectionHorizonSecurityRead"]>;
    reference_model: "ridge_value_dividend" | "ridge_quality";
    scores: Array<OpenApiSchemas["StockSelectionHorizonScoreRead"]>;
    sections: number;
  };
  "StockSelectionHorizonScoreRead": {
    below_p10_rate: number | null;
    common_rank_ic: number;
    dividend_rank_ic: number | null;
    low_vol_large_rank_ic: number | null;
    model: "momentum" | "ridge_trend" | "ridge_value_dividend" | "trees_value_dividend" | "ridge_quality";
    nonoverlap_periods: number;
    other_rank_ic: number | null;
    rank_ic: number;
    top60_excess_after_cost: number | null;
    trend_rank_ic: number | null;
    weak_rank_ic: number | null;
  };
  "StockSelectionHorizonSecurityRead": {
    expected_return: number;
    name?: string | null;
    rank: number;
    return_p10: number;
    short_rank?: number | null;
    symbol: string;
  };
  "StockSelectionInferenceRead": {
    delta: number | null;
    delta_high: number | null;
    delta_low: number | null;
    max_offset_dates: number;
    max_offset_rank_ic: number | null;
    min_offset_dates: number;
    min_offset_rank_ic: number | null;
    model: "momentum" | "regressor" | "ranker";
    offsets: number;
    rank_ic_high: number | null;
    rank_ic_low: number | null;
    reference: "momentum" | "regressor" | "ranker";
  };
  "StockSelectionOptimizationRead": {
    common_long_last_date: string;
    conclusion: string;
    evidence_notes: Array<string>;
    first_test_date: string;
    horizons: Array<OpenApiSchemas["StockSelectionHorizonRead"]>;
    last_test_date: string;
    long_first_date: string;
    pairs: number;
    rebalances: number;
    sections: number;
    short_models: Array<OpenApiSchemas["StockSelectionExposureRead"]>;
  };
  "StockSelectionPhaseRead": {
    dates: number;
    first_date: string;
    last_date: string;
    refits: Array<OpenApiSchemas["StockSelectionRefitRead"]>;
    scores: Array<OpenApiSchemas["StockRankingMetricRead"]>;
  };
  "StockSelectionRefitRead": {
    features: number;
    first_prediction: string;
    first_training: string;
    last_label_end: string;
    last_prediction: string;
    last_training: string;
    model: "momentum" | "regressor" | "ranker";
    training_dates: number;
    training_rows: number;
  };
  "StockSelectionStudyRead": {
    candidate_features: number;
    history_end: string;
    history_start: string;
    initial_training_years: number;
    primary_model: "regressor" | "ranker";
    rows: number;
    securities: number;
    selected: Array<OpenApiSchemas["StockSelectionCandidateRead"]>;
    sessions: number;
    test: OpenApiSchemas["StockSelectionPhaseRead"];
    test_diagnostics?: OpenApiSchemas["StockSelectionDiagnosticsRead"] | null;
    trials: Array<OpenApiSchemas["StockSelectionTrialRead"]>;
    validation: OpenApiSchemas["StockSelectionPhaseRead"];
    validation_windows?: Array<OpenApiSchemas["StockSelectionWindowRead"]>;
  };
  "StockSelectionTrialRead": {
    candidate: OpenApiSchemas["StockSelectionCandidateRead"];
    screening_rank_ic: number | null;
    validation_rank_ic: number | null;
  };
  "StockSelectionWindowRead": {
    dates: number;
    first_date: string;
    last_date: string;
    last_label_end: string;
    scores: Array<OpenApiSchemas["StockRankingMetricRead"]>;
  };
  "StockThemeMembershipsRead": {
    as_of?: string | null;
    checked_themes?: number;
    configured_themes?: number;
    items?: Array<OpenApiSchemas["StockThemeRead"]>;
    source?: "TuShare";
    status: "loading" | "partial" | "ok" | "unconfigured";
  };
  "StockThemeRead": {
    member_count: number;
    membership_date: string;
    name: string;
    symbol: string;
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
  "StrategyBoardDataRead": {
    earnings?: OpenApiSchemas["EarningsBoardRead"] | null;
    events?: OpenApiSchemas["EventBoardRead"] | null;
    peers?: OpenApiSchemas["PeerBoardRead"] | null;
  };
  "StrategyCertificationRead": {
    blockers: Array<string>;
    can_manage: boolean;
    external_evidence_available: boolean;
    finding: OpenApiSchemas["CertificationFinding"] | null;
    l6_ready: boolean;
    level: "L0" | "L1" | "L2" | "L3" | "L4" | "L5" | "L6";
    registration: OpenApiSchemas["CertificationRegistration"] | null;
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
    relative_returns?: OpenApiSchemas["StrategyRelativeReturns"] | null;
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
  "StrategyEdgeCheck": {
    conclusion_id: string;
    layer: "information_fundamentals" | "statistics_behavior" | "timing_selection" | "risk_execution";
    outcome: "passed" | "failed" | "inconclusive";
  };
  "StrategyEdgeConditions": {
    costs_and_constraints: string;
    execution: string;
    holding_and_exit: string;
    market_environment: string;
    signal: string;
    universe: string;
  };
  "StrategyEdgeHypothesis": {
    benchmark: string;
    checks: Array<OpenApiSchemas["StrategyEdgeCheck"]>;
    conditions: OpenApiSchemas["StrategyEdgeConditions"];
    revenue_source: "enterprise_value_growth" | "information_repricing" | "industry_selection" | "trend_persistence" | "common_factor_recovery" | "idiosyncratic_reversal" | "short_term_behavioral_premium";
  };
  "StrategyEdgeLayerRead": {
    blockers: Array<string>;
    conclusion_title: string | null;
    layer: "information_fundamentals" | "statistics_behavior" | "timing_selection" | "risk_execution";
    outcome: "missing" | "unavailable" | "passed" | "failed" | "inconclusive";
  };
  "StrategyEvidenceAssessment": {
    certification_risk_conclusion_id?: string | null;
    checks: Array<OpenApiSchemas["StrategyEvidenceCheck"]>;
    disposition: "observe" | "candidate";
    edge_hypothesis?: OpenApiSchemas["StrategyEdgeHypothesis"] | null;
    family: "fundamental_revaluation" | "sector_etf_rotation" | "leadership_momentum" | "market_rebound" | "stock_reversal" | "sentiment_events";
    project_id: string;
    reason: string;
    routing_scope?: OpenApiSchemas["StrategyRoutingScope"] | null;
  };
  "StrategyEvidenceCheck": {
    conclusion_id: string;
    outcome: "passed" | "failed" | "inconclusive";
    stage: "independent_replication" | "execution_backtest" | "out_of_sample" | "forward_validation";
  };
  "StrategyEvidenceCommand": {
    certification_risk_conclusion_id?: string | null;
    checks: Array<OpenApiSchemas["StrategyEvidenceCheck"]>;
    disposition: "observe" | "candidate";
    edge_hypothesis?: OpenApiSchemas["StrategyEdgeHypothesis"] | null;
    expected_revision: number;
    family: "fundamental_revaluation" | "sector_etf_rotation" | "leadership_momentum" | "market_rebound" | "stock_reversal" | "sentiment_events";
    project_id: string;
    reason: string;
    routing_scope?: OpenApiSchemas["StrategyRoutingScope"] | null;
  };
  "StrategyEvidenceFinding": {
    check: OpenApiSchemas["StrategyEvidenceCheck"];
    conclusion_version: number;
    evidence_ids: Array<string>;
    title: string;
  };
  "StrategyEvidenceRead": {
    can_review: boolean;
    certification: OpenApiSchemas["StrategyCertificationRead"];
    current: OpenApiSchemas["StrategyEvidenceRevision"] | null;
    edge_layers: Array<OpenApiSchemas["StrategyEdgeLayerRead"]>;
    history: Array<OpenApiSchemas["StrategyEvidenceRevision"]>;
    next_before: number | null;
    revenue_sources_by_family: Record<string, Array<"enterprise_value_growth" | "information_repricing" | "industry_selection" | "trend_persistence" | "common_factor_recovery" | "idiosyncratic_reversal" | "short_term_behavioral_premium">>;
    routing_definitions: Array<OpenApiSchemas["SubStrategyRead"]>;
    stages: Array<OpenApiSchemas["StrategyEvidenceStageRead"]>;
    status: "unreviewed" | "observe" | "candidate" | "candidate_blocked";
  };
  "StrategyEvidenceRevision": {
    artifact_id: string;
    assessment: OpenApiSchemas["StrategyEvidenceAssessment"];
    findings: Array<OpenApiSchemas["StrategyEvidenceFinding"]>;
    project_title: string;
    recorded_at: string;
    recorded_by: string;
    revision: number;
  };
  "StrategyEvidenceStageRead": {
    blockers: Array<string>;
    outcome: "missing" | "unavailable" | "passed" | "failed" | "inconclusive";
    stage: "independent_replication" | "execution_backtest" | "out_of_sample" | "forward_validation";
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
  "StrategyHistoryPoint": {
    date: string;
    detail?: string | null;
    recovery_phase?: "PH0" | "PH1" | "PH2" | "PH3" | "FAIL" | "END" | "none" | "unknown" | null;
    values: Record<string, number | null>;
  };
  "StrategyHistoryRead": {
    end: string;
    events?: Array<OpenApiSchemas["CompanyAnnouncementRead"]>;
    next_before?: string | null;
    points?: Array<OpenApiSchemas["StrategyHistoryPoint"]>;
    scope: "price" | "quotes" | "reports" | "residual" | "quarterly" | "annual" | "peers" | "events" | "market" | "rotation" | "sector" | "theme" | "style" | "sentiment" | "recovery";
    start: string;
    status: "ok" | "partial" | "empty" | "unconfigured" | "permission" | "unavailable";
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
  "StrategyRelativeReturns": {
    mean_baseline_return: string;
    mean_excess_return: string;
    mean_net_return: string;
    observations: number;
  };
  "StrategyResearchRoute": {
    definitions: Array<OpenApiSchemas["SubStrategyRead"]>;
    engine_version: string | null;
    market: "M1" | "M2" | "M3" | "M4" | "M5" | "M0" | "M6" | null;
    market_blocker: "market_data" | "market_confirmation" | "market_risk" | null;
    market_date: string | null;
    market_labels?: Array<"M1" | "M2" | "M3" | "M4" | "M5" | "M0" | "M6">;
    market_risk: "low" | "normal" | "high" | "veto" | "unknown" | null;
    market_status: "loading" | "ok" | "incomplete" | "unconfigured" | "unavailable";
    matrix?: Array<OpenApiSchemas["MarketFitRow"]>;
    mode: "cash" | "research";
    versions: Array<OpenApiSchemas["StrategyRouteVersion"]>;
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
  "StrategyRouteSample": {
    asset_id: string;
    conclusion_id: string;
    distribution: OpenApiSchemas["ResearchReturnDistribution"];
    end: string;
    run_id: string;
    start: string;
  };
  "StrategyRouteVersion": {
    forward?: OpenApiSchemas["StrategyRouteSample"] | null;
    forward_mean_lower?: boolean | null;
    gates?: Record<string, "passed" | "observe" | "pending" | "blocked" | "skipped">;
    id: string;
    market_fit?: "priority" | "observe" | "pause" | null;
    name: string;
    out_of_sample?: OpenApiSchemas["StrategyRouteSample"] | null;
    project_id: string;
    reason: "market_data" | "market_confirmation" | "market_risk" | "market_mismatch" | "matrix_pause" | "matrix_observe" | "version_unavailable" | "evidence_pending" | "missing_sample" | "product_scope" | "different_inputs" | "nonpositive_sample" | "health_evidence_pending" | "research_review";
    review_revision: number;
    scope: OpenApiSchemas["StrategyRoutingScope"];
    title: string;
    version: string;
  };
  "StrategyRoutingScope": {
    markets: Array<"M1" | "M2" | "M3" | "M4" | "M5">;
    sub_strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
  };
  "StrategyVersionRead": {
    artifact_id: string;
    available: boolean;
    enabled: boolean;
    id: string;
    receipt: OpenApiSchemas["StrategyReceipt"];
    revision: number;
  };
  "StrategyWatchAdd": {
    instrument_id: string;
  };
  "StrategyWatchRead": {
    capacity: number;
    strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
    targets: Array<OpenApiSchemas["StrategyWatchTargetRead"]>;
  };
  "StrategyWatchSelection": {
    instrument_id: string;
    strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
  };
  "StrategyWatchTargetRead": {
    eligible: boolean;
    instrument_id: string;
    market: string;
    name: string;
    quote_symbol: string | null;
    symbol: string;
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
  "StudyCell": {
    cohort: string;
    complete: number;
    horizon: number;
    mean_adverse: number | null;
    mean_after_cost: number | null;
    mean_return: number | null;
    median_return: number | null;
    p10_return: number | null;
    p90_return: number | null;
    payoff_ratio: number | null;
    signals: number;
    win_rate: number | null;
  };
  "StyleWindowRead": {
    first_return: number | null;
    second_return: number | null;
    spread: number | null;
  };
  "SubStrategyRead": {
    code: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
    family: "fundamental_revaluation" | "sector_etf_rotation" | "leadership_momentum" | "market_rebound" | "stock_reversal" | "sentiment_events";
    horizon?: string | null;
    horizon_sessions?: Array<number> | null;
    product?: "stock" | "sector_etf" | "broad_market_etf";
    title: string;
    track: "core" | "candidate" | "experimental";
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
  "ThemeCoreRead": {
    absolute_return?: number | null;
    benchmark_return?: number | null;
    breadth: number | null;
    core_excess: number | null;
    core_feedback: number | null;
    direct_strong: number;
    excess: number | null;
    limit_up_ratio: number | null;
    new_strong: number | null;
    turnover_multiplier: number | null;
    turnover_share: number | null;
  };
  "ThemeEventFeedbackRead": {
    ended_on: string | null;
    event_id: string;
    event_score?: number | null;
    evidence_id: string;
    excess_active: number | null;
    first_public_at: string;
    initial_active: number | null;
    initial_feedback_on: string | null;
    initial_median_intraday: number | null;
    judgment_at: string;
    latest_active: number | null;
    latest_feedback_on: string | null;
    latest_median_intraday: number | null;
    latest_share: number | null;
    occurred_at: string;
    pre_event_percentile?: number | null;
    reaction_age?: number | null;
    state: "unverified" | "awaiting_feedback" | "observing" | "spreading" | "negative_feedback" | "falsified" | "exhausted" | "fundamental_review";
    theme: string;
  };
  "ThemeEventInput": {
    cluster_id?: string | null;
    event_id: string;
    evidence_id: string;
    first_public_at: string;
    impact: "unverified" | "short_term" | "material_earnings" | "falsified" | "exhausted";
    known_at: string;
    occurred_at: string;
    rationale: string;
    score?: OpenApiSchemas["EventScoreInput"] | null;
    theme: string;
  };
  "ThemeExpansionRead": {
    member_count: number;
    theme: OpenApiSchemas["SectorStructureRead"];
  };
  "ThemeLinkInput": {
    effective_on: string;
    effective_until?: string | null;
    evidence_id?: string | null;
    known_at: string;
    role?: "core" | "direct" | "indirect" | null;
    symbol: string;
    theme: string;
  };
  "ThemeMeasureRead": {
    active_members: number;
    active_previous: number | null;
    core?: OpenApiSchemas["ThemeCoreRead"] | null;
    known_members: number;
    median_intraday: number | null;
    observed_members: number;
    share: number | null;
    theme: string;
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
  "TrailInput": {
    activation_r: number;
    atr_multiple: number;
  };
  "TrailRead": {
    activated: boolean;
    breach: boolean;
    next_line: number | null;
    previous: number | null;
  };
  "TrainingAttemptPage": {
    items: Array<OpenApiSchemas["TrainingAttemptSummary"]>;
    next_cursor: string | null;
  };
  "TrainingAttemptRead": {
    case_type?: "industry_trend" | "earnings_drift" | "sector_strength" | "leader_trend" | "false_breakout" | "normal_pullback" | "sector_fade" | "recovery_success" | "recovery_failure" | "value_trap" | "limit_up_unfilled" | "limit_down_locked" | "reentry" | "other" | null;
    codes?: Array<"ERR01" | "ERR02" | "ERR03" | "ERR04" | "ERR05" | "ERR06" | "ERR07" | "ERR08" | "ERR09" | "ERR10" | "ERR11" | "ERR12" | "ERR13" | "ERR14" | "ERR15" | "ERR16">;
    current_source_available?: boolean | null;
    id: string;
    judged_at?: string | null;
    judgment?: OpenApiSchemas["TrainingJudgment"] | null;
    origin: "historical" | "demo";
    outcome?: "gain" | "loss" | "flat" | "no_fill" | "unresolved" | null;
    preview: OpenApiSchemas["TrainingPreview"];
    result?: OpenApiSchemas["TrainingOutcomeRead"] | null;
    revealed_at?: string | null;
    review?: OpenApiSchemas["TrainingReview"] | null;
    reviewed_at?: string | null;
    started_at: string;
    state: "awaiting" | "sealed" | "revealed" | "reviewed";
    strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2" | null;
  };
  "TrainingAttemptSummary": {
    case_type?: "industry_trend" | "earnings_drift" | "sector_strength" | "leader_trend" | "false_breakout" | "normal_pullback" | "sector_fade" | "recovery_success" | "recovery_failure" | "value_trap" | "limit_up_unfilled" | "limit_down_locked" | "reentry" | "other" | null;
    codes?: Array<"ERR01" | "ERR02" | "ERR03" | "ERR04" | "ERR05" | "ERR06" | "ERR07" | "ERR08" | "ERR09" | "ERR10" | "ERR11" | "ERR12" | "ERR13" | "ERR14" | "ERR15" | "ERR16">;
    id: string;
    origin: "historical" | "demo";
    outcome?: "gain" | "loss" | "flat" | "no_fill" | "unresolved" | null;
    reviewed_at?: string | null;
    started_at: string;
    state: "awaiting" | "sealed" | "revealed" | "reviewed";
    strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2" | null;
  };
  "TrainingContext": {
    anonymous_excerpt: string;
    case_id: string;
    evidence_id: string;
  };
  "TrainingCoverage": {
    demo_available: number;
    historical: number;
    practiced: number;
    remaining: number;
    strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2";
  };
  "TrainingImport": {
    contexts?: Array<OpenApiSchemas["TrainingContext"]>;
    project_id: string;
    study_id: string;
  };
  "TrainingImportRead": {
    added: number;
    cohort_count: number;
    missing_context: number;
  };
  "TrainingJudgment": {
    confidence: "low" | "medium" | "high";
    failure: string;
    feedback_sessions: number;
    market: "M1" | "M2" | "M3" | "M4" | "M5" | "M0" | "M6";
    sector: string;
    strategy: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2" | "cash";
    thesis: string;
  };
  "TrainingMilestoneRead": {
    attempts?: Array<string>;
    completed_at: string;
    self_review: string;
    stage: "foundation" | "T1" | "T2" | "T3" | "T4" | "T5" | "T6" | "portfolio";
    study?: OpenApiSchemas["TrainingStudySource"] | null;
    submission: string;
    track: "foundations" | "A" | "B" | "C" | "D" | "E" | "F" | "portfolio";
  };
  "TrainingMilestoneSubmit": {
    attempts?: Array<string>;
    self_review: string;
    stage: "foundation" | "T1" | "T2" | "T3" | "T4" | "T5" | "T6" | "portfolio";
    study?: OpenApiSchemas["TrainingStudySource"] | null;
    submission: string;
    track: "foundations" | "A" | "B" | "C" | "D" | "E" | "F" | "portfolio";
  };
  "TrainingOutcomeRead": {
    benchmark: string;
    classification: "gain" | "loss" | "flat" | "no_fill" | "unresolved";
    confirmation_state?: string | null;
    evidence_id?: string | null;
    example_fees?: number | null;
    example_net_return?: number | null;
    execution?: OpenApiSchemas["HoldingExecutionRead"] | null;
    feedback?: Array<OpenApiSchemas["HoldingFeedbackRead"]>;
    formed_at?: string | null;
    horizon: number;
    notes?: string | null;
    prices: Array<OpenApiSchemas["TrainingPrice"]>;
    source?: OpenApiSchemas["TrainingStudySource"] | null;
    symbol?: string | null;
  };
  "TrainingOverview": {
    can_manage: boolean;
    case_target: number;
    coverage: Array<OpenApiSchemas["TrainingCoverage"]>;
    definitions: Array<OpenApiSchemas["SubStrategyRead"]>;
    errors: Record<string, number>;
    milestones: Array<OpenApiSchemas["TrainingMilestoneRead"]>;
    normal_losses: number;
    stages: Array<OpenApiSchemas["TrainingStageRead"]>;
    tracks: Array<OpenApiSchemas["TrainingTrackRead"]>;
  };
  "TrainingPreview": {
    context?: string | null;
    prices: Array<OpenApiSchemas["TrainingPrice"]>;
  };
  "TrainingPrice": {
    index: number;
    session: number;
  };
  "TrainingReview": {
    analysis: string;
    attribution: "supported" | "rule_defect" | "execution" | "market_variance" | "insufficient";
    case_type: "industry_trend" | "earnings_drift" | "sector_strength" | "leader_trend" | "false_breakout" | "normal_pullback" | "sector_fade" | "recovery_success" | "recovery_failure" | "value_trap" | "limit_up_unfilled" | "limit_down_locked" | "reentry" | "other";
    codes?: Array<"ERR01" | "ERR02" | "ERR03" | "ERR04" | "ERR05" | "ERR06" | "ERR07" | "ERR08" | "ERR09" | "ERR10" | "ERR11" | "ERR12" | "ERR13" | "ERR14" | "ERR15" | "ERR16">;
    discipline: "followed" | "violated" | "uncertain";
    improvement: string;
  };
  "TrainingStageRead": {
    code: "foundation" | "T1" | "T2" | "T3" | "T4" | "T5" | "T6" | "portfolio";
    criterion: string;
    task: string;
    title: string;
  };
  "TrainingStart": {
    origin: "historical" | "demo";
    strategy?: "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "C3" | "D1" | "D2" | "E1" | "E2" | "F1" | "F2" | null;
  };
  "TrainingStudySource": {
    project_id: string;
    study_id: string;
  };
  "TrainingTrackRead": {
    code: "foundations" | "A" | "B" | "C" | "D" | "E" | "F" | "portfolio";
    goal: string;
    prior?: Array<"foundations" | "A" | "B" | "C" | "D" | "E" | "F" | "portfolio">;
    stages: Array<"foundation" | "T1" | "T2" | "T3" | "T4" | "T5" | "T6" | "portfolio">;
    title: string;
    topics: string;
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
  "TreasuryContractRead": {
    delivery: string;
    open_interest: number | null;
    settlement: number;
    symbol: string;
    tenor_years: number;
  };
  "TreasuryStructureRead": {
    contracts: Array<OpenApiSchemas["TreasuryContractRead"]>;
    date: string;
    rows: Array<OpenApiSchemas["TreasuryStructureRowRead"]>;
  };
  "TreasuryStructureRowRead": {
    calendar_spread: number | null;
    cash_yield: number | null;
    near: OpenApiSchemas["TreasuryContractRead"] | null;
    next: OpenApiSchemas["TreasuryContractRead"] | null;
    tenor_years: number;
  };
  "TrendStageMarkRead": {
    code: "main_rally" | "main_decline" | "pullback" | "rebound" | "reversal" | "down_continuation" | "second_wave" | "slow_decline" | "uptrend" | "downtrend" | "slow_rise" | "sharp_rally" | "sharp_decline" | "sideways" | "up_continuation" | "high_plateau" | "low_plateau" | "symmetric_triangle" | "ascending_triangle" | "descending_triangle" | "rising_wedge" | "falling_wedge" | "bull_flag" | "bear_flag" | "up_breakout" | "down_breakout" | "false_up_breakout" | "false_down_breakout" | "up_retest" | "down_retest" | "bottoming" | "topping" | "v_reversal" | "double_top" | "double_bottom" | "triple_top" | "triple_bottom" | "head_shoulders_top" | "head_shoulders_bottom";
    confirmed_on: string | null;
    direction: "up" | "down" | "sideways";
    label: string;
    scope: "standard" | "extended";
    started_on: string;
    status: "observing" | "confirmed";
  };
  "TrendStageRuleRead": {
    category: "trend" | "consolidation" | "breakout" | "reversal";
    code: "main_rally" | "main_decline" | "pullback" | "rebound" | "reversal" | "down_continuation" | "second_wave" | "slow_decline" | "uptrend" | "downtrend" | "slow_rise" | "sharp_rally" | "sharp_decline" | "sideways" | "up_continuation" | "high_plateau" | "low_plateau" | "symmetric_triangle" | "ascending_triangle" | "descending_triangle" | "rising_wedge" | "falling_wedge" | "bull_flag" | "bear_flag" | "up_breakout" | "down_breakout" | "false_up_breakout" | "false_down_breakout" | "up_retest" | "down_retest" | "bottoming" | "topping" | "v_reversal" | "double_top" | "double_bottom" | "triple_top" | "triple_bottom" | "head_shoulders_top" | "head_shoulders_bottom";
    description: string;
    label: string;
    rule: string;
    scope: "standard" | "extended";
  };
  "TriggerRead": {
    code: "X1" | "X2" | "X3" | "X4";
    day: string;
    reasons: Array<string>;
  };
  "UptrendForecast": {
    band: "slow" | "moderate" | "fast";
    basis: "stage_speed" | "stage_clearance" | "stage";
    box_hold_probability?: number | null;
    expected_excess: number;
    expected_return: number;
    horizon: number;
    median_return?: number | null;
    observed: number;
    rebound_low_hold_probability?: number | null;
    return_p25?: number | null;
    return_p75?: number | null;
    signal_days: number;
    stage: "confirmed" | "structure_watch" | "pullback" | "breakout_observation" | "breakout_confirmed" | "rebound_observation" | "rebound_confirmed";
    steady_probability: number | null;
  };
  "UptrendForecastCheck": {
    baseline_brier: number | null;
    baseline_return_mae: number | null;
    brier: number | null;
    horizon: number;
    observed: number;
    return_mae: number | null;
    signal_days: number;
  };
  "UptrendOutcomeSummary": {
    box_hold_rate?: number | null;
    events: number;
    group: "all" | "confirmed" | "structure_watch" | "pullback" | "breakout_observation" | "breakout_confirmed" | "rebound_observation" | "rebound_confirmed";
    horizon: number;
    mature: number;
    mean_excess: number | null;
    mean_return: number | null;
    median_drawdown: number | null;
    median_return: number | null;
    observed: number;
    positive_rate: number | null;
    rebound_low_hold_rate?: number | null;
    signal_days: number;
    steady_rate: number | null;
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
  "VolumeCombinationRuleRead": {
    code: "gain_up" | "dry_up" | "gain_down" | "dry_down" | "gain_flat" | "dry_flat";
    high: string;
    label: string;
    low: string;
    middle: string;
  };
  "VolumeContextRead": {
    amount_agrees: boolean | null;
    combination: "gain_up" | "dry_up" | "gain_down" | "dry_down" | "gain_flat" | "dry_flat" | null;
    combination_label: string | null;
    efficiency: number | null;
    interpretation: string | null;
    location: number | null;
    movement_in_ranges: number | null;
    price_return: number | null;
    range_high: number | null;
    range_low: number | null;
    region: "low" | "middle" | "high" | null;
    return_basis: "previous_close" | "open" | null;
    setups: Array<OpenApiSchemas["VolumeSetupRead"]>;
    trend: "up" | "range" | "down" | null;
  };
  "VolumePriceContextRulesRead": {
    classification: string;
    combinations: Array<OpenApiSchemas["VolumeCombinationRuleRead"]>;
    position: string;
    setups: Array<OpenApiSchemas["VolumeSetupRuleRead"]>;
    trend: string;
  };
  "VolumePriceMarketBackgroundRead": {
    breadth20: number | null;
    market: "M0" | "M1" | "M2" | "M3" | "M4" | "M5" | "M6";
    risk: "low" | "normal" | "high" | "veto" | "unknown";
    trade_date: string;
  };
  "VolumePricePointRead": {
    analysis?: OpenApiSchemas["VolumeContextRead"] | null;
    baseline_count: number;
    observing: boolean;
    percentile_count: number;
    previous_relative_volume: number | null;
    relative_amount: number | null;
    relative_volume: number | null;
    tags: Array<OpenApiSchemas["VolumePriceTagRead"]>;
    typical_range: number | null;
    volume_percentile: number | null;
  };
  "VolumePriceRange": {
    high: number;
    low: number;
    position: number;
  };
  "VolumePriceRuleRead": {
    code: "expanded" | "contracted" | "surge" | "high_extreme" | "low_extreme" | "double" | "stack" | "stall" | "up" | "down" | "rejection" | "recovery";
    description: string;
    label: string;
    rule: string;
  };
  "VolumePriceTagRead": {
    code: "expanded" | "contracted" | "surge" | "high_extreme" | "low_extreme" | "double" | "stack" | "stall" | "up" | "down" | "rejection" | "recovery";
    label: string;
  };
  "VolumeSetupRead": {
    code: "cool_revival" | "range_breakout" | "range_breakdown" | "low_recovery" | "high_stall";
    invalidation_price: number;
    label: string;
    resolved_after: number | null;
    status: "forming" | "watching" | "confirmed" | "failed" | "expired" | "interrupted";
  };
  "VolumeSetupRuleRead": {
    code: "cool_revival" | "range_breakout" | "range_breakdown" | "low_recovery" | "high_stall";
    confirmation: string;
    label: string;
    rule: string;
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
    display_name?: string | null;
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
    stock_display_names?: Record<string, unknown>;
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
  "WeeklyPullback": {
    close_to_support: number;
    long_trend_from?: string | null;
    long_trend_median_gain?: number | null;
    long_trend_return?: number | null;
    long_trend_shape?: "up" | "range" | null;
    long_trend_weeks?: number | null;
    pe_ttm?: number | null;
    pullback: number;
    rising_weeks: number;
    stage: "observation" | "confirmed";
    support_period: 20 | 60;
    touch_sessions_ago: number;
    week_from: string;
    week_to: string;
    weekly_drawdown: number;
    weekly_efficiency: number;
    weekly_ma10_to_ma20: number;
    weekly_ma5_to_ma10: number;
    weekly_return: number;
    weeks: number;
  };
  "YieldFrameRead": {
    date: string;
    points: Array<OpenApiSchemas["YieldPointRead"]>;
  };
  "YieldPointRead": {
    months: number;
    value: number;
  };
};
