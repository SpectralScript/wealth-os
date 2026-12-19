"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { InputField } from "@/components/ui/input-field";
import { login } from "@/lib/api/auth";

import { CredentialsForm } from "./credentials-form";
import { useSession } from "./session-context";
import { getPostLoginPath } from "./session-navigation";

export function LoginForm() {
  const router = useRouter();
  const { signIn } = useSession();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit() {
    setError(null);
    setIsSubmitting(true);

    try {
      const response = await login({ email, password });
      signIn(response);
      const nextPath = getPostLoginPath(new URLSearchParams(window.location.search).get("next"));
      router.replace(nextPath);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "登录失败。");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <CredentialsForm submitLabel="登录" pendingLabel="正在登录…" pending={isSubmitting} error={error} onSubmit={handleSubmit}>
      <InputField label="邮箱"
        autoComplete="email"
        id="login-email"
        name="email"
        onChange={(event) => setEmail(event.target.value)}
        required
        type="email"
        value={email}
      />
      <InputField label="密码"
        autoComplete="current-password"
        id="login-password"
        name="password"
        onChange={(event) => setPassword(event.target.value)}
        required
        type="password"
        value={password}
      />
    </CredentialsForm>
  );
}
