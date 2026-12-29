/** Reports that say what to do or where to look, in words instead of a chart. */
import type { ReactNode } from "react";
import { Card } from "../shared/ui";
import type { Advice, AdvicePage, Changed, Report, Totals } from "./data";
import { Change } from "./figures";
import { format, growth } from "./format";

const { cn } = window.NousViz.widgets;

const count = (value: number) => format(value, "count");

/** The pages and sources behind a rise or a drop. */
export function WhatChanged({ changes }: { changes: NonNullable<Report["changes"]> }) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Changes title="What changed: landing pages" rows={changes.pages} />
      <Changes title="What changed: sources" rows={changes.sources} />
    </div>
  );
}

function Changes({ title, rows }: { title: string; rows: Changed[] }) {
  return (
    <Card title={title} note="Biggest rises and drops in sessions, compared with the period before.">
      <List empty="Nothing changed.">
        {rows.map((row) => {
          const change = row.sessions - row.previous_sessions;
          return (
            <Item key={row.name} name={row.name} detail={`${count(row.previous_sessions)} → ${count(row.sessions)} sessions`}>
              <span className={change > 0 ? "text-success-foreground" : "text-danger-foreground"}>
                {change > 0 ? "+" : "−"}{count(Math.abs(change))}
              </span>
            </Item>
          );
        })}
      </List>
    </Card>
  );
}

/** Three short to-do lists. The rules are in pages_to_work_on() in google_analytics_reports.py. */
export function PagesToWorkOn({ advice, average }: { advice: Advice; average: Totals }) {
  const engagement = format(average.engagement_rate, "percent");
  const events = format(average.conversion_rate, "ratio");
  const noEvents = "No key events in this period. Mark what matters to you, such as a sign-up, as a key event in Google Analytics.";
  return (
    <Card
      title="Pages to work on"
      note={`Pages compared with your average: ${engagement} of sessions engaged and ${events} key events per 100 sessions. A session is engaged when it lasts over 10 seconds, opens a second page or has a key event.`}
    >
      <div className="grid gap-4 lg:grid-cols-3 pb-2">
        <Todo title="People leave quickly" hint="Check that the page gives what people came for, right at the top."
              pages={advice.leaving} rate={(p) => `${format(p.engagement_rate, "percent")} engaged`}
              gain={(p) => `${count(p.gain ?? 0)} more engaged at your average.`} empty="No page is clearly below your average." />
        <Todo title="People stay but don't act" hint="Make the next step easier to see: a button, an offer, a form."
              pages={advice.not_acting} rate={(p) => `${format(p.conversion_rate, "ratio")} events / 100`}
              gain={(p) => `${count(p.gain ?? 0)} more key events at your average.`}
              empty={average.key_events ? "No page is clearly below your average." : noEvents} />
        <Todo title="Worth more visitors" hint="These work well but few people see them. Link to them from busier pages."
              pages={advice.promote} rate={(p) => `${format(p.conversion_rate, "ratio")} events / 100`}
              gain={(p) => `${format(p.engagement_rate, "percent")} engaged.`}
              empty={average.key_events ? "No hidden page stands out." : noEvents} />
      </div>
    </Card>
  );
}

function Todo({ title, hint, pages, rate, gain, empty }: {
  title: string; hint: string; pages: AdvicePage[]; empty: string;
  rate: (page: AdvicePage) => string; gain: (page: AdvicePage) => string;
}) {
  return (
    <div className="min-w-0">
      <div className="px-4 pt-4 pb-2">
        <h4 className="text-sm text-foreground">{title}</h4>
        <p className="text-xs text-muted-foreground mt-1">{hint}</p>
      </div>
      <List empty={empty}>
        {pages.map((page) => (
          <Item key={page.name} name={page.name} detail={`${count(page.sessions)} sessions. ${gain(page)}`}>{rate(page)}</Item>
        ))}
      </List>
    </div>
  );
}

/** Do visitors from AI assistants behave differently? */
export function AiComparison({ ai, others }: { ai: Totals; others: Totals }) {
  const heading = "px-4 py-2.5 text-xs font-semibold text-muted-foreground text-right";
  const cell = "px-4 py-2.5 text-right font-mono-deck text-foreground whitespace-nowrap";
  const rows = [
    { label: "Engagement rate", key: "engagement_rate", as: "percent" },
    { label: "Key events per 100 sessions", key: "conversion_rate", as: "ratio" },
    { label: "Avg. session", key: "avg_duration", as: "duration" },
  ] as const;
  return (
    <Card title="AI visitors compared with everyone else">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border">
              <th scope="col" className={cn(heading, "text-left")}>Per visit</th>
              <th scope="col" className={heading}>AI assistants</th>
              <th scope="col" className={heading}>Other traffic</th>
              <th scope="col" className={heading}>Difference</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {rows.map(({ label, key, as }) => (
              <tr key={key}>
                <th scope="row" className="px-4 py-2.5 text-left font-normal text-foreground">{label}</th>
                <td className={cell}>{format(ai[key], as)}</td>
                <td className={cell}>{format(others[key], as)}</td>
                <td className={cell}>
                  {as === "percent" ? <Change value={ai[key] - others[key]} unit=" pts" /> : <Change value={growth(ai[key], others[key])} />}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function List({ empty, children }: { empty: string; children: ReactNode[] }) {
  if (!children.length) return <p className="px-4 py-2.5 text-sm text-muted-foreground">{empty}</p>;
  return <ul className="divide-y divide-border">{children}</ul>;
}

function Item({ name, detail, children }: { name: string; detail: string; children: ReactNode }) {
  return (
    <li className="px-4 py-2.5">
      <p className="flex items-center justify-between gap-4 text-sm text-foreground">
        <span className="truncate min-w-0" title={name}>{name || "(not set)"}</span>
        <span className="font-mono-deck whitespace-nowrap">{children}</span>
      </p>
      <p className="text-xs text-muted-foreground mt-1">{detail}</p>
    </li>
  );
}
