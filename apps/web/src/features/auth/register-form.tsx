"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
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
      <Field>
        <FieldLabel htmlFor="register-display-name">显示名称</FieldLabel>
        <Input
          autoComplete="name"
          id="register-display-name"
          name="display_name"
          onChange={(event) => setDisplayName(event.target.value)}
          required
          value={displayName}
        />
      </Field>
      <Field>
        <FieldLabel htmlFor="register-email">邮箱</FieldLabel>
        <Input
          autoComplete="email"
          id="register-email"
          name="email"
          onChange={(event) => setEmail(event.target.value)}
          required
          type="email"
          value={email}
        />
      </Field>
      <Field>
        <FieldLabel htmlFor="register-password">密码</FieldLabel>
        <Input
          aria-describedby="register-password-help"
          autoComplete="new-password"
          id="register-password"
          minLength={10}
          name="password"
          onChange={(event) => setPassword(event.target.value)}
          required
          type="password"
          value={password}
        />
        <FieldDescription id="register-password-help">
          至少 10 位，建议同时包含大小写字母、数字和符号。
        </FieldDescription>
      </Field>
    </CredentialsForm>
  );
}
