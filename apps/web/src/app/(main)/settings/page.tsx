import { Suspense } from "react";

import { SettingsWorkflow } from "./settings-workflow";

export default function SettingsPage() {
  return (
    <Suspense fallback={null}>
      <SettingsWorkflow />
    </Suspense>
  );
}
