import { redirect } from "next/navigation";

import { legacyRedirectTargets } from "../legacy-redirects";

export default function PerformancePage() {
  redirect(legacyRedirectTargets.performance);
}
