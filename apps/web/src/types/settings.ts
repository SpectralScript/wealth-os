import type { SessionRead, UserRead } from "./auth";
import type { BrokerStatusRead } from "./broker";
import type { SystemStatusResponse } from "./system";

export type SettingsSummaryRead = {
  active_account_count: number;
  broker_connection_count: number;
  active_session_count: number;
  system_issue_count: number;
  emergency_stop_active: boolean;
  live_trading_enabled: boolean;
};

export type SettingsAccountRead = {
  id: string;
  portfolio_id: string;
  portfolio_name: string;
  name: string;
  account_type: string;
  currency: string;
  cash_balance: string;
  available_cash: string;
  created_at: string;
  updated_at: string;
};

export type SettingsOverviewRead = {
  projection_version?: "v1";
  cache_key?: string;
  as_of?: string;
  findings?: string[];
  user: UserRead;
  summary: SettingsSummaryRead;
  accounts: SettingsAccountRead[];
  broker_status: BrokerStatusRead;
  sessions: SessionRead[];
  system_status: SystemStatusResponse;
};
