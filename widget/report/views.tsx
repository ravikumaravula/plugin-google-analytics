/** What each tab shows, from top to bottom. */
import { AssistantsChart, TrafficChart } from "./charts";
import type { Report, Traffic } from "./data";
import { FigureRow } from "./figures";
import { AiComparison, PagesToWorkOn, WhatChanged } from "./insights";
import { ReportTable, type ColumnName } from "./table";

const sourceName = (traffic: Traffic) => (traffic === "ai" ? "Assistant" : "Source");

type Props = { report: Report; traffic: Traffic };

export function OverviewView({ report, traffic }: Props) {
  const columns: ColumnName[] = ["sessions", "change", "engagement"];
  return (
    <>
      <FigureRow totals={report.totals} show={["sessions", "engagement", "keyEvents", "aiShare"]} />
      <TrafficChart daily={report.daily} traffic={traffic} />
      {report.changes ? <WhatChanged changes={report.changes} /> : null}
      <div className="grid gap-4 lg:grid-cols-2">
        <ReportTable title="Top sources" rows={report.sources} name="Source" source="Medium" show={columns} />
        <ReportTable title="Top landing pages" rows={report.pages} name="Landing page" show={columns} />
      </div>
    </>
  );
}

export function AiView({ report }: Props) {
  return (
    <>
      <FigureRow totals={report.totals} show={["sessions", "aiShare", "engagement", "keyEvents", "duration"]} />
      <AssistantsChart daily={report.daily} />
      <AiComparison ai={report.totals} others={report.others} />
      <ReportTable title="Assistants" rows={report.sources} name="Assistant"
                   show={["sessions", "change", "engagement", "keyEvents", "conversion", "duration"]} />
      <ReportTable title="Pages they send people to" rows={report.pages} name="Landing page" source="Assistant"
                   show={["sessions", "change", "engagement", "keyEvents", "duration"]} />
    </>
  );
}

export function PagesView({ report, traffic }: Props) {
  const organic = traffic === "organic";
  return (
    <>
      <FigureRow totals={report.totals} show={organic
        ? ["sessions", "engagement", "keyEvents", "engagedTime", "scroll", "returning"]
        : ["sessions", "engagement", "keyEvents", "conversion", "duration"]} />
      {organic ? <TrafficChart daily={report.daily} traffic={traffic} /> : null}
      <PagesToWorkOn advice={report.advice} average={report.totals} />
      <ReportTable title="Landing pages" rows={report.pages} name="Landing page" show={[
        "sessions", "change", "engagement",
        ...(organic
          ? ["keyEvents", "conversion", "engagedTime", "scroll", "returning"] as const
          : ["bounce", "keyEvents", "conversion", "duration"] as const),
        ...(traffic === "all" ? ["aiShare"] as const : [])]} />
      {organic ? null : (
        <ReportTable title="Landing pages by source" rows={report.pages_by_source} name="Landing page" source={sourceName(traffic)}
                     show={["sessions", "change", "engagement", "keyEvents", "conversion", "duration"]} />
      )}
    </>
  );
}

export function AudienceView({ report, traffic }: Props) {
  const columns: ColumnName[] = ["sessions", "change", "engagement", "keyEvents", "conversion", "duration",
    ...(traffic === "all" ? ["aiShare"] as const : [])];
  return (
    <>
      <ReportTable title="Countries" rows={report.countries} name="Country" show={columns} />
      <ReportTable title="Devices" rows={report.devices} name="Device" show={columns} />
      <ReportTable title="Countries by source" rows={report.countries_by_source} name="Country" source={sourceName(traffic)}
                   show={["sessions", "change", "engagement", "keyEvents", "conversion", "duration"]} />
    </>
  );
}
