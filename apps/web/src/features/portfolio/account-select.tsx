import { SelectField } from "@/components/ui/select-field";

export function AccountSelect({ id, label, value, options, onChange, disabled }: {
  id: string; label: string; value?: string; options: { id: string; name: string }[]; onChange: (id: string) => void; disabled?: boolean;
}) {
  if (options.length === 1 && options[0].id === value && (label === "真实组合" || label === "真实账户")) {
    return <div className="grid gap-1">
      <span className="text-xs text-muted-foreground">{label}</span>
      <span className="break-words text-sm font-medium">{options[0].name}</span>
    </div>;
  }
  return <SelectField id={id} label={label} value={value ?? ""} onChange={onChange} placeholder={`选择${label}`}
    disabled={disabled || !options.length} options={options.map(({ id, name }) => ({ value: id, label: name }))} />;
}
