import { redirect } from "next/navigation";

import { legacyRedirectTargets } from "../legacy-redirects";

export const dynamic = "force-dynamic";

export default function InstrumentsPage() {
  redirect(legacyRedirectTargets.instruments);
}
