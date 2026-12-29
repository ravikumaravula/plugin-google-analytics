/** Numbers and dates as text. */

export type Format = "count" | "ratio" | "percent" | "duration";

const decimals = (value: number, digits: number) =>
  value.toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits });

export function format(value: number | undefined, as: Format): string {
  if (value === undefined) return "—";
  if (as === "percent") return `${decimals(value, 1)}%`;
  if (as === "ratio") return decimals(value, 2);
  if (as === "duration") {
    const seconds = Math.round(value);
    return seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${String(seconds % 60).padStart(2, "0")}s`;
  }
  return value.toLocaleString();
}

export function compact(value: number): string {
  return value < 10_000 ? value.toLocaleString() : value.toLocaleString(undefined, { notation: "compact" });
}

/** "2026-12-01" → "1 Dec". Read as UTC, so the day never shifts. */
export function day(iso: string, withYear = false): string {
  return new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString(undefined, {
    day: "numeric", month: "short", timeZone: "UTC", ...(withYear ? { year: "numeric" } : {}),
  });
}

/** Growth in percent. Infinity when there was nothing before; null when unknown. */
export function growth(now: number, before: number | null | undefined): number | null {
  if (before === null || before === undefined) return null;
  if (before === 0) return now === 0 ? 0 : Infinity;
  return (100 * (now - before)) / before;
}
