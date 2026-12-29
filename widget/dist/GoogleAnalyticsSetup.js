// GoogleAnalyticsSetup.tsx
import { useCallback, useEffect, useState } from "/api/widget-runtime/react.js";

// report/format.ts
function day(iso, withYear = false) {
  return (/* @__PURE__ */ new Date(`${iso.slice(0, 10)}T00:00:00Z`)).toLocaleDateString(void 0, {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
    ...withYear ? { year: "numeric" } : {}
  });
}

// shared/api.ts
async function request(path, method = "GET") {
  const response = await window.NousViz.widgets.apiFetch(path, { method });
  if (response.ok) return response.json();
  const detail = await response.json().then((body) => body.detail, () => null);
  if (response.status === 403) throw new Error("Only an admin can do this.");
  throw new Error(typeof detail === "string" ? detail : detail?.message ?? `Request failed (HTTP ${response.status}).`);
}

// shared/ui.tsx
import { jsx, jsxs } from "/api/widget-runtime/react-jsx-runtime.js";
var { cn } = window.NousViz.widgets;
function Card({ title, note, children }) {
  return /* @__PURE__ */ jsxs("section", { className: "bg-card rounded-lg border border-border overflow-hidden", children: [
    title ? /* @__PURE__ */ jsxs("header", { className: "p-4 border-b border-border", children: [
      /* @__PURE__ */ jsx("h3", { className: "font-display text-sm text-foreground", children: title }),
      note ? /* @__PURE__ */ jsx("p", { className: "text-xs text-muted-foreground mt-1", children: note }) : null
    ] }) : null,
    children
  ] });
}
function Button({ primary, className, ...props }) {
  return /* @__PURE__ */ jsx("button", { type: "button", ...props, className: cn(buttonStyle(primary), "disabled:opacity-50", className) });
}
function LinkButton({ href, primary, children }) {
  return /* @__PURE__ */ jsx("a", { href, className: cn(buttonStyle(primary), "inline-block"), children });
}
function buttonStyle(primary) {
  return cn(
    "px-3 py-1.5 rounded-md text-xs whitespace-nowrap transition-colors",
    primary ? "bg-primary text-primary-foreground hover:bg-primary/90" : "bg-secondary text-foreground hover:bg-secondary/80"
  );
}
function Empty({ title, children }) {
  return /* @__PURE__ */ jsxs("div", { className: "bg-card rounded-lg border border-border p-8 text-center text-sm text-muted-foreground space-y-3", children: [
    /* @__PURE__ */ jsx("p", { className: "text-foreground", children: title }),
    children
  ] });
}

// GoogleAnalyticsSetup.tsx
import { Fragment, jsx as jsx2, jsxs as jsxs2 } from "/api/widget-runtime/react-jsx-runtime.js";
var { cn: cn2, formatRelativeTime } = window.NousViz.widgets;
function GoogleAnalyticsSetup({ pluginId }) {
  const base = `/api/plugins/${pluginId}`;
  const [setup, setSetup] = useState(null);
  const [message, setMessage] = useState(signInResult);
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => setSetup(await request(`${base}/setup`)), [base]);
  useEffect(() => {
    load().catch((e) => setMessage({ text: e.message, failed: true }));
  }, [load]);
  const run = async (action) => {
    setBusy(true);
    setMessage(null);
    try {
      const text = await action();
      await load();
      setMessage({ text });
    } catch (e) {
      setMessage({ text: e.message, failed: true });
    } finally {
      setBusy(false);
    }
  };
  const connect = () => run(async () => {
    const { url } = await request(`${base}/auth/start`, "POST");
    window.location.assign(url);
    return "Opening Google\u2026";
  });
  const refresh = () => run(async () => {
    const { count } = await request(`${base}/properties/refresh`, "POST");
    return `${count} ${count === 1 ? "property" : "properties"} found.`;
  });
  const select = (id) => run(async () => {
    const { property_name } = await request(`${base}/properties/${encodeURIComponent(id)}/select`, "POST");
    return `${property_name} selected.`;
  });
  const sync = () => run(async () => {
    const { warning } = await request(`${base}/sync`, "POST");
    return warning ?? "Sync started. Its progress is on the Settings tab.";
  });
  if (!setup) return message ? /* @__PURE__ */ jsx2(Empty, { title: message.text }) : /* @__PURE__ */ jsx2("div", { className: "bg-card rounded-lg border border-border animate-pulse", style: { height: 320 } });
  const { has_credentials, connected, selected_property_id, last_sync } = setup;
  return /* @__PURE__ */ jsxs2("div", { className: "space-y-4", style: { maxWidth: 760 }, children: [
    message ? /* @__PURE__ */ jsx2("p", { role: "status", className: cn2("bg-card rounded-lg border border-border p-4 text-sm", message.failed ? "text-danger-foreground" : "text-success-foreground"), children: message.text }) : null,
    /* @__PURE__ */ jsx2(Card, { children: /* @__PURE__ */ jsxs2("ol", { className: "divide-y divide-border", children: [
      /* @__PURE__ */ jsxs2(Step, { number: 1, title: "Add the redirect URL in Google Cloud", done: connected, children: [
        /* @__PURE__ */ jsx2("p", { children: "In Google Cloud Console, open your OAuth client and add this under Authorized redirect URIs." }),
        /* @__PURE__ */ jsx2(RedirectUrl, { url: setup.custom_redirect_url || `${window.location.origin}/api/oauth/callback/${pluginId}` }),
        setup.custom_redirect_url ? /* @__PURE__ */ jsx2("p", { children: "This is the Custom redirect URL from the Settings tab." }) : null
      ] }),
      /* @__PURE__ */ jsxs2(Step, { number: 2, title: "Save the Client ID and Secret", done: has_credentials, children: [
        /* @__PURE__ */ jsx2("p", { children: "Copy both from the same OAuth client in Google Cloud to the Settings tab." }),
        /* @__PURE__ */ jsx2(LinkButton, { href: `/plugin/${pluginId}/settings`, primary: !has_credentials, children: "Open Settings" })
      ] }),
      /* @__PURE__ */ jsxs2(Step, { number: 3, title: "Connect with Google", done: connected, children: [
        /* @__PURE__ */ jsx2("p", { children: "Sign in with a Google account that can see your Analytics. The plugin asks for read access only." }),
        /* @__PURE__ */ jsx2(Button, { primary: !connected, disabled: busy || !has_credentials, onClick: connect, children: connected ? "Connect again" : "Connect with Google" })
      ] }),
      /* @__PURE__ */ jsxs2(Step, { number: 4, title: "Choose a property", done: !!selected_property_id, children: [
        /* @__PURE__ */ jsx2("p", { children: "This is the property that syncs and that all tabs show. You can change it at any time." }),
        /* @__PURE__ */ jsxs2("div", { className: "flex flex-wrap items-center gap-3", children: [
          /* @__PURE__ */ jsx2(PropertyPicker, { properties: setup.properties, selected: selected_property_id, disabled: busy, onSelect: select }),
          /* @__PURE__ */ jsx2(Button, { disabled: busy || !connected, onClick: refresh, children: "Refresh from Google" })
        ] })
      ] }),
      /* @__PURE__ */ jsxs2(Step, { number: 5, title: "Run a sync", done: !!last_sync, children: [
        /* @__PURE__ */ jsx2("p", { children: last_sync ? `Synced ${day(last_sync.history_from, true)} to ${day(last_sync.synced_to, true)}, ${formatRelativeTime(last_sync.completed_at)}. It runs again twice a day.` : "The first sync loads about six months and can take a few minutes. After that it runs twice a day." }),
        setup.organic_failed ? /* @__PURE__ */ jsx2("p", { children: "Google refused the organic search report for this property, so that filter on Landing Pages may be empty or out of date. The other figures are not affected." }) : null,
        /* @__PURE__ */ jsx2(Button, { primary: !last_sync, disabled: busy || !connected || !selected_property_id, onClick: sync, children: "Run sync" })
      ] })
    ] }) })
  ] });
}
function Step({ number, title, done, children }) {
  return /* @__PURE__ */ jsxs2("li", { className: "flex gap-4 p-4", children: [
    /* @__PURE__ */ jsx2(
      "span",
      {
        className: cn2(
          "flex items-center justify-center shrink-0 rounded-full text-xs",
          done ? "bg-primary text-primary-foreground" : "bg-secondary text-muted-foreground"
        ),
        style: { width: 24, height: 24 },
        children: done ? /* @__PURE__ */ jsxs2(Fragment, { children: [
          /* @__PURE__ */ jsx2("span", { "aria-hidden": true, children: "\u2713" }),
          /* @__PURE__ */ jsx2("span", { className: "sr-only", children: "Done" })
        ] }) : number
      }
    ),
    /* @__PURE__ */ jsxs2("div", { className: "flex-1 min-w-0 space-y-3 text-sm text-muted-foreground", children: [
      /* @__PURE__ */ jsx2("h3", { className: "font-display text-sm text-foreground", children: title }),
      children
    ] })
  ] });
}
var FIELD = "rounded-md border border-border bg-background text-foreground px-3 py-1.5 text-sm";
function PropertyPicker({ properties, selected, disabled, onSelect }) {
  const accounts = [...new Set(properties.map((p) => p.account_name || "Other"))];
  return /* @__PURE__ */ jsxs2(
    "select",
    {
      "aria-label": "Property",
      value: selected ?? "",
      disabled: disabled || !properties.length,
      onChange: (e) => onSelect(e.target.value),
      className: cn2(FIELD, "min-w-0 flex-1 disabled:opacity-50"),
      children: [
        /* @__PURE__ */ jsx2("option", { value: "", disabled: true, children: properties.length ? "Choose a property\u2026" : "Connect with Google first" }),
        accounts.map((account) => /* @__PURE__ */ jsx2("optgroup", { label: account, children: properties.filter((p) => (p.account_name || "Other") === account).map((p) => /* @__PURE__ */ jsxs2("option", { value: p.property_id, children: [
          p.property_name,
          " (",
          p.property_id,
          ")"
        ] }, p.property_id)) }, account))
      ]
    }
  );
}
function RedirectUrl({ url }) {
  const [copied, setCopied] = useState(null);
  const copy = () => {
    Promise.resolve(navigator.clipboard?.writeText(url) ?? Promise.reject()).then(() => setCopied(true), () => setCopied(false));
  };
  return /* @__PURE__ */ jsxs2(Fragment, { children: [
    /* @__PURE__ */ jsxs2("div", { className: "flex items-center gap-3", children: [
      /* @__PURE__ */ jsx2("input", { readOnly: true, value: url, "aria-label": "Redirect URL", onFocus: (e) => e.target.select(), className: cn2(FIELD, "min-w-0 flex-1") }),
      /* @__PURE__ */ jsx2(Button, { onClick: copy, children: copied ? "Copied" : "Copy" })
    ] }),
    copied === false ? /* @__PURE__ */ jsx2("p", { children: "Copying is blocked here. Select the URL and copy it yourself." }) : null,
    googleAccepts(url) ? null : /* @__PURE__ */ jsx2("p", { className: "text-danger-foreground", children: "Google won't accept this address. It needs https and a public domain name, or localhost. Open NousViz at such an address and use the URL shown there." })
  ] });
}
function googleAccepts(url) {
  try {
    const { protocol, hostname } = new URL(url);
    if (["localhost", "127.0.0.1", "[::1]"].includes(hostname)) return true;
    const isAddress = /^[\d.]+$|^\[/.test(hostname);
    const isInternal = !hostname.includes(".") || /\.(local|lan|internal|intranet|home|corp|test|arpa)$/.test(hostname);
    return protocol === "https:" && !isAddress && !isInternal;
  } catch {
    return false;
  }
}
function signInResult() {
  const error = new URLSearchParams(window.location.search).get("oauth_error");
  if (!error) return null;
  return {
    failed: true,
    text: error === "provider_error" ? "Google did not give access. Try again and accept the request." : "Connecting to Google failed. Check the Client ID, the Secret and the redirect URL, then try again. The reason is in /system/logs."
  };
}
export {
  GoogleAnalyticsSetup as default
};
