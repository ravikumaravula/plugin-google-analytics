/// <reference path="./nousviz_widget_types.d.ts" />
/** The Setup tab: five steps in the order they have to be done. */
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { day } from "./report/format";
import { request } from "./shared/api";
import { Button, Card, Empty, LinkButton } from "./shared/ui";

const { cn, formatRelativeTime } = window.NousViz.widgets;

type Property = { property_id: string; account_name: string | null; property_name: string; is_selected: boolean };
type Setup = {
  custom_redirect_url: string;
  has_credentials: boolean;
  connected: boolean;
  properties: Property[];
  selected_property_id: string | null;
  last_sync: { history_from: string; synced_to: string; completed_at: string } | null;
  organic_failed: boolean;
};
type Message = { text: string; failed?: boolean };

export default function GoogleAnalyticsSetup({ pluginId }: CustomWidgetProps) {
  const base = `/api/plugins/${pluginId}`;
  const [setup, setSetup] = useState<Setup | null>(null);
  const [message, setMessage] = useState<Message | null>(signInResult);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => setSetup(await request<Setup>(`${base}/setup`)), [base]);
  useEffect(() => { load().catch((e: Error) => setMessage({ text: e.message, failed: true })); }, [load]);

  /** Runs one action, then shows its message and the new state. */
  const run = async (action: () => Promise<string>) => {
    setBusy(true);
    setMessage(null);
    try {
      const text = await action();
      await load();
      setMessage({ text });
    } catch (e) {
      setMessage({ text: (e as Error).message, failed: true });
    } finally {
      setBusy(false);
    }
  };

  const connect = () => run(async () => {
    const { url } = await request<{ url: string }>(`${base}/auth/start`, "POST");
    window.location.assign(url);
    return "Opening Google…";
  });
  const refresh = () => run(async () => {
    const { count } = await request<{ count: number }>(`${base}/properties/refresh`, "POST");
    return `${count} ${count === 1 ? "property" : "properties"} found.`;
  });
  const select = (id: string) => run(async () => {
    const { property_name } = await request<Property>(`${base}/properties/${encodeURIComponent(id)}/select`, "POST");
    return `${property_name} selected.`;
  });
  const sync = () => run(async () => {
    const { warning } = await request<{ warning?: string | null }>(`${base}/sync`, "POST");
    return warning ?? "Sync started. Its progress is on the Settings tab.";
  });

  if (!setup) return message ? <Empty title={message.text} /> : <div className="bg-card rounded-lg border border-border animate-pulse" style={{ height: 320 }} />;

  const { has_credentials, connected, selected_property_id, last_sync } = setup;
  return (
    <div className="space-y-4" style={{ maxWidth: 760 }}>
      {message ? (
        <p role="status" className={cn("bg-card rounded-lg border border-border p-4 text-sm", message.failed ? "text-danger-foreground" : "text-success-foreground")}>
          {message.text}
        </p>
      ) : null}
      <Card>
        <ol className="divide-y divide-border">
          <Step number={1} title="Add the redirect URL in Google Cloud" done={connected}>
            <p>In Google Cloud Console, open your OAuth client and add this under Authorized redirect URIs.</p>
            <RedirectUrl url={setup.custom_redirect_url || `${window.location.origin}/api/oauth/callback/${pluginId}`} />
            {setup.custom_redirect_url ? <p>This is the Custom redirect URL from the Settings tab.</p> : null}
          </Step>
          <Step number={2} title="Save the Client ID and Secret" done={has_credentials}>
            <p>Copy both from the same OAuth client in Google Cloud to the Settings tab.</p>
            <LinkButton href={`/plugin/${pluginId}/settings`} primary={!has_credentials}>Open Settings</LinkButton>
          </Step>
          <Step number={3} title="Connect with Google" done={connected}>
            <p>Sign in with a Google account that can see your Analytics. The plugin asks for read access only.</p>
            <Button primary={!connected} disabled={busy || !has_credentials} onClick={connect}>
              {connected ? "Connect again" : "Connect with Google"}
            </Button>
          </Step>
          <Step number={4} title="Choose a property" done={!!selected_property_id}>
            <p>This is the property that syncs and that all tabs show. You can change it at any time.</p>
            <div className="flex flex-wrap items-center gap-3">
              <PropertyPicker properties={setup.properties} selected={selected_property_id} disabled={busy} onSelect={select} />
              <Button disabled={busy || !connected} onClick={refresh}>Refresh from Google</Button>
            </div>
          </Step>
          <Step number={5} title="Run a sync" done={!!last_sync}>
            <p>
              {last_sync
                ? `Synced ${day(last_sync.history_from, true)} to ${day(last_sync.synced_to, true)}, ${formatRelativeTime(last_sync.completed_at)}. It runs again twice a day.`
                : "The first sync loads about six months and can take a few minutes. After that it runs twice a day."}
            </p>
            {setup.organic_failed ? (
              <p>Google refused the organic search report for this property, so that filter on Landing Pages may be empty or out of date. The other figures are not affected.</p>
            ) : null}
            <Button primary={!last_sync} disabled={busy || !connected || !selected_property_id} onClick={sync}>Run sync</Button>
          </Step>
        </ol>
      </Card>
    </div>
  );
}

function Step({ number, title, done, children }: { number: number; title: string; done: boolean; children: ReactNode }) {
  return (
    <li className="flex gap-4 p-4">
      <span
        className={cn("flex items-center justify-center shrink-0 rounded-full text-xs",
          done ? "bg-primary text-primary-foreground" : "bg-secondary text-muted-foreground")}
        style={{ width: 24, height: 24 }}
      >
        {done ? <><span aria-hidden>✓</span><span className="sr-only">Done</span></> : number}
      </span>
      <div className="flex-1 min-w-0 space-y-3 text-sm text-muted-foreground">
        <h3 className="font-display text-sm text-foreground">{title}</h3>
        {children}
      </div>
    </li>
  );
}

const FIELD = "rounded-md border border-border bg-background text-foreground px-3 py-1.5 text-sm";

function PropertyPicker({ properties, selected, disabled, onSelect }: {
  properties: Property[]; selected: string | null; disabled: boolean; onSelect: (id: string) => void;
}) {
  const accounts = [...new Set(properties.map((p) => p.account_name || "Other"))];
  return (
    <select aria-label="Property" value={selected ?? ""} disabled={disabled || !properties.length}
            onChange={(e) => onSelect(e.target.value)} className={cn(FIELD, "min-w-0 flex-1 disabled:opacity-50")}>
      <option value="" disabled>{properties.length ? "Choose a property…" : "Connect with Google first"}</option>
      {accounts.map((account) => (
        <optgroup key={account} label={account}>
          {properties.filter((p) => (p.account_name || "Other") === account).map((p) => (
            <option key={p.property_id} value={p.property_id}>{p.property_name} ({p.property_id})</option>
          ))}
        </optgroup>
      ))}
    </select>
  );
}

function RedirectUrl({ url }: { url: string }) {
  const [copied, setCopied] = useState<boolean | null>(null);
  const copy = () => {
    // Browsers have no clipboard on plain-http pages other than localhost.
    Promise.resolve(navigator.clipboard?.writeText(url) ?? Promise.reject()).then(() => setCopied(true), () => setCopied(false));
  };
  return (
    <>
      <div className="flex items-center gap-3">
        <input readOnly value={url} aria-label="Redirect URL" onFocus={(e) => e.target.select()} className={cn(FIELD, "min-w-0 flex-1")} />
        <Button onClick={copy}>{copied ? "Copied" : "Copy"}</Button>
      </div>
      {copied === false ? <p>Copying is blocked here. Select the URL and copy it yourself.</p> : null}
      {googleAccepts(url) ? null : (
        <p className="text-danger-foreground">
          Google won't accept this address. It needs https and a public domain name, or localhost. Open NousViz at such an
          address and use the URL shown there.
        </p>
      )}
    </>
  );
}

/** Google's rules: https with a public domain name, not an IP address.
 *  Only this computer's own address is exempt. */
function googleAccepts(url: string): boolean {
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

/** Core returns here from Google with ?oauth_error=… when connecting failed. */
function signInResult(): Message | null {
  const error = new URLSearchParams(window.location.search).get("oauth_error");
  if (!error) return null;
  return {
    failed: true,
    text: error === "provider_error"
      ? "Google did not give access. Try again and accept the request."
      : "Connecting to Google failed. Check the Client ID, the Secret and the redirect URL, then try again. The reason is in /system/logs.",
  };
}
