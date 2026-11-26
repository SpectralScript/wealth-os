import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson } from "./core";

export const fetchFactorCatalog = (token: string, signal?: AbortSignal) =>
  getJson<OpenApiSchemas["FactorCatalogRead"]>("/api/v1/quant/factors", token, signal);

export const fetchFactorDetail = (token: string, name: string, signal?: AbortSignal) =>
  getJson<OpenApiSchemas["FactorDetailRead"]>(
    `/api/v1/quant/factors/${encodeURIComponent(name)}`,
    token,
    signal,
  );
