import { redirect } from "next/navigation";

import { legacyRedirectTargets } from "../legacy-redirects";

export default function StrategiesPage() {
  redirect(legacyRedirectTargets.strategies);
}
