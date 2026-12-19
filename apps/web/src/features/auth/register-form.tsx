"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { InputField } from "@/components/ui/input-field";
import { register } from "@/lib/api/auth";

import { CredentialsForm } from "./credentials-form";
import { useSession } from "./session-context";

export function RegisterForm() {
  const router = useRouter();
  const { signIn } = useSession();
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit() {
    setError(null);
    setIsSubmitting(true);

    try {
      const response = await register({
        display_name: displayName,
        email,
        password,
      });
      signIn(response);
      router.replace("/home");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "注册失败。");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <CredentialsForm submitLabel="创建账号" pendingLabel="正在创建账号…" pending={isSubmitting} error={error} onSubmit={handleSubmit}>
      <InputField label="显示名称"
        autoComplete="name"
        id="register-display-name"
        name="display_name"
        onChange={(event) => setDisplayName(event.target.value)}
        required
        value={displayName}
      />
      <InputField label="邮箱"
        autoComplete="email"
        id="register-email"
        name="email"
        onChange={(event) => setEmail(event.target.value)}
        required
        type="email"
        value={email}
      />
      <InputField label="密码"
        description="至少 10 位，建议同时包含大小写字母、数字和符号。"
        autoComplete="new-password"
        id="register-password"
        minLength={10}
        name="password"
        onChange={(event) => setPassword(event.target.value)}
        required
        type="password"
        value={password}
      />
    </CredentialsForm>
  );
}
