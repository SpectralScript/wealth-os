import { redirect } from "next/navigation";

import { legacyRedirectTargets } from "../legacy-redirects";

export default function WatchlistsPage() {
  redirect(legacyRedirectTargets.watchlists);
}
