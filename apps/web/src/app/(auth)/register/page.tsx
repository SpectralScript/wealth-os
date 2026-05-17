import { AuthShell } from "@/components/layout/auth-shell";
import { RegisterForm } from "@/features/auth/register-form";

export default function RegisterPage() {
  return (
    <AuthShell
      alternateHref="/login"
      alternateLabel="登录"
      description="创建你的本地投资账户，用于保存自选股、组合和复盘记录。"
      title="创建账号"
    >
      <RegisterForm />
    </AuthShell>
  );
}
