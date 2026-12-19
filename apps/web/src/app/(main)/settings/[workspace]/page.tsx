import { notFound } from "next/navigation";

import { foundationModuleDefinitions, workspaceMetadata } from "@/components/layout/foundation-modules";
import { SettingsStatusWorkspace } from "@/features/settings/settings-status-workspace";
import { ModuleFoundationWorkspace } from "@/features/foundation/module-foundation-workspace";

export const generateMetadata = workspaceMetadata("settings");

export default async function SettingsWorkspacePage({
  params,
}: {
  params: Promise<{ workspace: string }>;
}) {
  const { workspace } = await params;
  if (!foundationModuleDefinitions.settings.workspaces.some((item) => item.value === workspace)) {
    notFound();
  }

  if (workspace === "security" || workspace === "activity" || workspace === "backups") {
    return <SettingsStatusWorkspace workspace={workspace} />;
  }
  return <ModuleFoundationWorkspace activeWorkspace={workspace} moduleKey="settings" />;
}
