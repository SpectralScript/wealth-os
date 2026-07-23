"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { register } from "@/lib/api/auth";

import { useSession } from "./session-context";

export function RegisterForm() {
  const router = useRouter();
  const { signIn } = useSession();
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setIsSubmitting(true);

    try {
      const response = await register({
        display_name: displayName,
        email,
        password,
      });
      signIn(response);
      router.replace("/dashboard");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "注册失败。");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <Card className="bg-card/95 shadow-panel">
      <CardContent className="p-6">
        <form className="flex flex-col gap-4" onSubmit={handleSubmit}>
          <FieldGroup>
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
              <p className="text-xs leading-5 text-muted-foreground" id="register-password-help">
                至少 10 位，建议同时包含大小写字母、数字和符号。
              </p>
            </Field>
          </FieldGroup>
          {error ? (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          ) : null}
          <Button disabled={isSubmitting} type="submit">
            {isSubmitting ? "正在创建账号..." : "创建账号"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
