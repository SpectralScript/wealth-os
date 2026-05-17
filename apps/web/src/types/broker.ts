export type BrokerScopeType = "global" | "portfolio" | "adapter";
export type BrokerSwitchCode = "emergency_stop";
export type BrokerSelector = "*" | "simulated" | "paper" | "live";
export type BrokerEnvironmentSelector = "*" | "sandbox" | "production";

export type BrokerConnectionRead = {
  id: string;
  broker_type: string;
  environment: string;
  display_name: string;
  status: string;
  capabilities: Record<string, unknown>;
  last_synced_at: string | null;
  created_at: string;
  updated_at: string;
};

export type BrokerSafetySwitchRead = {
  id: string;
  portfolio_id: string | null;
  scope_type: BrokerScopeType;
  scope_id: string;
  broker_type: BrokerSelector;
  environment: BrokerEnvironmentSelector;
  switch_code: BrokerSwitchCode;
  is_active: boolean;
  reason: string | null;
  activated_at: string | null;
  deactivated_at: string | null;
  created_at: string;
  updated_at: string;
};

export type BrokerStatusRead = {
  live_trading_enabled: boolean;
  emergency_stop_active: boolean;
  connections: BrokerConnectionRead[];
  safety_switches: BrokerSafetySwitchRead[];
};
