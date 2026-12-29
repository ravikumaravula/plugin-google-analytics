/** What GET /report/{view} returns, and the hook that loads it.
 *  The figures are defined in src/google_analytics_reports.py. */
import { useEffect, useState } from "react";
import { request } from "../shared/api";

export type View = "overview" | "ai" | "pages" | "audience";
export type Days = "7" | "28" | "90";
export type Traffic = "all" | "ai" | "other" | "organic";

export type Figures = {
  sessions: number;
  engaged_sessions: number;
  key_events: number;
  engagement_rate: number;
  bounce_rate: number;
  conversion_rate: number;
  avg_duration: number;
  ai_share?: number;
  scroll_rate?: number;       // these two: organic search only
  returning_share?: number;
};
export type Totals = Figures & { previous: Figures | null };
export type Row = Figures & { name: string; source?: string; previous_sessions: number | null };
export type Changed = { name: string; sessions: number; previous_sessions: number };
export type AdvicePage = Row & { gain?: number };
export type Advice = Record<"leaving" | "not_acting" | "promote", AdvicePage[]>;
export type Day = { date: string } & Record<string, number | string>;

/** Each view fills the parts that it shows. */
export type Report = {
  property: { property_id: string; property_name: string } | null;
  period: { start: string; end: string; compared: boolean } | null;
  totals: Totals;
  others: Totals;
  daily: Day[];
  changes: Record<"pages" | "sources", Changed[]> | null;
  advice: Advice;
  sources: Row[];
  pages: Row[];
  pages_by_source: Row[];
  countries: Row[];
  countries_by_source: Row[];
  devices: Row[];
};

type State = { report: Report | null; error: string | null; loading: boolean };

/** Loads again when a filter changes, and keeps the old report on screen meanwhile. */
export function useReport(pluginId: string, view: View, days: Days, traffic: Traffic): State {
  const [state, setState] = useState<State>({ report: null, error: null, loading: true });
  useEffect(() => {
    let current = true;
    setState((s) => ({ ...s, loading: true }));
    request<Report>(`/api/plugins/${pluginId}/report/${view}?days=${days}&traffic=${traffic}`).then(
      (report) => current && setState({ report, error: null, loading: false }),
      (error: Error) => current && setState({ report: null, error: error.message, loading: false }),
    );
    return () => { current = false; };
  }, [pluginId, view, days, traffic]);
  return state;
}
