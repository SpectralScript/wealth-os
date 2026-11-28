import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export type SelectOption = { id: string; label: string };

export function Choice({ id, value, placeholder, options, onChange, disabled, clear }: {
  id: string; value: string; placeholder: string; options: SelectOption[];
  disabled?: boolean; clear?: boolean; onChange: (value: string) => void;
}) {
  return <Select value={value} disabled={disabled} onValueChange={(next) => onChange(next === "__none" ? "" : next)}>
    <SelectTrigger id={id} className="w-full min-w-0"><SelectValue placeholder={placeholder} /></SelectTrigger>
    <SelectContent><SelectGroup>
      {clear && <SelectItem value="__none">未关联</SelectItem>}
      {options.map((row) => <SelectItem value={row.id} key={row.id}>{row.label}</SelectItem>)}
    </SelectGroup></SelectContent>
  </Select>;
}
