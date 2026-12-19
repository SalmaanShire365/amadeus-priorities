# Frontend stack for hosted deployments — design

Date: 2026-12-06

## Intent

AMADEUS Priorities is a local prototype: `engine.py` (stdlib Python) watches folders, extracts items with Ollama, and serves a single hand-written `index.html` (~250 lines CSS, ~260 lines vanilla JS) at `127.0.0.1:8765`.

The owner wants to **host it for other businesses**. The deployment model is decided: **one instance per business** (option A) — each customer gets their own container/subdomain with its own data and one shared password. Not a multi-tenant SaaS.

This work replaces the hand-written page with a real frontend stack so the dashboard can be maintained, extended and shipped, and adds the minimum backend changes a hosted instance needs to be safe to put on the internet.

## Goals

1. Rebuild the dashboard in **Vite + TypeScript + React** with **feature parity** with today's `index.html` (listed below).
2. A **login screen** gating the dashboard with a per-instance shared password.
3. Polling `/api/state` must **not disturb what the user is doing** (open drawer scroll position, half-typed input, hover tooltip, active filter).
4. **One deployable container** per business: Node is used only at build time; the runtime image runs Python only and serves the built frontend.
5. A local dev loop: `npm run dev` with hot reload against a running `engine.py`.

## Non-goals

- Multi-tenancy, sign-up, per-user accounts, roles (that's option B, later).
- Rewriting the engine (extraction, OCR, reconciliation, `state.json` persistence, threading model).
- Replacing Ollama or bundling it in the image. The instance reaches Ollama via a configurable URL.
- TLS termination. A reverse proxy (Caddy/Traefik/nginx) in front of each instance handles HTTPS; documented, not built.
- Visual redesign. Port the existing look as-is.
- Google Drive or other cloud connectors to replace "watch a folder by path".
- Routing / multiple pages beyond login + dashboard.

## Anti-goals (failure even if it "works")

- A hosted instance that lets an unauthenticated visitor read state, read files, or upload.
- A hosted instance that lets any user point the server at arbitrary server paths ("watch a folder by path").
- The 3-second poll resetting the drawer's scroll, closing the drawer, clearing the upload message, or killing the timeline tooltip.
- Breaking the existing local workflow: `python3 engine.py` locally must still work (with a built frontend present).

## Constraints

- Engine stays stdlib Python (no Flask/FastAPI introduced in this work). Pillow remains optional.
- Node v26 / npm 12 are available on the dev machine; Docker 28.
- Today's API, which the frontend must keep using:
  - `GET /api/state` → `{status, files, items, log, roots, reconciled_at, today, model, business, watched}`; each item has `title, why, kind, priority, status, due, days, owner, issues[{label, detail}], sources[{file, start, end, match, evidence, context[[n, line]]}]`. Each file has `hash, items, note, kind, reader, vision?, tesseract?`.
  - `GET /api/file?key=<rel>` → raw bytes (images only shown).
  - `POST /api/upload?name=<rel path>` (raw body) → `{saved}`.
  - `POST /api/folders` `{path, remove}` → `{roots}` / `{error}`.
- Items have no stable id; today's page uses the array index. Keep that, but see "Item identity" below.

## Approaches considered

1. **Vite + TS, no framework** — smallest change, but keeps manual "redraw everything" rendering, which is the source of the poll-vs-user-state bugs and scales poorly as screens are added.
2. **Vite + TS + React** — component rewrite; most widely known, biggest ecosystem (data fetching, testing). More tooling. **Chosen.**
3. **Vite + TS + Svelte** — less code, CSS carries over easily; smaller talent pool and ecosystem.

The owner picked 2 because the dashboard is becoming an app (filters, drawer, uploads, login) and it will be relied on and maintained by others.

## Decisions

### Frontend (owner-decided: Vite + TypeScript + React)

Builder's/assistant's calls, marked as such:

- **Location:** `web/` at repo root, its own `package.json`. Build output `web/dist/` (git-ignored). *(call)*
- **Package manager:** npm, lockfile committed. *(call)*
- **TypeScript strict.** API response types hand-written in `web/src/api/types.ts` from the shapes above. *(call)*
- **Data fetching:** TanStack Query. `useQuery(['state'], …, {refetchInterval: 3000})`; mutations for upload / folders invalidate `state`. Structural sharing keeps unchanged data referentially stable so components don't re-render needlessly. *(call)*
- **Styling:** port the existing CSS nearly verbatim into `web/src/styles.css` (global, same class names, same CSS variables, same light/dark handling). No Tailwind, no CSS-in-JS. *(call — keeps the look identical and the diff reviewable)*
- **No router.** App shows `<Login>` or `<Dashboard>` based on auth state. *(call)*
- **Tooling:** ESLint (typescript-eslint + react-hooks), Prettier, Vitest + React Testing Library. *(call)*
- **Dev server:** Vite proxies `/api` to `http://127.0.0.1:8765`. *(call)*

### Component breakdown (parity list)

Every one of these exists in today's `index.html` and must exist after:

- **TopBar** — brand, business name, status pill (busy pulse when `status !== "watching"`, text `"{status} · {model}"`), "Add data" button. Text "on this computer" changes to "on this server" for hosted mode.
- **Greeting** — "Good morning. It's {date}." and summary line (now/week counts, file count, ranked-at).
- **KpiTiles** — five tiles (Needs you now, Due this week, Discrepancies, Customers waiting, Files read); clicking toggles a filter; active tile outlined.
- **Timeline** — SVG, 7 days back to 14 ahead, past-due band, Monday gridlines, month labels, "today" line, stacked dots coloured by priority/done, yellow issue dot, hover tooltip (fixed-position, follows mouse), click opens drawer, undated-count hint.
- **Board** — three columns (Needs you now / This week / Later or undated) with the same bucketing and sort as `buckets()`; filters `now`/`week` collapse to one column, `issues`/`waiting` filter cards.
- **ItemCard** — priority or Done badge, issue badge, due text (relative, late in red), title, why, owner, kind, source chips (struck-through when quote missing); selected state.
- **DoneList** — collapsible `<details>` with count.
- **SidePanels** — Discrepancies list (click opens item), Sources list (per-file icon by reader, bar of item counts, "can't read yet"/"error"), Activity log (auto-scrolls to bottom on new lines).
- **ItemDrawer** — facts, discrepancies, sources with match badge, line-numbered excerpt with highlighted hit lines, scan image + reader info for image files, model quote; closes on scrim click, Close button, Escape. **Must keep scroll position across polls** (React gets this for free as long as the drawer isn't remounted).
- **AddDataSheet** — drop hint, "Add files…", "Add a folder…" (webkitdirectory), upload progress/result message; page-wide drag-and-drop overlay with recursive directory walking (`webkitGetAsEntry`). "Watch a folder in place" form + roots list **only when the server reports it is allowed** (see below).

Pure logic (`buckets`, KPI counts, due-text formatting, timeline layout maths) goes in plain TS modules with Vitest unit tests; components get a few RTL tests (filter toggling, drawer open/close, login flow).

### Item identity

Index-as-id stays (the server owns ordering). The drawer stores the selected index; if a poll changes the item count, the drawer shows whatever is at that index — same as today. Adding stable ids is left for a later engine change. *(call — out of scope, noted)*

### Backend changes (minimum for hosting)

All in `engine.py`, stdlib only:

1. **Serve the built frontend.** `GET /` and `GET /assets/*` serve from `web/dist/` with correct content types; hashed assets get long-cache headers, `index.html` gets `no-store`. Path traversal outside `web/dist` is refused. If `web/dist` is missing, `/` returns a plain message telling the developer to run `npm run build` (the old `index.html` is deleted).
2. **Bind address/port from env:** `AMADEUS_HOST` (default `127.0.0.1`), `AMADEUS_PORT` (default `8765`). Docker sets `0.0.0.0`.
3. **Ollama URL from env:** `AMADEUS_OLLAMA` (default `http://127.0.0.1:11434`), since in a container Ollama is elsewhere.
4. **Shared-password login**, enabled when `AMADEUS_PASSWORD` is set (unset = local mode, no login, current behaviour):
   - `POST /api/login {password}` → constant-time compare (`hmac.compare_digest`); on success sets a random session token cookie (`HttpOnly; SameSite=Strict; Path=/`, plus `Secure` when `AMADEUS_SECURE_COOKIE=1`), 7-day expiry. Sessions kept in memory (restart = log in again — acceptable).
   - `POST /api/logout` clears it.
   - `GET /api/session` → `{authenticated: bool, auth_required: bool, hosted: bool}`; always allowed. Frontend calls this first to decide Login vs Dashboard.
   - Every other `/api/*` returns 401 without a valid session. Frontend treats any 401 as "show login".
   - Simple brute-force brake: after 5 failed logins from one IP in a minute, reply 429 for a minute.
5. **Hosted mode** = `AMADEUS_PASSWORD` set. In hosted mode `POST /api/folders` returns 403 and `/api/session` reports `hosted: true` so the UI hides the "watch a folder" section and says "on this server". Folders already in `state.json` roots keep being watched (they were configured by the operator).
6. **Upload size cap:** `AMADEUS_MAX_UPLOAD_MB` (default 25); larger → 413.
7. The existing `SPIKE_*` env vars keep working unchanged.
8. **"Today" moves forward.** *(call — a hosted instance runs for weeks; a date frozen at startup makes every "late"/"this week" wrong from day two.)* When `SPIKE_TODAY` is unset, the engine uses the current date everywhere: prompts are built at call time, `days` is recomputed from `due` on each `/api/state` response, and `today` in the response is the current date. When the date changes, the watcher re-runs the reconcile (ranking) pass once, without re-extracting files. `SPIKE_TODAY` still pins the date for the sample data.
9. **Operator-chosen folders in hosted mode.** *(call)* `AMADEUS_ROOTS` (`:`-separated paths inside the container, typically bind mounts under `/data`) sets watched roots at startup, alongside `watched/`. In hosted mode the UI shows no server paths: `/api/state` omits `watched` and `roots`, and file keys under an extra root are shown relative to that root, prefixed by its folder name (no absolute paths).
10. **Login lockout behind a proxy.** *(call)* By default the failure counter is per instance: 10 failures in a minute → 429 for a minute. With `AMADEUS_TRUST_PROXY=1`, it counts per client IP taken from the **last** `X-Forwarded-For` entry (the one the proxy appended), using the 5-per-minute limit from (4). The README tells operators to set it behind their proxy.
11. **Refuse unsafe startup.** *(call)* If the bind host is not loopback and `AMADEUS_PASSWORD` is unset, the engine exits with a clear error. The Docker image binds `0.0.0.0`, so a forgotten password fails loudly instead of exposing data.

### Packaging

- **Dockerfile** (multi-stage): stage 1 `node` image runs `npm ci && npm run build` in `web/`; stage 2 `python:3.12-slim` with `tesseract-ocr` + English data and `pillow`, copies `engine.py` and `web/dist/`, runs `python engine.py`. `watched/` and `state.json` live under a volume (`/data`), so `WATCHED`/`STATE` paths become configurable via `AMADEUS_DATA` (default: repo dir, as today).
- **One Ollama per business** *(owner-decided)*: each business's files are only ever processed by its own model server; no sharing between instances. The README states this as the supported setup and does not document sharing.
- **`docker-compose.example.yml`** showing one business instance + its own Ollama service (private network, not exposed) + env vars + an init step that pulls the text and vision models. Documentation, not a production orchestrator.
- **README** updated: local dev (two terminals: `engine.py` and `npm run dev`), local run (`npm run build` once, then `python3 engine.py`), hosting (image, env vars, put HTTPS proxy in front, set `AMADEUS_SECURE_COOKIE=1`). The "no file leaves the computer" claim is reworded to cover both modes.

## Left to the builder

- Exact file/component split inside `web/src`, hook names, test granularity beyond the minimums above.
- Lint rule details, Prettier config.
- Whether the timeline is one component or split into axis/dots.
- How to structure `engine.py`'s handler additions, as long as it stays stdlib and the behaviour above holds.
