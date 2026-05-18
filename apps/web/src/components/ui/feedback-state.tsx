import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";

type EmptyStateProps = {
  children: React.ReactNode;
  title?: string;
};

type LoadingStateProps = {
  children: React.ReactNode;
};

export function EmptyState({ children, title = "暂无数据" }: EmptyStateProps) {
  return (
    <Empty className="border border-border bg-muted/20 p-5 md:p-6">
      <EmptyHeader>
        <EmptyTitle className="text-sm">{title}</EmptyTitle>
        <EmptyDescription>{children}</EmptyDescription>
      </EmptyHeader>
    </Empty>
  );
}

export function LoadingState({ children }: LoadingStateProps) {
  return (
    <div className="rounded-md border border-border bg-muted/20 p-4">
      <div className="flex items-center gap-3">
        <Skeleton className="size-2 rounded-full" />
        <span className="text-sm text-muted-foreground">{children}</span>
      </div>
    </div>
  );
}
