/// <reference path="../nousviz_widget_types.d.ts" />

/** Call a NousViz route and return its JSON. Throws an Error whose message can
 *  be shown to the user. apiFetch adds the session and asks for the password
 *  when a route needs it. */
export async function request<T>(path: string, method: "GET" | "POST" = "GET"): Promise<T> {
  const response = await window.NousViz.widgets.apiFetch(path, { method });
  if (response.ok) return response.json();
  const detail = await response.json().then((body) => body.detail, () => null);
  if (response.status === 403) throw new Error("Only an admin can do this.");
  throw new Error(typeof detail === "string" ? detail : detail?.message ?? `Request failed (HTTP ${response.status}).`);
}
