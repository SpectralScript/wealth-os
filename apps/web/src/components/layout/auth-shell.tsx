import Link from "next/link";

type AuthShellProps = {
  children: React.ReactNode;
  title: string;
  description: string;
  alternateHref: string;
  alternateLabel: string;
};

export function AuthShell({
  children,
  title,
  description,
  alternateHref,
  alternateLabel,
}: AuthShellProps) {
  return (
    <main className="flex min-h-screen items-center justify-center px-5 py-10">
      <div className="w-full max-w-md">
        <div className="mb-6 flex items-center justify-between gap-4">
          <Link className="flex items-center gap-3" href="/">
            <span className="flex size-9 items-center justify-center rounded-lg bg-primary text-sm font-semibold text-white">
              WQ
            </span>
            <span>
              <span className="block text-sm font-semibold text-foreground">WealthQuant</span>
              <span className="block text-xs text-muted-foreground">Personal Trading System</span>
            </span>
          </Link>
          <Link className="text-sm font-semibold text-primary" href={alternateHref}>
            {alternateLabel}
          </Link>
        </div>
        <div className="mb-6 flex flex-col gap-2">
          <h1 className="text-3xl font-semibold text-foreground">{title}</h1>
          <p className="text-sm leading-6 text-muted-foreground">{description}</p>
        </div>
        {children}
      </div>
    </main>
  );
}
