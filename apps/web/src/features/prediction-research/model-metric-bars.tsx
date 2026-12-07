export function ModelMetricBars({ label, rows, format, scale }: {
  label: string;
  rows: { name: string; value: number | null }[];
  format: (value: number) => string;
  scale?: number;
}) {
  const extent = Math.max(scale ?? 0, ...rows.map((row) => Math.abs(row.value ?? 0)));
  if (!rows.some((row) => row.value != null)) return null;
  return <figure aria-label={label} className="grid min-w-0 gap-2 text-sm">
    <figcaption className="font-medium">{label}</figcaption>
    {rows.map(({ name, value }) => {
      const width = value == null || !extent ? 0 : 50 * Math.abs(value) / extent;
      return <div key={name} className="grid grid-cols-[minmax(5rem,1.3fr)_2fr_auto] items-center gap-2">
        <span className="min-w-0">{name}</span>
        <div aria-hidden="true" className="relative h-4 bg-muted/50">
          <div className="absolute inset-y-0 left-1/2 border-l border-border" />
          {value == null || value === 0 ? null : <div
            className={value < 0 ? "absolute inset-y-1 bg-chart-2" : "absolute inset-y-1 bg-primary"}
            style={{ left: `${value < 0 ? 50 - width : 50}%`, width: `${width}%` }}
          />}
        </div>
        <span className="min-w-10 text-right tabular-nums">{value == null ? "—" : format(value)}</span>
      </div>;
    })}
  </figure>;
}
