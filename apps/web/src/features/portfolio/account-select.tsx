import { SelectField } from "@/components/ui/select-field";

export function AccountSelect({ id, label, value, options, onChange, disabled }: {
  id: string; label: string; value?: string; options: { id: string; name: string }[]; onChange: (id: string) => void; disabled?: boolean;
}) {
  return <SelectField id={id} label={label} value={value ?? ""} onChange={onChange} placeholder={`选择${label}`}
    disabled={disabled || !options.length} options={options.map(({ id, name }) => ({ value: id, label: name }))} />;
}
