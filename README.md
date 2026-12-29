# Google Analytics for NousViz

Google Analytics 4 reports in [NousViz](https://github.com/nousviz/nousviz), with a focus on AI assistants: how much traffic ChatGPT, Perplexity, Gemini and others send you, which pages they lead to, and how that compares with search and everything else.

| Tab | Shows |
|---|---|
| **Overview** | Sessions, engagement, key events and AI share, traffic per day, what rose or dropped, all sources and pages |
| **AI Traffic** | Each assistant over time, the pages it sends people to, and how AI visitors compare with everyone else |
| **Landing Pages** | Pages to work on, and every landing page with its sources, for all, AI, non-AI or organic search traffic |
| **Audience** | Countries and devices with their AI share, and the sources per country |
| **Setup** | The five steps below |

Every report covers the last 7, 28 or 90 days and compares them with the same number of days before.

## Setup

Install the plugin from its Git URL and click **Trust this plugin**: the tabs stay empty until you do. Then open the **Setup** tab, which leads through:

1. **Add the redirect URL in Google Cloud.** The tab shows the URL to copy. You need an OAuth client of type *Web application* in a project with the *Google Analytics Admin API* and *Google Analytics Data API* enabled.
2. **Save the Client ID and Secret** on the Settings tab.
3. **Connect with Google**, using an account that can see your Analytics. Access is read-only.
4. **Choose a property.**
5. **Run a sync.** The first one loads about six months; after that it runs twice a day.

Steps 3 and 4 need an admin, and ask for your password.

Google only accepts an `https` address with a public domain name, or `localhost`. If Google must send people back to a different address than the one you open NousViz at, enter it as **Custom redirect URL** in Settings.

## Try it with demo data

To see every tab without a Google account, install the plugin, click **Trust this plugin**, then run this from the nousviz-app folder:

```bash
.venv/bin/python plugins/installed/google-analytics/demo/load.py            # load
.venv/bin/python plugins/installed/google-analytics/demo/load.py --remove   # remove
```

It adds a made-up property, "Demo site", and selects it. Data of real properties is not touched. Remove the demo, or choose your own property on Setup, before the next sync: Google doesn't know the demo property.

## How the figures are defined

- **Periods** are whole days, ending yesterday, or earlier if Google has no data for yesterday yet.
- **Engagement rate** is engaged sessions ÷ sessions. **Bounce rate** is the rest, as in Google Analytics.
- **AI** is recognised by the session's source. The list is in `src/google_analytics_ai_sources.py`.
- **Organic search** comes from a separate Google report, so its totals can differ slightly from the other filters.
- **Pages to work on** compares pages that have 50 sessions or more with the average of the traffic you chose. "More at your average" is what a page would add if it only did as well as your average page: use it to decide what to fix first, not as a forecast.
- **Users are not shown.** Google counts people per row, and adding rows up counts the same person more than once.

## Limits

- One property syncs at a time. Data of earlier properties is kept and shows again when you select them.
- The tabs don't work in NousViz shared links, which can't show a plugin's own components.

## When something goes wrong

| Symptom | What to do |
|---|---|
| The tabs show "Unknown custom component" | Click **Trust this plugin**, then reload the page |
| Google shows `redirect_uri_mismatch` | Copy the URL from step 1 into the OAuth client again, exactly as shown |
| Connecting or syncing fails | The reason is in `/system/logs` |
| "No data yet" after choosing another property | Run a sync: each property loads its own history |

## Development

```
api/routes.py                       HTTP only
api/oauth.py                        Google's callback
src/google_analytics_client.py      calls to Google
src/google_analytics_auth.py        saved credentials → access token
src/google_analytics_ai_sources.py  which sources are AI assistants
src/google_analytics_store.py       every write to our tables, sync state
src/google_analytics_reports.py     every query behind the tabs
src/google_analytics_sync.py        what to fetch, for which days
widget/GoogleAnalyticsReport.tsx    the report tabs (parts in widget/report/)
widget/GoogleAnalyticsSetup.tsx     the Setup tab
demo/load.py                        made-up data for a local NousViz
```

```bash
# Tests. They need a nousviz-app checkout next to this one, and for the SQL an empty Postgres database.
GA_TEST_DATABASE_URL=postgresql://user:password@localhost/scratch ../nousviz-app/.venv/bin/python -m pytest tests

# Components: commit widget/dist/ together with the source
cd widget && npm install && npm run typecheck && ./build.sh
```

Read `CLAUDE.md` for the rules and `PLAN.md` for what was decided and why. Releases need a git tag that matches `version` in `plugin.yaml`.
