/** The charts. Colours belong to a name, so a filter never repaints a series. */
import type { ReactNode } from "react";
import {
  Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { Card } from "../shared/ui";
import type { Day, Traffic } from "./data";
import { compact, day } from "./format";

type Series = { key: string; label: string; colour: string };

const OTHER_AI = "Other AI";

/** Stacking order and colour of each assistant. Neighbours were checked for
 *  colour blindness in this order, so add new names at the end, up to eight. */
const ASSISTANTS = ["ChatGPT", "Perplexity AI", "Gemini", "Copilot", "Claude", "DeepSeek", "Grok", "Meta AI"];

const LIGHT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
const DARK = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"];
const variables = (colours: string[]) => colours.map((c, i) => `--ga-${i + 1}:${c};`).join("");

/** Defines --ga-1 … --ga-8 and --ga-rest for everything inside .ga-report. */
export function ChartColours() {
  return <style>{`.ga-report{${variables(LIGHT)}--ga-rest:#8a8a8a}.dark .ga-report{${variables(DARK)}--ga-rest:#8a8a8a}`}</style>;
}

const AXIS = { stroke: "hsl(var(--muted-foreground))", fontSize: 11, tickLine: false, axisLine: false } as const;
const GRID = <CartesianGrid stroke="hsl(var(--border))" vertical={false} />;

function Frame({ title, series, children }: { title: string; series: Series[]; children: React.ReactElement }) {
  return (
    <Card title={title}>
      <div className="p-4">
        {series.length > 1 ? (
          <ul className="flex flex-wrap items-center gap-4 mb-3 text-xs text-muted-foreground">
            {series.map((s) => (
              <li key={s.key} className="flex items-center gap-1.5"><Swatch colour={s.colour} />{s.label}</li>
            ))}
          </ul>
        ) : null}
        <div style={{ height: 260 }}><ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer></div>
      </div>
    </Card>
  );
}

function Swatch({ colour }: { colour: string }) {
  return <span aria-hidden className="inline-block rounded-full" style={{ width: 8, height: 8, background: colour }} />;
}

function Tip({ title, lines }: { title: string; lines: [ReactNode, string][] }) {
  return (
    <div className="bg-card border border-border rounded-md px-3 py-2 shadow-lg text-xs">
      <p className="text-foreground mb-1 truncate" style={{ maxWidth: 280 }}>{title}</p>
      {lines.map(([label, value], i) => (
        <p key={i} className="flex items-center justify-between gap-4 text-muted-foreground">
          <span className="flex items-center gap-1.5">{label}</span>
          <span className="font-mono-deck text-foreground">{value}</span>
        </p>
      ))}
    </div>
  );
}

type TipProps = { active?: boolean; payload?: { payload?: unknown }[] };

function dayTip(series: Series[]) {
  return ({ active, payload }: TipProps) => {
    if (!active || !payload?.length) return null;
    const data = payload[0].payload as Day;
    const lines = series.filter((s) => data[s.key]).map((s): [ReactNode, string] =>
      [<><Swatch colour={s.colour} />{s.label}</>, Number(data[s.key]).toLocaleString()]);
    return <Tip title={day(data.date, true)} lines={lines.length ? lines : [["No visits", ""]]} />;
  };
}

/** Sessions per day, AI next to everything else, or one kind of traffic. */
export function TrafficChart({ daily, traffic }: { daily: Day[]; traffic: Traffic }) {
  const series: Series[] = [
    { key: "other", label: "Other traffic", colour: "var(--ga-rest)" },
    { key: "ai", label: "AI assistants", colour: "var(--ga-1)" },
    { key: "organic", label: "Organic search", colour: "var(--ga-3)" },
  ].filter((s) => (traffic === "all" ? s.key !== "organic" : s.key === traffic));
  const title = traffic === "all" ? "Sessions per day: AI and other traffic" : `Sessions per day: ${series[0].label}`;
  return (
    <Frame title={title} series={series}>
      <LineChart data={daily} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        {GRID}
        <XAxis dataKey="date" tickFormatter={(d) => day(d)} minTickGap={40} {...AXIS} />
        <YAxis tickFormatter={compact} width={48} allowDecimals={false} {...AXIS} />
        <Tooltip content={dayTip(series)} />
        {series.map((s) => (
          <Line key={s.key} dataKey={s.key} stroke={s.colour} strokeWidth={2} dot={false} isAnimationActive={false} />
        ))}
      </LineChart>
    </Frame>
  );
}

/** Sessions per day, stacked by assistant. */
export function AssistantsChart({ daily }: { daily: Day[] }) {
  const days: Day[] = daily.map(({ date, ...counts }) => {
    const row: Record<string, number | string> = { date };
    for (const [name, sessions] of Object.entries(counts)) {
      const key = ASSISTANTS.includes(name) ? name : OTHER_AI;
      row[key] = Number(row[key] ?? 0) + Number(sessions);
    }
    return row as Day;
  });
  const series: Series[] = [
    ...ASSISTANTS.map((name, i) => ({ key: name, label: name, colour: `var(--ga-${i + 1})` })),
    { key: OTHER_AI, label: OTHER_AI, colour: "var(--ga-rest)" },
  ].filter((s) => days.some((d) => d[s.key]));
  return (
    <Frame title="Sessions per day, by assistant" series={series}>
      <BarChart data={days} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barCategoryGap="20%">
        {GRID}
        <XAxis dataKey="date" tickFormatter={(d) => day(d)} minTickGap={40} {...AXIS} />
        <YAxis tickFormatter={compact} width={48} allowDecimals={false} {...AXIS} />
        <Tooltip content={dayTip(series)} cursor={{ fill: "hsl(var(--secondary))", opacity: 0.4 }} />
        {series.map((s) => (
          <Bar key={s.key} dataKey={s.key} stackId="sessions" fill={s.colour} maxBarSize={24}
               stroke="hsl(var(--card))" strokeWidth={1} isAnimationActive={false} />
        ))}
      </BarChart>
    </Frame>
  );
}
