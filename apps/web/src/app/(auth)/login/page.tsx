import { AuthShell } from "@/components/layout/auth-shell";
import { LoginForm } from "@/features/auth/login-form";

export default function LoginPage() {
  return (
    <AuthShell
      alternateHref="/register"
      alternateLabel="Create account"
      description="Sign in to review portfolio status, pending risk checks, and trading decisions."
      title="Sign in"
    >
      <LoginForm />
    </AuthShell>
  );
}
