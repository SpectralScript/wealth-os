export type UserRead = {
  id: string;
  email: string;
  display_name: string;
  is_active: boolean;
  roles: string[];
  role_names: string[];
};

export type TokenResponse = {
  access_token: string;
  refresh_token: string;
  token_type: "bearer";
  user: UserRead;
};

export type LoginRequest = {
  email: string;
  password: string;
};

export type RegisterRequest = LoginRequest & {
  display_name: string;
};

export type RefreshRequest = {
  refresh_token: string;
};

export type LogoutRequest = RefreshRequest;

export type LogoutResponse = {
  revoked: boolean;
  message: string;
};

export type SessionRead = {
  id: string;
  refresh_token_hint: string;
  user_agent: string | null;
  ip_address: string | null;
  created_at: string;
  last_used_at: string;
  expires_at: string;
  revoked_at: string | null;
};
