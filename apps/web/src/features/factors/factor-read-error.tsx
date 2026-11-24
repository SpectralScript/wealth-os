import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { ApiClientError } from "@/lib/api/core";

export function FactorReadError({ error, retry }: { error: unknown; retry: () => void }) {
  const failure = error instanceof ApiClientError ? error : null;
  return (
    <Alert variant="destructive" role="alert">
      <AlertTitle>因子资料读取失败</AlertTitle>
      <AlertDescription>
        <p>{failure?.serverMessage ?? "无法连接量化服务，请检查连接后重试。"}</p>
        {failure?.isPermissionDenied ? null : <Button type="button" variant="outline" size="sm" onClick={retry}>重新读取</Button>}
      </AlertDescription>
    </Alert>
  );
}
