type ClassValue = string | number | boolean | null | undefined;

const CONFLICT_PREFIXES = [
  "bg-",
  "border-",
  "h-",
  "m-",
  "mb-",
  "ml-",
  "mr-",
  "mt-",
  "mx-",
  "my-",
  "p-",
  "pb-",
  "pl-",
  "pr-",
  "pt-",
  "px-",
  "py-",
  "w-",
];

const TEXT_SIZES = new Set([
  "text-xs",
  "text-sm",
  "text-base",
  "text-lg",
  "text-xl",
  "text-2xl",
  "text-3xl",
  "text-4xl",
  "text-5xl",
  "text-6xl",
  "text-7xl",
  "text-8xl",
  "text-9xl",
]);

function conflictGroup(className: string) {
  if (TEXT_SIZES.has(className)) {
    return "text-size";
  }
  if (className.startsWith("text-")) {
    return "text-color";
  }
  return CONFLICT_PREFIXES.find((prefix) => className.startsWith(prefix)) ?? className;
}

export function cn(...values: ClassValue[]) {
  const classes = values.filter((value): value is string | number => Boolean(value)).map(String);
  const selected = new Map<string, string>();

  for (const className of classes) {
    selected.set(conflictGroup(className), className);
  }

  return Array.from(selected.values()).join(" ");
}
