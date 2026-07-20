import type { RiskSnapshotCreate, RiskSnapshotRead } from "@/types/risk";

import { postJson } from "./core";

export function createRiskSnapshot(
  accessToken: string,
  payload: RiskSnapshotCreate,
): Promise<RiskSnapshotRead> {
  return postJson<RiskSnapshotRead, RiskSnapshotCreate>(
    "/api/v1/risk/snapshots",
    payload,
    accessToken,
  );
}
