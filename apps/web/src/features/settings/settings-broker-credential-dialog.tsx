"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
import { useNotifications } from "@/components/ui/notification";
import { StatusPill } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  fetchBrokerCredentials,
  rewrapBrokerCredentials,
  revokeBrokerCredential,
  saveBrokerCredential,
} from "@/lib/api/broker";
import type {
  BrokerConnectionRead,
  BrokerCredentialRead,
} from "@/types/broker";

import { formatDateTime } from "./settings-format";

type SettingsBrokerCredentialDialogProps = {
  accessToken: string;
  canManage: boolean;
  connection: BrokerConnectionRead;
};

type LoadState =
  | { status: "idle"; error?: undefined }
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

export function SettingsBrokerCredentialDialog({
  accessToken,
  canManage,
  connection,
}: SettingsBrokerCredentialDialogProps) {
  const { notify } = useNotifications();
  const secretInputRef = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [credentials, setCredentials] = useState<BrokerCredentialRead[]>([]);
  const [state, setState] = useState<LoadState>({ status: "idle" });
  const [keyName, setKeyName] = useState("");
  const [secretValue, setSecretValue] = useState("");
  const [isSaving, setIsSaving] = useState(false);
  const [isRewrapping, setIsRewrapping] = useState(false);
  const [credentialToRevoke, setCredentialToRevoke] =
    useState<BrokerCredentialRead | null>(null);
  const [revokingId, setRevokingId] = useState<string | null>(null);

  const loadCredentials = useCallback(async () => {
    setState({ status: "loading" });
    try {
      const snapshot = await fetchBrokerCredentials(accessToken, connection.id);
      setCredentials(snapshot);
      setState({ status: "ready" });
    } catch (error: unknown) {
      setState({
        status: "error",
        error: error instanceof Error ? error.message : "券商凭证元数据加载失败。",
      });
    }
  }, [accessToken, connection.id]);

  useEffect(() => {
    if (open) {
      void loadCredentials();
    }
  }, [loadCredentials, open]);

  function handleOpenChange(nextOpen: boolean) {
    setOpen(nextOpen);
    if (!nextOpen) {
      setKeyName("");
      setSecretValue("");
      setCredentialToRevoke(null);
    }
  }

  async function handleSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canManage || !keyName.trim() || !secretValue) {
      return;
    }
    setIsSaving(true);
    try {
      const saved = await saveBrokerCredential(accessToken, connection.id, {
        key_name: keyName.trim(),
        secret_value: secretValue,
      });
      setKeyName("");
      await loadCredentials();
      notify({
        message:
          saved.secret_version > 1
            ? `${saved.key_name} 已完成第 ${saved.secret_version} 版轮换。`
            : `${saved.key_name} 已加密保存。`,
        variant: "success",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "券商凭证保存失败。",
        variant: "error",
      });
    } finally {
      setSecretValue("");
      setIsSaving(false);
    }
  }

  async function handleRewrap() {
    if (!canManage) {
      return;
    }
    setIsRewrapping(true);
    try {
      const result = await rewrapBrokerCredentials(accessToken, connection.id);
      await loadCredentials();
      notify({
        message:
          result.rewrapped_count > 0
            ? `${result.rewrapped_count} 个凭证已切换到主密钥 ${result.key_version}。`
            : `凭证已全部使用主密钥 ${result.key_version}。`,
        variant: "success",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "主密钥重包裹失败。",
        variant: "error",
      });
    } finally {
      setIsRewrapping(false);
    }
  }

  async function handleRevoke() {
    if (!canManage || !credentialToRevoke) {
      return;
    }
    setRevokingId(credentialToRevoke.id);
    try {
      await revokeBrokerCredential(
        accessToken,
        connection.id,
        credentialToRevoke.id,
      );
      notify({
        message: `${credentialToRevoke.key_name} 已吊销，密文已清除。`,
        variant: "success",
      });
      setCredentialToRevoke(null);
      await loadCredentials();
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "券商凭证吊销失败。",
        variant: "error",
      });
    } finally {
      setRevokingId(null);
    }
  }

  function startRotation(credential: BrokerCredentialRead) {
    setCredentialToRevoke(null);
    setKeyName(credential.key_name);
    requestAnimationFrame(() => secretInputRef.current?.focus());
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogTrigger asChild>
        <Button size="sm" variant="outline">
          {canManage ? "管理凭证" : "查看凭证"}
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[88vh] max-w-4xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>券商凭证</DialogTitle>
          <DialogDescription>
            {connection.display_name} · 仅显示掩码和版本元数据，凭证明文保存后不可查看。
          </DialogDescription>
        </DialogHeader>

        <Alert>
          <AlertTitle>秘密最小暴露</AlertTitle>
          <AlertDescription>
            凭证只在提交时进入加密服务；页面、API 响应和审计记录均不会返回明文或密文。
          </AlertDescription>
        </Alert>

        {state.status === "loading" ? (
          <LoadingState>正在加载券商凭证元数据...</LoadingState>
        ) : null}
        {state.status === "error" ? (
          <Alert className="border-danger/25 text-danger">
            <AlertDescription>{state.error}</AlertDescription>
          </Alert>
        ) : null}
        {state.status === "ready" ? (
          credentials.length > 0 ? (
            <Table className="block md:table">
              <TableHeader className="hidden md:table-header-group">
                <TableRow>
                  <TableHead>凭证</TableHead>
                  <TableHead>状态</TableHead>
                  <TableHead>版本</TableHead>
                  <TableHead>主密钥</TableHead>
                  <TableHead>最近变化</TableHead>
                  <TableHead className="text-right">操作</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody className="block md:table-row-group">
                {credentials.map((credential) => (
                  <TableRow
                    className="grid gap-3 py-4 first:pt-0 md:table-row md:py-0"
                    key={credential.id}
                  >
                    <TableCell className="block p-0 md:table-cell md:p-4">
                      <p className="font-medium text-foreground">
                        {credential.key_name}
                      </p>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {credential.secret_hint}
                      </p>
                    </TableCell>
                    <TableCell className="flex items-center justify-between p-0 md:table-cell md:p-4">
                      <span className="text-xs text-muted-foreground md:hidden">
                        状态
                      </span>
                      <span>
                        <StatusPill
                          tone={credential.status === "active" ? "ok" : "neutral"}
                        >
                          {credential.status === "active" ? "启用" : "已吊销"}
                        </StatusPill>
                      </span>
                    </TableCell>
                    <TableCell className="flex items-center justify-between p-0 md:table-cell md:p-4">
                      <span className="text-xs text-muted-foreground md:hidden">
                        凭证版本
                      </span>
                      <span>第 {credential.secret_version} 版</span>
                    </TableCell>
                    <TableCell className="flex items-center justify-between p-0 md:table-cell md:p-4">
                      <span className="text-xs text-muted-foreground md:hidden">
                        主密钥
                      </span>
                      <span>
                        {credential.key_version ??
                          encryptionVersionText(credential)}
                      </span>
                    </TableCell>
                    <TableCell className="flex items-center justify-between p-0 md:table-cell md:p-4">
                      <span className="text-xs text-muted-foreground md:hidden">
                        最近变化
                      </span>
                      <span>
                        {formatDateTime(
                          credential.rotated_at ??
                            credential.rewrapped_at ??
                            credential.updated_at,
                        )}
                      </span>
                    </TableCell>
                    <TableCell className="block p-0 md:table-cell md:p-4">
                      {canManage && credential.status === "active" ? (
                        <div className="grid grid-cols-2 gap-2 md:flex md:justify-end">
                          <Button
                            onClick={() => startRotation(credential)}
                            size="sm"
                            type="button"
                            variant="outline"
                          >
                            轮换
                          </Button>
                          <Button
                            onClick={() => setCredentialToRevoke(credential)}
                            size="sm"
                            type="button"
                            variant="destructive"
                          >
                            吊销
                          </Button>
                        </div>
                      ) : (
                        <span className="block text-right text-xs text-muted-foreground">
                          只读
                        </span>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <Alert>
              <AlertDescription>
                该连接尚未保存凭证。接入实盘前应按 connector 要求补齐最小权限凭证。
              </AlertDescription>
            </Alert>
          )
        ) : null}

        {credentialToRevoke ? (
          <Alert className="border-danger/25 text-danger">
            <AlertTitle>确认吊销 {credentialToRevoke.key_name}</AlertTitle>
            <AlertDescription className="flex flex-col gap-3">
              <span>吊销会立即清除本地密文，且无法恢复；继续前请确认 connector 已停用旧凭证。</span>
              <span className="flex flex-wrap gap-2">
                <Button
                  disabled={revokingId !== null}
                  onClick={() => void handleRevoke()}
                  size="sm"
                  type="button"
                  variant="destructive"
                >
                  {revokingId ? "正在吊销..." : "确认吊销"}
                </Button>
                <Button
                  disabled={revokingId !== null}
                  onClick={() => setCredentialToRevoke(null)}
                  size="sm"
                  type="button"
                  variant="outline"
                >
                  取消
                </Button>
              </span>
            </AlertDescription>
          </Alert>
        ) : null}

        {canManage ? (
          <form className="border-t border-border pt-5" onSubmit={handleSave}>
            <FieldGroup className="gap-4">
              <div className="grid gap-4 md:grid-cols-2">
                <Field>
                  <FieldLabel htmlFor={`broker-credential-key-${connection.id}`}>
                    凭证名称
                  </FieldLabel>
                  <Input
                    autoComplete="off"
                    id={`broker-credential-key-${connection.id}`}
                    maxLength={80}
                    onChange={(event) => setKeyName(event.target.value)}
                    pattern="[A-Za-z][A-Za-z0-9_.-]{0,79}"
                    placeholder="例如 api_secret"
                    required
                    value={keyName}
                  />
                  <FieldDescription>
                    同名保存会创建新版本，不会暴露旧值。
                  </FieldDescription>
                </Field>
                <Field>
                  <FieldLabel htmlFor={`broker-credential-secret-${connection.id}`}>
                    新凭证值
                  </FieldLabel>
                  <Input
                    autoComplete="new-password"
                    id={`broker-credential-secret-${connection.id}`}
                    maxLength={4096}
                    onChange={(event) => setSecretValue(event.target.value)}
                    placeholder="输入后将立即加密"
                    ref={secretInputRef}
                    required
                    type="password"
                    value={secretValue}
                  />
                  <FieldDescription>
                    提交结束后输入框会立即清空，请在外部密钥管理器保留恢复副本。
                  </FieldDescription>
                </Field>
              </div>
              <div className="flex flex-wrap justify-between gap-3">
                <Button
                  disabled={isRewrapping || state.status !== "ready"}
                  onClick={() => void handleRewrap()}
                  type="button"
                  variant="outline"
                >
                  {isRewrapping ? "正在切换主密钥..." : "应用当前主密钥"}
                </Button>
                <Button
                  disabled={isSaving || !keyName.trim() || !secretValue}
                  type="submit"
                >
                  {isSaving ? "正在加密保存..." : "加密保存"}
                </Button>
              </div>
            </FieldGroup>
          </form>
        ) : (
          <Alert>
            <AlertDescription>
              当前角色仅可查看凭证元数据；新增、轮换和吊销需要管理员或交易员权限。
            </AlertDescription>
          </Alert>
        )}

        <DialogFooter>
          <Button onClick={() => handleOpenChange(false)} type="button" variant="outline">
            完成
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function encryptionVersionText(credential: BrokerCredentialRead): string {
  if (credential.encryption_version === "external-ref-v0") {
    return "外部密钥库";
  }
  if (credential.encryption_version === "revoked-v1") {
    return "已清除";
  }
  return "未标记";
}
