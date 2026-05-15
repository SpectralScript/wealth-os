import { AuthShell } from "@/components/layout/auth-shell";
import { RegisterForm } from "@/features/auth/register-form";

export default function RegisterPage() {
  return (
    <AuthShell
      alternateHref="/login"
      alternateLabel="登录"
      description="为这个个人交易系统创建第一个本地账号。"
      title="创建账号"
    >
      <RegisterForm />
    </AuthShell>
  );
}
