import { AuthShell } from "@/components/layout/auth-shell";
import { LoginForm } from "@/features/auth/login-form";

export const metadata = { title: "登录" };

export default function LoginPage() {
  return (
    <AuthShell
      alternateHref="/register"
      alternateLabel="创建账号"
      title="登录"
    >
      <LoginForm />
    </AuthShell>
  );
}
