import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export function AccountSelect({ id, label, value, options, onChange, disabled }: {
  id: string; label: string; value?: string; options: { id: string; name: string }[]; onChange: (id: string) => void; disabled?: boolean;
}) {
  return <Field><FieldLabel htmlFor={id}>{label}</FieldLabel>
    <Select value={value ?? ""} onValueChange={onChange} disabled={disabled || !options.length}>
      <SelectTrigger id={id} className="w-full"><SelectValue placeholder={`选择${label}`} /></SelectTrigger>
      <SelectContent><SelectGroup>{options.map((item) => <SelectItem key={item.id} value={item.id}>{item.name}</SelectItem>)}</SelectGroup></SelectContent>
    </Select>
  </Field>;
}
