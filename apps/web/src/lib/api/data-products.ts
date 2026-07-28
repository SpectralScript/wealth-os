import type {
  DataPipelineRunCreate,
  DataPipelineLineageRead,
  DataPipelineRunRead,
  DataProductWorkspaceRead,
} from "@/types/data-products";

import { getJson, postJson } from "./core";

export function fetchDataProductWorkspace(
  accessToken: string | null | undefined,
): Promise<DataProductWorkspaceRead> {
  return getJson<DataProductWorkspaceRead>("/api/v1/data/product-workspace", accessToken);
}

export function fetchDataPipelineLineage(
  accessToken: string,
  pipelineRunId: string,
): Promise<DataPipelineLineageRead> {
  return getJson<DataPipelineLineageRead>(
    `/api/v1/data/pipeline-runs/${encodeURIComponent(pipelineRunId)}/lineage`,
    accessToken,
  );
}

export function createDataProductRun(
  accessToken: string,
  productCode: string,
  payload: DataPipelineRunCreate,
  idempotencyKey: string,
): Promise<DataPipelineRunRead> {
  return postJson<DataPipelineRunRead, DataPipelineRunCreate>(
    `/api/v1/data/products/${encodeURIComponent(productCode)}/runs`,
    payload,
    accessToken,
    { "Idempotency-Key": idempotencyKey },
  );
}
