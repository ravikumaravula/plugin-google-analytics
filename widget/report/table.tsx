/** A sortable table of report rows. Opens with a few rows; the rest on request. */
import { useState } from "react";
import { Button, Card } from "../shared/ui";
import type { Row } from "./data";
import { Change } from "./figures";
import { format, growth, type Format } from "./format";

const { cn } = window.NousViz.widgets;

type Column = {
  label: string;
  value: (row: Row) => number | null;   // also the sort order
  as: Format | "change" | "bar";
};

export const COLUMNS = {
  sessions: { label: "Sessions", value: (r) => r.sessions, as: "count" },
  change: { label: "Change", value: (r) => growth(r.sessions, r.previous_sessions), as: "change" },
  engagement: { label: "Engagement", value: (r) => r.engagement_rate, as: "percent" },
  bounce: { label: "Bounce", value: (r) => r.bounce_rate, as: "percent" },
  keyEvents: { label: "Key events", value: (r) => r.key_events, as: "count" },
  conversion: { label: "Events / 100", value: (r) => r.conversion_rate, as: "ratio" },
  duration: { label: "Avg. session", value: (r) => r.avg_duration, as: "duration" },
  engagedTime: { label: "Engaged time", value: (r) => r.avg_duration, as: "duration" },
  aiShare: { label: "AI share", value: (r) => r.ai_share ?? null, as: "bar" },
  scroll: { label: "Scrolled to end", value: (r) => r.scroll_rate ?? null, as: "percent" },
  returning: { label: "Returning", value: (r) => r.returning_share ?? null, as: "percent" },
} satisfies Record<string, Column>;

export type ColumnName = keyof typeof COLUMNS;

const FIRST_ROWS = 10;

export function ReportTable({ title, note, rows, name, source, show }: {
  title: string; note?: string; rows: Row[]; name: string; source?: string; show: ColumnName[];
}) {
  const [sort, setSort] = useState<{ by: ColumnName; down: boolean }>({ by: "sessions", down: true });
  const [all, setAll] = useState(false);

  const { value } = COLUMNS[sort.by] as Column;
  const sorted = [...rows].sort((a, b) => {
    const [x, y] = [value(a) ?? -Infinity, value(b) ?? -Infinity];
    return x === y ? 0 : (x < y ? 1 : -1) * (sort.down ? 1 : -1);
  });
  const heading = "px-4 py-2.5 text-xs font-semibold text-muted-foreground";

  return (
    <Card title={title} note={note}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border">
              <th scope="col" className={cn(heading, "text-left")}><div style={{ minWidth: 110 }}>{name}</div></th>
              {source ? <th scope="col" className={cn(heading, "text-left")}>{source}</th> : null}
              {show.map((column) => (
                <th
                  key={column}
                  scope="col"
                  aria-sort={sort.by !== column ? "none" : sort.down ? "descending" : "ascending"}
                  className={cn(heading, "text-right whitespace-nowrap")}
                >
                  <button
                    type="button"
                    className={cn("hover:text-foreground", sort.by === column && "text-foreground")}
                    onClick={() => setSort({ by: column, down: sort.by === column ? !sort.down : true })}
                  >
                    {COLUMNS[column].label}{sort.by === column ? (sort.down ? " ↓" : " ↑") : ""}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {(all ? sorted : sorted.slice(0, FIRST_ROWS)).map((row) => (
              <tr key={`${row.name}|${row.source ?? ""}`} className="hover:bg-secondary/30 transition-colors">
                {/* maxWidth 0: a long name is shortened to the room that is left, never the other way round. */}
                <td className="px-4 py-2.5 text-foreground truncate" style={{ width: "45%", maxWidth: 0 }} title={row.name}>
                  {row.name || "(not set)"}
                </td>
                {source ? <td className="px-4 py-2.5 text-foreground whitespace-nowrap">{row.source}</td> : null}
                {show.map((column) => (
                  <td key={column} className="px-4 py-2.5 text-right font-mono-deck text-foreground whitespace-nowrap">
                    <Cell column={COLUMNS[column]} row={row} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length === 0 ? <p className="p-8 text-center text-sm text-muted-foreground">No visits in this period.</p> : null}
      {rows.length > FIRST_ROWS ? (
        <div className="p-3 border-t border-border text-center">
          <Button onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${rows.length}`}</Button>
        </div>
      ) : null}
    </Card>
  );
}

function Cell({ column, row }: { column: Column; row: Row }) {
  const value = column.value(row);
  if (column.as === "change") return <Change value={value} />;
  if (value === null) return <>—</>;
  if (column.as !== "bar") return <>{format(value, column.as)}</>;
  return (
    <span className="inline-flex items-center gap-2">
      <span aria-hidden className="rounded-full overflow-hidden bg-secondary" style={{ width: 72, height: 6 }}>
        <span className="block h-full" style={{ width: `${Math.min(value, 100)}%`, background: "var(--ga-1)" }} />
      </span>
      <span style={{ minWidth: 48 }}>{format(value, "percent")}</span>
    </span>
  );
}
