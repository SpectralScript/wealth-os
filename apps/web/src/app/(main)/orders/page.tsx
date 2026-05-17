import { redirect } from "next/navigation";

import { legacyRedirectTargets } from "../legacy-redirects";

export default function OrdersPage() {
  redirect(legacyRedirectTargets.orders);
}
