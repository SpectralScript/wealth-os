import Link from "next/link";

import { Button } from "@/components/ui/button";
import { EmptyActionGroup } from "@/components/ui/feedback-state";

type DataRecoveryActionGroupProps = {
  groupLabel: string;
  primaryHref?: string;
  primaryLabel: string;
  secondaryHref?: string;
  secondaryLabel?: string;
};

export function DataRecoveryActionGroup({
  groupLabel,
  primaryHref = "/data/sources",
  primaryLabel,
  secondaryHref = "/data/assets",
  secondaryLabel = "查看标准数据",
}: DataRecoveryActionGroupProps) {
  return (
    <EmptyActionGroup label={groupLabel}>
      <Button asChild size="sm">
        <Link href={primaryHref}>{primaryLabel}</Link>
      </Button>
      <Button asChild size="sm" variant="outline">
        <Link href={secondaryHref}>{secondaryLabel}</Link>
      </Button>
    </EmptyActionGroup>
  );
}
