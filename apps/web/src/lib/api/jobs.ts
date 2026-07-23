import type { JobRunRead } from "@/types/job";

import { postJson } from "./core";

export function cancelJobRun(accessToken: string, jobId: string): Promise<JobRunRead> {
  return postJson<JobRunRead, Record<string, never>>(
    `/api/v1/jobs/${encodeURIComponent(jobId)}/cancel`,
    {},
    accessToken,
  );
}
