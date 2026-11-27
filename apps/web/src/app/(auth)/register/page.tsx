import { AuthShell } from "@/components/layout/auth-shell";
import { RegisterForm } from "@/features/auth/register-form";

export const metadata = { title: "创建账号" };

export default function RegisterPage() {
  return (
    <AuthShell
      alternateHref="/login"
      alternateLabel="登录"
      title="创建账号"
    >
      <RegisterForm />
    </AuthShell>
  );
}
