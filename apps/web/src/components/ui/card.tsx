import { cn } from "@/lib/utils";

type CardProps = {
  children: React.ReactNode;
  className?: string;
};

export function Card({ children, className = "" }: CardProps) {
  return <section className={cn("rounded-lg border border-border bg-surface shadow-panel", className)}>{children}</section>;
}

export function CardHeader({ children, className = "" }: CardProps) {
  return <header className={cn("flex flex-col gap-2 border-b border-border p-6", className)}>{children}</header>;
}

export function CardTitle({ children, className = "" }: CardProps) {
  return <h1 className={cn("text-2xl font-semibold text-foreground", className)}>{children}</h1>;
}

export function CardDescription({ children, className = "" }: CardProps) {
  return <p className={cn("text-sm leading-6 text-muted-foreground", className)}>{children}</p>;
}

export function CardContent({ children, className = "" }: CardProps) {
  return <div className={cn("p-6", className)}>{children}</div>;
}
