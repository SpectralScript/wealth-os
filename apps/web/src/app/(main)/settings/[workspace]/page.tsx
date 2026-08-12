import { notFound } from "next/navigation";

import SettingsPage from "../page";

const settingsWorkspaces = new Set([
  "overview",
  "account-security",
  "trading-access",
  "connections",
  "system",
]);

export default async function SettingsWorkspacePage({
  params,
}: {
  params: Promise<{ workspace: string }>;
}) {
  const { workspace } = await params;
  if (!settingsWorkspaces.has(workspace)) {
    notFound();
  }

  return <SettingsPage />;
}
