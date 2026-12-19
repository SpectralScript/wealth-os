"use client";

import { lazy, Suspense, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { LoadingState } from "@/components/ui/feedback-state";
import { useSession } from "@/features/auth/session-context";
import { useSecurityDirectory } from "./stock-label";

const InstrumentDetail = lazy(async () => ({
  default: (await import("./instrument-detail")).InstrumentDetail,
}));

function DetailBody({ market, symbol, name }: { market: string; symbol: string; name?: string | null }) {
  const { accessToken, user } = useSession();
  const { label } = useSecurityDirectory();
  const [updated, setUpdated] = useState<string>();
  const code = updated ?? symbol;
  const title = label(code, updated ? undefined : name, market, "name");
  return (
    <>
      <DialogHeader>
        <DialogTitle>{title === code ? "标的详情" : title}</DialogTitle>
        <DialogDescription>
          {market} · {code}
        </DialogDescription>
      </DialogHeader>
      <Suspense fallback={<LoadingState>正在加载标的详情…</LoadingState>}>
        <InstrumentDetail
          key={JSON.stringify([user?.id, market, code])}
          embedded
          accessToken={accessToken}
          isAdmin={user?.roles.includes("admin")}
          marketCode={market}
          symbol={code}
          onSymbolApplied={setUpdated}
        />
      </Suspense>
    </>
  );
}

export function InstrumentLink({
  symbol,
  name,
  market,
  children,
  className,
}: {
  symbol: string;
  name?: string | null;
  market?: string;
  children?: ReactNode;
  className?: string;
}) {
  const { resolve, label } = useSecurityDirectory();
  const code = symbol.trim();
  market = market || /^(HK|US)\./i.exec(code)?.[1].toUpperCase() || "CN";
  if (!code || /^\.{1,2}$/.test(market) || ["—", "组合", "待识别", ".", ".."].includes(code))
    return <>{children ?? symbol}</>;
  const identity = resolve(code, market);
  const text = label(code, name, market);
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button
          type="button"
          variant="link"
          title="查看标的详情"
          onClick={(event) => event.stopPropagation()}
          className={`inline h-auto max-w-full whitespace-normal break-words p-0 text-left align-baseline text-[length:inherit] font-normal text-primary underline decoration-primary/40 hover:decoration-current ${className ?? ""}`}
        >
          {children ?? (text === code ? "名称待核对 · " + code : text)}
        </Button>
      </DialogTrigger>
      <DialogContent size="analysis" onClick={(event) => event.stopPropagation()}>
        <DetailBody
          key={JSON.stringify([identity.market, identity.symbol])}
          market={identity.market}
          symbol={identity.symbol}
          name={name}
        />
      </DialogContent>
    </Dialog>
  );
}

export function instrumentLink(symbol: string, name?: string | null, market?: string) {
  return <InstrumentLink symbol={symbol} name={name} market={market} />;
}
