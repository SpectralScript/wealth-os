import { SelectItem } from "@/components/ui/select";
import { SelectControl } from "@/components/ui/select-field";

export type SelectOption = { id: string; label: string };

export function Choice({ id, value, placeholder, options, onChange, disabled, clear }: {
  id: string; value: string; placeholder: string; options: SelectOption[];
  disabled?: boolean; clear?: boolean; onChange: (value: string) => void;
}) {
  return <SelectControl id={id} value={value} disabled={disabled} placeholder={placeholder}
    onChange={(next) => onChange(next === "__none" ? "" : next)}
    options={options.map(({ id, label }) => ({ value: id, label }))}>
    {clear && <SelectItem value="__none">未关联</SelectItem>}
  </SelectControl>;
}
