import Link from "next/link";
import { ArrowLeft } from "lucide-react";

import { Button } from "@/components/ui/button";

export function WorkflowReturnLink() {
  return (
    <Button asChild size="sm" variant="outline">
      <Link href="/dashboard#investment-workflow">
        <ArrowLeft data-icon="inline-start" />
        返回今日任务
      </Link>
    </Button>
  );
}
