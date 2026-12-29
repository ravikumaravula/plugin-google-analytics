/// <reference path="./nousviz_widget_types.d.ts" />
/** The four report tabs. dashboards/*.yaml pass `view`; this holds the filters
 *  and the states around a report, and report/views.tsx lays out each tab. */
import { useState, type ComponentType } from "react";
import { ChartColours } from "./report/charts";
import { useReport, type Days, type Report, type Traffic, type View } from "./report/data";
import { day } from "./report/format";
import { AiView, AudienceView, OverviewView, PagesView } from "./report/views";
import { Empty, LinkButton, Segmented } from "./shared/ui";

const { cn } = window.NousViz.widgets;

const PERIODS = [["7", "7 days"], ["28", "28 days"], ["90", "90 days"]] as const;
const TRAFFIC = [["all", "All"], ["ai", "AI"], ["other", "Non-AI"]] as const;
const WITH_ORGANIC = [...TRAFFIC, ["organic", "Organic search"]] as const;

const VIEWS: Record<View, { layout: ComponentType<{ report: Report; traffic: Traffic }>; filters: readonly (readonly [Traffic, string])[] }> = {
  overview: { layout: OverviewView, filters: TRAFFIC },
  ai: { layout: AiView, filters: [] },
  pages: { layout: PagesView, filters: WITH_ORGANIC },
  audience: { layout: AudienceView, filters: TRAFFIC },
};

// Kept while the page is open, so the choice survives changing tab.
const chosen: { days: Days; traffic: Traffic } = { days: "28", traffic: "all" };

export default function GoogleAnalyticsReport({ pluginId, config }: CustomWidgetProps) {
  const view = config.view as View;
  const { layout: Layout, filters } = VIEWS[view];
  const [days, setDays] = useState(chosen.days);
  const [wanted, setTraffic] = useState(chosen.traffic);
  const traffic = filters.some(([value]) => value === wanted) ? wanted : "all";
  const { report, error, loading } = useReport(pluginId, view, days, traffic);

  return (
    <div className="ga-report space-y-4">
      <ChartColours />
      <div className="flex flex-wrap items-center gap-3">
        <Segmented label="Period" value={days} options={PERIODS} onChange={(value) => setDays(chosen.days = value)} />
        {filters.length ? (
          <Segmented label="Traffic" value={traffic} options={filters} onChange={(value) => setTraffic(chosen.traffic = value)} />
        ) : null}
        {report?.property && report.period ? <Caption property={report.property} period={report.period} days={days} /> : null}
      </div>
      {error ? <Empty title={error} /> : !report ? <Loading /> : report.period ? (
        <div className={cn("space-y-4 transition-opacity", loading && "opacity-60")}><Layout report={report} traffic={traffic} /></div>
      ) : (
        <Empty title={report.property ? `No data for ${report.property.property_name} yet.` : "Google Analytics is not set up yet."}>
          <LinkButton primary href={`/plugin/${pluginId}/setup`}>{report.property ? "Run a sync" : "Open Setup"}</LinkButton>
        </Empty>
      )}
    </div>
  );
}

function Caption({ property, period, days }: { property: { property_name: string }; period: NonNullable<Report["period"]>; days: Days }) {
  return (
    <p className="ml-auto text-xs text-muted-foreground text-right">
      <span className="text-foreground">{property.property_name}</span> · {day(period.start)} – {day(period.end, true)}
      <br />
      {period.compared ? `compared with the ${days} days before` : "no earlier data to compare with"}
    </p>
  );
}

function Loading() {
  return <div role="status" aria-label="Loading" className="bg-card rounded-lg border border-border animate-pulse" style={{ height: 320 }} />;
}
