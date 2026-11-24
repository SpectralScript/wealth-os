import { Button } from "@/components/ui/button";

export function Pager({ cursor, next, onChange, disabled }: {
  cursor: string;
  next: string | null;
  onChange: (next: string) => void;
  disabled?: boolean;
}) {
  return <div className="flex flex-wrap gap-2">
    <Button variant="outline" type="button" disabled={!cursor || disabled} onClick={() => onChange("")}>返回首页</Button>
    <Button variant="outline" type="button" disabled={!next || disabled} onClick={() => next && onChange(next)}>下一页</Button>
  </div>;
}
