# ResearchAgent ZIP recovery audit

Baseline: GitHub main `95888ad` (all existing remote branches included, CI run 10 green). The uploaded ZIP had HEAD `1bd2c67`, eight commits behind GitHub, with five local tracked changes and two untracked account pages. It was not a source of production configuration or secrets.

| ZIP change | Recovery decision |
|---|---|
| Landing → new research draft, authentication entry points, query prefill and Suspense | Keep the newer GitHub sessionStorage draft flow (does not place research questions in URLs), login/register and production auth; duplicate escaped report route is already absent. |
| Research detail polling, SSE attempt, retry/delete controls | Keep the newer authenticated polling with stale-response guards and the dashboard delete flow. Re-running opens a prefilled new research draft for review rather than starting paid calls immediately. The old client called an undefined EventSource method; backend SSE support is retained, but this is not a claim of live browser SSE. |
| Markdown, JSON and PDF exports | Restore via the web UI using the currently authorized report already in browser memory. Markdown escapes raw markup; JSON preserves the complete report with run metadata; Print / PDF uses a local print document built only using text nodes. The ZIP's raw server HTML renderer and private Axios-client access are not imported. No new server URL fetch, dependency, or public export endpoint. PDF is a browser Save as PDF workflow, not a server-generated file. |
| Older login/register UI | Superseded by tested GitHub account pages, auth token handling and server validation. |

The candidate is based on the newer production-readiness branch, not the old ZIP checkout. No .env, dependencies, runtime caches or private files were copied. Full CI must pass before a normal merge into main.
