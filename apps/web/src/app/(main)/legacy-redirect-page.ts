import { redirect } from "next/navigation";

import { getLegacyRedirectTarget, type LegacyRedirectKey } from "./legacy-redirects";

export function redirectLegacyPage(key: LegacyRedirectKey): never {
  redirect(getLegacyRedirectTarget(key));
}
