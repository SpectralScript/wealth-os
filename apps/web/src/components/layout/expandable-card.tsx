"use client";

import { ChevronDown, ChevronUp } from "lucide-react";
import { useId, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeading } from "@/components/ui/card";

export function ExpandableCard({
  title,
  description,
  action,
  children,
}: {
  title: string;
  description: ReactNode;
  action: string;
  children: ReactNode;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const Icon = open ? ChevronUp : ChevronDown;
  return (
    <Card density="compact" className={open ? undefined : "[&>[data-slot=card-header]]:border-b-0"}>
      <CardHeading
        level={2}
        title={title}
        description={description}
        actions={
          <Button
            type="button"
            variant="outline"
            aria-expanded={open}
            aria-controls={id}
            onClick={() => setOpen((value) => !value)}
          >
            {open ? "收起" : "查看"}
            {action}
            <Icon aria-hidden />
          </Button>
        }
      />
      <div className="min-w-0" id={id} hidden={!open}>
        {open && children}
      </div>
    </Card>
  );
}
