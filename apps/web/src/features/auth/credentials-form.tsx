"use client";

import { useSyncExternalStore, type FormEventHandler, type ReactNode } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { FieldGroup, FieldSet } from "@/components/ui/field";

const subscribe = () => () => {};
const readyOnClient = () => true;
const readyOnServer = () => false;

export function CredentialsForm({ children, error, pending, submitLabel, pendingLabel, onSubmit }: {
  children: ReactNode;
  error: string | null;
  pending: boolean;
  submitLabel: string;
  pendingLabel: string;
  onSubmit: FormEventHandler<HTMLFormElement>;
}) {
  const ready = useSyncExternalStore(subscribe, readyOnClient, readyOnServer);
  return (
    <form
      className="flex flex-col gap-5"
      method="post"
      onSubmit={(event) => {
        event.preventDefault();
        if (ready && !pending) onSubmit(event);
      }}
    >
      <FieldSet disabled={!ready || pending}>
        <FieldGroup className="gap-4">{children}</FieldGroup>
      </FieldSet>
      {error ? <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert> : null}
      <Button disabled={!ready || pending} type="submit">{pending ? pendingLabel : submitLabel}</Button>
    </form>
  );
}
