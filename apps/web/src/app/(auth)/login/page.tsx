import { AuthShell } from "@/components/layout/auth-shell";
import { LoginForm } from "@/features/auth/login-form";

export default function LoginPage() {
  return (
    <AuthShell
      alternateHref="/register"
      alternateLabel="创建账号"
      description="登录后查看账户与持仓、风控提醒、交易计划和复盘记录。"
      title="登录"
    >
      <LoginForm />
    </AuthShell>
  );
}
