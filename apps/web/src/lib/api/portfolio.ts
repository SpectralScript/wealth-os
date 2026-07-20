import type {
  PortfolioAccountCreate,
  PortfolioAccountRead,
  PortfolioRead,
  PortfolioSetupCreate,
  PortfolioSetupRead,
} from "@/types/portfolio";

import { getJson, postJson } from "./core";

export function fetchPortfolios(
  accessToken: string | null | undefined,
): Promise<PortfolioRead[]> {
  return getJson<PortfolioRead[]>("/api/v1/portfolios", accessToken);
}

export function createPortfolioAccount(
  accessToken: string,
  portfolioId: string,
  payload: PortfolioAccountCreate,
): Promise<PortfolioAccountRead> {
  return postJson<PortfolioAccountRead, PortfolioAccountCreate>(
    `/api/v1/portfolios/${encodeURIComponent(portfolioId)}/accounts`,
    payload,
    accessToken,
  );
}

export function createPortfolioSetup(
  accessToken: string,
  payload: PortfolioSetupCreate,
): Promise<PortfolioSetupRead> {
  return postJson<PortfolioSetupRead, PortfolioSetupCreate>(
    "/api/v1/portfolios",
    payload,
    accessToken,
  );
}
