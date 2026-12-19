"use client";

import { useState, type ReactNode } from "react";

import { WorkspaceGroup } from "@/components/layout/page-layout";
import { SelectField } from "@/components/ui/select-field";

export function ReportViews({
  views,
  standalone = false,
}: {
  standalone?: boolean;
  views: Record<string, ReactNode>;
}) {
  const [selected, setSelected] = useState("");
  const labels = Object.keys(views).filter((label) => Boolean(views[label]));
  const current = labels.includes(selected) ? selected : labels[0];
  if (!current) return null;
  if (labels.length === 1) return views[current];
  const selector = (
    <SelectField
      label="报告内容"
      className="sm:max-w-80"
      options={Object.fromEntries(labels.map((label) => [label, label]))}
      value={current}
      onChange={setSelected}
    />
  );
  if (standalone)
    return (
      <WorkspaceGroup>
        {selector}
        {views[current]}
      </WorkspaceGroup>
    );
  return (
    <div className="grid min-w-0 gap-4">
      {selector}
      <div key={current} className="grid min-w-0 gap-4">
        {views[current]}
      </div>
    </div>
  );
}
