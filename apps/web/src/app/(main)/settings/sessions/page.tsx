import { MainShell } from "@/components/layout/main-shell";
import { SessionManagement } from "@/features/auth/session-management";

export default function SessionsPage() {
  return (
    <MainShell>
      <SessionManagement />
    </MainShell>
  );
}
