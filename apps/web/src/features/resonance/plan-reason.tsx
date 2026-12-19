import type { ReactNode } from "react";
import { BookOpenText } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Fact, FactGrid } from "@/components/ui/fact-grid";

// 只折叠已知的计算字段。未识别的文案可能包含停单原因，保留在正文。
export function PlanReason({
  reason,
  budget,
  showFinancing = true,
  children,
}: {
  reason?: string;
  budget?: boolean;
  showFinancing?: boolean;
  children?: ReactNode;
}) {
  const facts: { label: string; value: string }[] = [];
  const notices: string[] = [];
  for (const part of reason?.split(" · ") ?? []) {
    const field =
      /^(月榜|防御|防御系数|股票目标|国债目标|股票计算基数|固定委托) (\d{4}-\d\d-\d\d|[\d,.]+(?:%| 元| 笔))$/.exec(
        part,
      );
    const opening = /^开盘竞价前可用 ([\d,.]+ 元)，买入预留 ([\d,.]+ 元（不计卖出回款）)$/.exec(part);
    const borrowing = /^等效本金 ([\d,.]+ 元)，计划融资 ([\d,.]+ 元)$/.exec(part);
    const checked = /^盘前核验后 (\d+ 笔)，预留 ([\d,.]+ 元)(?:，国债 ETF 报价请在券商核对)?$/.exec(part);
    if (field) facts.push({ label: field[1], value: field[2] });
    else if (/^\d+ 笔$/.test(part)) facts.push({ label: "原计划", value: part });
    else if (opening)
      facts.push({ label: "开盘竞价前可用", value: opening[1] }, { label: "买入预留", value: opening[2] });
    else if (borrowing) {
      if (showFinancing) facts.push({ label: "等效本金", value: borrowing[1] }, { label: "计划融资", value: borrowing[2] });
    }
    else if (checked) {
      facts.push({ label: "盘前核验后", value: checked[1] }, { label: "核验后预留", value: checked[2] });
      // 旧记录包含固定提示，当前委托是否需要核对由交易计划判断。
    } else notices.push(part);
  }
  return (
    <>
      {notices.length > 0 && (
        <div className="grid gap-1 text-sm [overflow-wrap:anywhere]">
          {notices.map((notice, index) => (
            <p
              key={index}
              className={/暂停|超限|不足|禁止|失败/.test(notice) ? "font-medium text-warning" : undefined}
            >
              {notice}
            </p>
          ))}
        </div>
      )}
      {(facts.length > 0 || children) && (
        <Dialog>
          <DialogTrigger asChild>
            <Button type="button" size="sm" variant="outline">
              <BookOpenText aria-hidden />
              {children ? "计划依据与执行说明" : "计划依据与核验记录"}
            </Button>
          </DialogTrigger>
          <DialogContent size="wide">
            <DialogHeader>
              <DialogTitle>{children ? "计划依据与执行说明" : "计划依据与核验记录"}</DialogTitle>
              <DialogDescription>
                {budget ? "原计划与核验记录，金额以当前委托为准。" : "所选计划的记录，仅供核对。"}
              </DialogDescription>
            </DialogHeader>
            {facts.length > 0 && (
              <FactGrid columns={4} className="rounded-lg bg-muted/50 p-4">
                {facts.map(({ label, value }, index) => (
                  <Fact key={index} label={label} value={value} />
                ))}
              </FactGrid>
            )}
            {children}
          </DialogContent>
        </Dialog>
      )}
    </>
  );
}
