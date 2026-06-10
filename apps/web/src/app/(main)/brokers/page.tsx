import { redirectLegacyPage } from "../legacy-redirect-page";

export const dynamic = "force-dynamic";

export default function BrokersPage() {
  redirectLegacyPage("brokers");
}
