import { AuthShell } from "@/components/layout/auth-shell";
import { RegisterForm } from "@/features/auth/register-form";

export default function RegisterPage() {
  return (
    <AuthShell
      alternateHref="/login"
      alternateLabel="Sign in"
      description="Create the first local account for this personal trading system."
      title="Create account"
    >
      <RegisterForm />
    </AuthShell>
  );
}
