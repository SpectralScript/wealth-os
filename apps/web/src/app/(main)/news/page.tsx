import { redirect } from "next/navigation";

import { legacyRedirectTargets } from "../legacy-redirects";

export default function NewsPage() {
  redirect(legacyRedirectTargets.news);
}
