import type { FactorParameters } from "@/features/factors/factor-catalog-query";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson } from "./core";

export const fetchFactorCatalog = (token: string, signal?: AbortSignal) =>
  getJson<OpenApiSchemas["FactorCatalogRead"]>("/api/v1/quant/factors?research_inputs=true", token, signal);

export function fetchFactorDetail(token: string, name: string, signal?: AbortSignal, selection?: FactorParameters) {
  const params = new URLSearchParams();
  if (selection?.window) params.set("window", selection.window);
  if (selection?.valueTransform) params.set("value_transform", selection.valueTransform);
  const path = `/api/v1/quant/factors/${encodeURIComponent(name)}`;
  return getJson<OpenApiSchemas["FactorDetailRead"]>(params.size ? `${path}?${params}` : path, token, signal);
}

type PublicationKind = OpenApiSchemas["FactorPublicationSummary"]["kind"];

export const fetchFactorPublications = (token: string, kind: PublicationKind, subject?: string, signal?: AbortSignal) =>
  getJson<OpenApiSchemas["FactorPublicationSummary"][]>(
    `/api/v1/data/factor-publications/${kind}${subject ? `?subject=${encodeURIComponent(subject)}` : ""}`,
    token, signal,
  );

export const fetchFactorPublication = (token: string, kind: PublicationKind, id: string, signal?: AbortSignal) =>
  getJson<OpenApiSchemas["FactorPublicationDetail"]>(
    `/api/v1/data/factor-publications/${kind}/${encodeURIComponent(id)}`,
    token, signal,
  );

export function fetchFactorPreview(token: string, definition: string,
  selection: OpenApiSchemas["FactorPreviewSelectionCreate"] = {}, signal?: AbortSignal) {
  const timeout = AbortSignal.timeout(15_000);
  return postJson<OpenApiSchemas["FactorResearchRead"], OpenApiSchemas["FactorPreviewSelectionCreate"]>(
    `/api/v1/data/factor-previews/${encodeURIComponent(definition)}`, selection, token, undefined,
    signal ? AbortSignal.any([signal, timeout]) : timeout,
  );
}

export const fetchFactorLifecycles = (token: string, definition: string, signal?: AbortSignal) =>
  getJson<OpenApiSchemas["FactorLifecycleListRead"]>(
    `/api/v1/data/factor-lifecycles/${encodeURIComponent(definition)}`, token, signal,
  );
