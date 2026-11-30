export function businessNumber(prefix: string, sequence: string | number) {
  return `${prefix}-${String(sequence).padStart(2, "0")}`;
}

export function businessNumberLabel(prefix: string, sequence: string | number, name: string) {
  return `${businessNumber(prefix, sequence)} · ${name}`;
}
