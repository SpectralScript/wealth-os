import { AuthShell } from "@/components/layout/auth-shell";
import { LoginForm } from "@/features/auth/login-form";

export default function LoginPage() {
  return (
    <AuthShell
      alternateHref="/register"
      alternateLabel="创建账号"
      description="登录后查看组合状态、待处理风控检查和交易决策。"
      title="登录"
    >
      <LoginForm />
    </AuthShell>
  );
}
