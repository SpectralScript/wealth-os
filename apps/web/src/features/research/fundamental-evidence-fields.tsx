import { SelectField } from "@/components/ui/select-field";
import type { ResearchEvidence } from "@/lib/api/research-judgments";

export function EvidenceChoice({ id, label, value, options, onChange, disabled }: {
  id: string; label: string; value: string; options: ResearchEvidence[]; onChange: (value: string | null) => void; disabled: boolean;
}) {
  const entries = Object.fromEntries(options.map((item) => [item.id, item.title]));
  return <SelectField id={id} label={label} value={value || "none"} disabled={disabled} options={{
    none: "暂未关联", ...(value && !entries[value] ? { [value]: "已关联事实" } : {}), ...entries,
  }} onChange={(item) => onChange(item === "none" ? null : item)} />;
}
