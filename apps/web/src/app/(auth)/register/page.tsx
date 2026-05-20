import { AuthShell } from "@/components/layout/auth-shell";
import { RegisterForm } from "@/features/auth/register-form";

export default function RegisterPage() {
  return (
    <AuthShell
      alternateHref="/login"
      alternateLabel="登录"
      description="创建本地投资账户，用于保存标的观察、账户记录和复盘内容。"
      title="创建账号"
    >
      <RegisterForm />
    </AuthShell>
  );
}
