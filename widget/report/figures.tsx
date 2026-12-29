/** The row of headline figures, and the ▲▼ change shown there and in tables. */
import type { Figures, Totals } from "./data";
import { format, growth, type Format } from "./format";

const { cn } = window.NousViz.widgets;

export function Change({ value, unit = "%" }: { value: number | null; unit?: "%" | " pts" }) {
  if (value === null) return <span className="text-muted-foreground">—</span>;
  if (value === Infinity) return <span className="text-muted-foreground">new</span>;
  const size = Math.abs(value).toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  if (Math.abs(value) < 0.05) return <span className="text-muted-foreground">{size}{unit}</span>;
  return (
    <span className={cn("whitespace-nowrap", value > 0 ? "text-success-foreground" : "text-danger-foreground")}>
      <span aria-hidden>{value > 0 ? "▲" : "▼"}</span>
      <span className="sr-only">{value > 0 ? "up" : "down"}</span> {size}{unit}
    </span>
  );
}

type Figure = { key: Exclude<keyof Figures, "engaged_sessions">; label: string; as: Format };

const FIGURES = {
  sessions: { key: "sessions", label: "Sessions", as: "count" },
  engagement: { key: "engagement_rate", label: "Engagement rate", as: "percent" },
  keyEvents: { key: "key_events", label: "Key events", as: "count" },
  conversion: { key: "conversion_rate", label: "Key events per 100 sessions", as: "ratio" },
  duration: { key: "avg_duration", label: "Avg. session", as: "duration" },
  engagedTime: { key: "avg_duration", label: "Engaged time", as: "duration" },
  aiShare: { key: "ai_share", label: "AI share of all sessions", as: "percent" },
  scroll: { key: "scroll_rate", label: "Scrolled to the end", as: "percent" },
  returning: { key: "returning_share", label: "Returning visitors", as: "percent" },
} satisfies Record<string, Figure>;

export type FigureName = keyof typeof FIGURES;

/** Counts change in percent, rates in percentage points. */
export function FigureRow({ totals, show }: { totals: Totals; show: FigureName[] }) {
  return (
    <div className="grid gap-4" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))" }}>
      {show.map((name) => {
        const { key, label, as }: Figure = FIGURES[name];
        const now = totals[key] ?? 0;
        const before = totals.previous?.[key];
        const points = as === "percent";
        const change = points ? (before === undefined ? null : now - before) : growth(now, before);
        return (
          <div key={name} className="bg-card rounded-lg border border-border p-4">
            <p className="text-xs text-muted-foreground">{label}</p>
            <div className="flex items-center justify-between gap-2 mt-1">
              <p className="text-xl font-display text-foreground">{format(now, as)}</p>
              {totals.previous ? (
                <span className="text-xs font-mono-deck"><Change value={change} unit={points ? " pts" : "%"} /></span>
              ) : null}
            </div>
          </div>
        );
      })}
    </div>
  );
}
