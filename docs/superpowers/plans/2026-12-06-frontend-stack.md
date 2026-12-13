# React Frontend + Hosted Single-Business Deployment — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the hand-written `index.html` with a Vite + TypeScript + React dashboard at feature parity, and make `engine.py` safe to host as one password-protected instance per business, shipped as one Docker image.

**Architecture:** `web/` is a standalone Vite React app built to `web/dist/`; `engine.py` (stdlib Python, still one file) serves `web/dist/` plus the existing JSON API, now gated by a shared-password session cookie when `AMADEUS_PASSWORD` is set ("hosted mode"). A multi-stage Dockerfile builds the frontend with Node and runs Python only.

**Tech Stack:** Python 3.12+ stdlib (`unittest` for tests); Node 26 / npm; Vite, React 19, TypeScript (strict), TanStack Query v5, Vitest + React Testing Library + jsdom, ESLint (typescript-eslint, eslint-plugin-react-hooks), Prettier; Docker.

**Spec:** `docs/superpowers/specs/2026-12-06-frontend-stack-design.md`

## Global Constraints

- `engine.py` stays stdlib-only, one file. Pillow stays optional. No Flask/FastAPI.
- Local mode (no `AMADEUS_PASSWORD`) must behave as today: no login, folder-by-path allowed, absolute paths shown.
- Hosted mode = `AMADEUS_PASSWORD` set.
- Existing env vars `SPIKE_BUSINESS`, `SPIKE_TODAY`, `SPIKE_MODEL`, `SPIKE_VISION` keep working unchanged.
- New env vars and defaults: `AMADEUS_HOST`=`127.0.0.1`, `AMADEUS_PORT`=`8765`, `AMADEUS_OLLAMA`=`http://127.0.0.1:11434`, `AMADEUS_PASSWORD` (unset), `AMADEUS_SECURE_COOKIE` (`1` adds `Secure`), `AMADEUS_TRUST_PROXY` (`1` = per-IP from last `X-Forwarded-For`), `AMADEUS_MAX_UPLOAD_MB`=`25`, `AMADEUS_DATA` (default: repo dir), `AMADEUS_ROOTS` (`:`-separated).
- Session cookie: name `amadeus_session`, `HttpOnly; SameSite=Strict; Path=/`, `Max-Age=604800` (7 days), `Secure` when `AMADEUS_SECURE_COOKIE=1`. Sessions in memory.
- Lockout: with `AMADEUS_TRUST_PROXY=1`, 5 failures/minute per client IP → 429 for 60 s; otherwise 10 failures/minute instance-wide → 429 for 60 s.
- Visuals: port existing CSS verbatim (same class names, variables, light/dark). No Tailwind, no CSS-in-JS, no redesign.
- Status pill text: `"{status} · {model}, on this computer"` in local mode, `"… on this server"` in hosted mode.
- No router. Frontend polls `/api/state` every 3000 ms.
- One Ollama per business; README documents only that.

## Review Focus

1. **Session expires mid-use** (server restart wipes in-memory sessions → poll gets 401) → the login screen appears; no blank page or error toast. Test: Task 7 `shows login when state poll returns 401`.
2. **Items change under an open drawer** (poll returns fewer items than the selected index) → drawer closes instead of crashing; unchanged data keeps drawer scroll. Test: Task 9 `closes drawer when selected index disappears`.
3. **Engine unreachable** (network error on poll) → pill reads `engine not running` and the last good data stays on screen. Test: Task 8 `keeps last data and shows engine not running on network error`.
4. **Upload over the size cap** → server 413 without writing the file; the sheet reports which file was too large and the rest still upload. Tests: Task 3 `test_upload_over_cap_413`, Task 10 `reports too-large files and continues`.
5. **Path traversal** on static assets (`/assets/../../engine.py`, encoded `%2e%2e`) and on `/api/file` with a forged hosted-root key → 404. Tests: Task 4 `test_static_traversal_404`, `test_file_key_outside_roots_404`.

---

## File Structure

**Python**
- Modify `engine.py` — config loading, moving date, auth/sessions/throttle, hosted-mode rules, static serving, hosted root keys.
- Create `tests/__init__.py` (empty), `tests/helpers.py` (start a server on port 0 with a temp data dir), `tests/test_config.py`, `tests/test_dates.py`, `tests/test_auth.py`, `tests/test_static.py`.

**Frontend (`web/`)**
- `package.json`, `package-lock.json`, `vite.config.ts`, `tsconfig.json`, `eslint.config.js`, `.prettierrc`, `index.html`
- `src/main.tsx`, `src/App.tsx`, `src/styles.css`
- `src/api/types.ts`, `src/api/client.ts`, `src/api/hooks.ts`
- `src/lib/priority.ts`, `src/lib/buckets.ts`, `src/lib/format.ts`, `src/lib/timeline.ts`, `src/lib/kpis.ts`, `src/lib/walk.ts`
- `src/components/`: `Login.tsx`, `Dashboard.tsx`, `TopBar.tsx`, `Greeting.tsx`, `KpiTiles.tsx`, `Timeline.tsx`, `Board.tsx`, `ItemCard.tsx`, `DoneList.tsx`, `SidePanels.tsx`, `ItemDrawer.tsx`, `AddDataSheet.tsx`, `Marks.tsx` (Ico, PriBadge, IssueBadge, DoneBadge, DueText, SrcChip)
- `src/test/setup.ts`, `src/test/fixtures.ts`, tests colocated as `*.test.ts(x)`

**Packaging/docs**
- Create `Dockerfile`, `.dockerignore`, `docker-compose.example.yml`. Modify `README.md`, `.gitignore`. Delete `index.html` (repo root).

---

### Task 1: Configuration from env and the startup safety check

**Files:**
- Modify: `engine.py:20-32` (constants), `engine.py:` `__main__` block
- Test: `tests/test_config.py`, create `tests/__init__.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Config: host: str; port: int; ollama: str; password: str | None; secure_cookie: bool; trust_proxy: bool; max_upload_bytes: int; data: pathlib.Path; roots: tuple[pathlib.Path, ...]; today_pin: dt.date | None` with property `hosted -> bool` (`password is not None and password != ""`).
  - `load_config(env: Mapping[str, str]) -> Config`
  - `startup_error(cfg: Config) -> str | None` — message when host isn't loopback (`127.0.0.1`, `::1`, `localhost`) and not hosted; else `None`.
  - Module globals derived from `CONFIG = load_config(os.environ)`: `WATCHED = CONFIG.data / "watched"`, `STATE = CONFIG.data / "state.json"`, `OLLAMA = CONFIG.ollama.rstrip("/") + "/api/chat"`.
  - `__main__` prints `startup_error` to stderr and exits 2 if set; serves on `(CONFIG.host, CONFIG.port)`.

- [ ] **Step 1: Write failing tests** in `tests/test_config.py` (`unittest`):
  - `test_defaults`: `load_config({})` → host `127.0.0.1`, port `8765`, ollama `http://127.0.0.1:11434`, password `None`, `hosted` False, `max_upload_bytes == 25 * 1024 * 1024`, `data == pathlib.Path(engine.__file__).parent`, `roots == ()`, `today_pin is None`.
  - `test_overrides`: `AMADEUS_PORT=9000`, `AMADEUS_MAX_UPLOAD_MB=2`, `AMADEUS_ROOTS=/a:/b`, `AMADEUS_PASSWORD=x`, `AMADEUS_SECURE_COOKIE=1`, `AMADEUS_TRUST_PROXY=1`, `SPIKE_TODAY=2026-10-26` → port 9000, `2*1024*1024`, roots `(Path("/a"), Path("/b"))`, hosted True, both flags True, `today_pin == date(2026,10,26)`.
  - `test_empty_password_is_local`: `AMADEUS_PASSWORD=""` → `hosted` False.
  - `test_startup_error_public_without_password`: host `0.0.0.0`, no password → message containing `AMADEUS_PASSWORD`.
  - `test_startup_ok`: loopback without password → `None`; `0.0.0.0` with password → `None`.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_config -v` → FAIL (`load_config` not defined).
- [ ] **Step 3: Implement** `Config`, `load_config`, `startup_error`, rewire `WATCHED`/`STATE`/`OLLAMA`, and the `__main__` changes. Importing `engine` must have no side effects beyond reading env (state loading stays under `__main__`).
- [ ] **Step 4: Run** `python3 -m unittest tests.test_config -v` → PASS. Also `python3 -c "import engine"` → no output.
- [ ] **Step 5: Commit** `git add engine.py tests/ && git commit -m "engine: read host, port, Ollama, data dir and hosting settings from env"`

---

### Task 2: "Today" moves forward

**Files:**
- Modify: `engine.py` — `TODAY`, `EXTRACT_SYSTEM`, `RECONCILE_SYSTEM`, `extract`, `reconcile`, `annotate`, `scan_once`/`watcher`, `/api/state`
- Test: `tests/test_dates.py`

**Interfaces:**
- Consumes: `CONFIG.today_pin` (Task 1).
- Produces:
  - `today() -> dt.date` — `CONFIG.today_pin or dt.date.today()`.
  - `extract_system(day: dt.date) -> str`, `reconcile_system(day: dt.date) -> str` — today's prompt text with the date filled in (wording unchanged). Replace the two constants; callers pass `today()`.
  - `annotate(items, day: dt.date)` — also sets `it["days"] = (due - day).days if due else None` on each returned copy. `reconcile()` stops computing `days`.
  - `state["ranked_for"]: str | None` — ISO date the last reconcile used; set by `reconcile()`.
  - `needs_rerank(st: dict, day: dt.date) -> bool` — True when `st["items"]` non-empty and `st.get("ranked_for") != day.isoformat()`.
  - `scan_once()` runs `reconcile()` (and saves state) when files changed **or** `needs_rerank(state, today())`; it never re-extracts unchanged files.
  - `/api/state` returns `"today": today().isoformat()` and `annotate(state["items"], today())`.

- [ ] **Step 1: Write failing tests** in `tests/test_dates.py`:
  - `test_annotate_days_from_given_day`: item with `due="2026-10-30"` annotated with `date(2026,10,26)` → `days == 4`; with `date(2026,11,2)` → `days == -3`; `due=None` → `days is None`. (Build an item with one source whose `file` points at a temp file under a patched `engine.WATCHED` containing the evidence.)
  - `test_prompts_carry_date`: `"Monday 26 October 2026" in extract_system(date(2026,10,26))` and same for `reconcile_system`.
  - `test_needs_rerank`: empty items → False; items with `ranked_for="2026-10-26"` and day `2026-10-26` → False; day `2026-10-27` → True; missing `ranked_for` → True.
  - `test_pinned_day_never_moves`: with `engine.CONFIG` replaced by `load_config({"SPIKE_TODAY": "2026-10-26"})`, `today() == date(2026,10,26)`.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_dates -v` → FAIL.
- [ ] **Step 3: Implement** the interfaces above; update every `TODAY` reference (there must be none left: `grep -n TODAY engine.py` empty).
- [ ] **Step 4: Run** `python3 -m unittest discover tests -v` → all PASS.
- [ ] **Step 5: Commit** `git commit -am "engine: use the current date and re-rank once when the day changes"` (add `tests/test_dates.py`).

---

### Task 3: Shared-password sessions, throttle, hosted-mode rules, upload cap

**Files:**
- Modify: `engine.py` — `Handler`, new auth helpers
- Create: `tests/helpers.py`
- Test: `tests/test_auth.py`

**Interfaces:**
- Consumes: `Config`, `CONFIG` (Task 1).
- Produces:
  - `class Sessions: create() -> str` (token = `secrets.token_urlsafe(32)`, expires in 604800 s), `valid(token: str | None) -> bool`, `drop(token: str | None) -> None`. Thread-safe. Uses an injectable `clock: Callable[[], float] = time.time`.
  - `class LoginThrottle(limit: int, window: float = 60, block: float = 60, clock=time.time)`: `blocked(key: str) -> bool`, `fail(key: str) -> None`, `ok(key: str) -> None` (clears that key).
  - `client_key(handler, cfg: Config) -> str` — `"*"` unless `cfg.trust_proxy`, then last comma-separated entry of `X-Forwarded-For` stripped, falling back to `handler.client_address[0]`.
  - Module globals `SESSIONS`, `THROTTLE` (limit 5 if `CONFIG.trust_proxy` else 10).
  - Endpoints:
    - `GET /api/session` (always open) → `{"authenticated": bool, "auth_required": CONFIG.hosted, "hosted": CONFIG.hosted}`; `authenticated` is True in local mode.
    - `POST /api/login {"password"}` → 429 `{"error": "Too many attempts. Try again in a minute."}` if blocked; 401 `{"error": "Wrong password."}` on mismatch (`hmac.compare_digest` on UTF-8 bytes) and `fail`; 200 `{"ok": true}` + `Set-Cookie` per Global Constraints on success. In local mode returns 200 without a cookie.
    - `POST /api/logout` → drops session, sets `amadeus_session=; Max-Age=0; Path=/`, 200.
    - Every other `/api/*` in hosted mode without a valid cookie → 401 `{"error": "login required"}`.
    - `POST /api/folders` in hosted mode → 403 `{"error": "Watching server folders is turned off on hosted instances."}`.
    - `POST /api/upload` with `Content-Length > CONFIG.max_upload_bytes` → 413 `{"error": "File is larger than N MB."}` **before reading the body**; nothing written.
    - `/api/state` in hosted mode omits `watched` and `roots`; adds `"hosted": CONFIG.hosted` in both modes.
- `tests/helpers.py`: `start_server(env: dict) -> tuple[str, Callable[[], None]]` — reloads config into `engine.CONFIG`/globals from `env` with a temp `AMADEUS_DATA`, rebuilds `SESSIONS`/`THROTTLE`, starts `ThreadingHTTPServer(("127.0.0.1", 0), engine.Handler)` in a daemon thread (no watcher), returns base URL and a stop function. Plus `request(url, method="GET", body=None, headers=None) -> (status, headers, bytes)` using `urllib` that returns error statuses instead of raising.

- [ ] **Step 1: Write failing tests** in `tests/test_auth.py`:
  - `test_local_mode_open`: no password → `GET /api/state` 200; `/api/session` → `authenticated` True, `hosted` False.
  - `test_hosted_requires_login`: password `pw` → `/api/state` 401, `/api/file?key=x` 401, `/api/upload?name=a.txt` 401, `/api/session` 200 with `authenticated` False.
  - `test_login_sets_cookie_and_unlocks`: wrong password → 401; right → 200, `Set-Cookie` contains `amadeus_session=`, `HttpOnly`, `SameSite=Strict`, `Max-Age=604800`, no `Secure`; with that cookie `/api/state` 200 and body lacks `"watched"` and `"roots"`, has `"hosted": true`.
  - `test_secure_cookie_flag`: `AMADEUS_SECURE_COOKIE=1` → `Secure` present.
  - `test_logout_revokes`: after logout the old cookie gets 401.
  - `test_folders_forbidden_when_hosted`: logged in, `POST /api/folders` → 403.
  - `test_upload_over_cap_413`: `AMADEUS_MAX_UPLOAD_MB=1`, local mode; with `http.client` send only the request line and headers (`Content-Length: 1048577`, `Connection: close`), no body → 413 and no file under `watched/added/`. (The server decides from the header and closes the connection without reading the body.)
  - `test_throttle_instance_wide`: no trust-proxy: 10 wrong logins → 11th (even with right password) 429.
  - `test_throttle_per_ip_with_trust_proxy`: `AMADEUS_TRUST_PROXY=1`: 5 wrong with `X-Forwarded-For: 1.1.1.1, 9.9.9.9` → next from same header 429; from `X-Forwarded-For: 8.8.8.8` with right password → 200.
  - `test_throttle_expires`: unit-test `LoginThrottle(limit=2)` with a fake clock: 2 fails → blocked; advance 61 s → not blocked.
  - `test_session_expires`: unit-test `Sessions` with fake clock: valid at +604799 s, invalid at +604801 s.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_auth -v` → FAIL.
- [ ] **Step 3: Implement** the interfaces. Put the auth check at the top of `do_GET`/`do_POST` for `/api/*` paths other than `/api/session`, `/api/login`, `/api/logout`.
- [ ] **Step 4: Run** `python3 -m unittest discover tests -v` → all PASS.
- [ ] **Step 5: Commit** `git commit -m "engine: shared-password login, lockout, upload cap and hosted-mode rules"` (with tests).

---

### Task 4: Serve the built frontend; hosted root keys

**Files:**
- Modify: `engine.py` — `do_GET`, `watched_files`, `file_path_for`
- Test: `tests/test_static.py`

**Interfaces:**
- Consumes: `CONFIG.roots`, `CONFIG.hosted`, `tests/helpers.start_server` (Task 3).
- Produces:
  - `DIST = HERE / "web" / "dist"`. `GET /` and `/index.html` → `DIST/index.html` with `Cache-Control: no-store`; `GET /assets/<file>` → file under `DIST/assets` with `Cache-Control: public, max-age=31536000, immutable`; other top-level files in `DIST` (e.g. `favicon.svg`) served with `no-store`. Content types via `mimetypes.guess_type`, default `application/octet-stream`. Resolve with `.resolve()` and refuse (404) anything not inside `DIST.resolve()`; refuse paths starting with `/api`.
  - When `DIST/index.html` is missing: `GET /` → 503, `text/plain`, body `Frontend not built. Run: cd web && npm ci && npm run build`.
  - Roots: `watched_files()` walks `WATCHED`, then `CONFIG.roots`, then `state["roots"]`. Keys: `WATCHED` files → relative path (unchanged); in **hosted** mode, files under a root → `"{root.name}:/{relpath}"`; in local mode → absolute path (unchanged).
  - `file_path_for(key: str) -> pathlib.Path | None` — resolves `name:/rel` against the root whose `.name == name` (first match), absolute keys as today, others under `WATCHED`; returns `None` if the resolved path is not inside its root. `/api/file` returns 404 for `None` or keys not in `state["files"]`. `locate()` treats `None` as "file gone".

- [ ] **Step 1: Write failing tests** in `tests/test_static.py` (each test creates a temp `DIST` by patching `engine.DIST`):
  - `test_serves_index_no_store`: `GET /` → 200, `text/html`, `no-store`.
  - `test_serves_asset_immutable`: `GET /assets/app-abc.js` → 200, `immutable`, JS content type.
  - `test_static_traversal_404`: `/assets/../../engine.py`, `/assets/%2e%2e/%2e%2e/engine.py`, `/../engine.py` → 404.
  - `test_missing_dist_503`: no `index.html` → 503 with body containing `npm run build`.
  - `test_hosted_root_keys`: hosted, `AMADEUS_ROOTS=<tmp>/shop`, file `shop/notes/a.md` → `engine.watched_files()` has key `shop:/notes/a.md`; `file_path_for("shop:/notes/a.md")` is that file.
  - `test_file_key_outside_roots_404`: `file_path_for("shop:/../../etc/passwd") is None`; logged-in `GET /api/file?key=shop:/../../etc/passwd` → 404.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_static -v` → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python3 -m unittest discover tests -v` → all PASS.
- [ ] **Step 5: Commit** `git commit -m "engine: serve web/dist and keep server paths out of hosted file keys"`.

---

### Task 5: Scaffold `web/` with styles, API types and client

**Files:**
- Create: `web/package.json`, `web/vite.config.ts`, `web/tsconfig.json`, `web/eslint.config.js`, `web/.prettierrc`, `web/index.html`, `web/src/main.tsx`, `web/src/App.tsx` (placeholder `<div className="wrap">AMADEUS</div>`), `web/src/styles.css`, `web/src/api/types.ts`, `web/src/api/client.ts`, `web/src/test/setup.ts`, `web/src/test/fixtures.ts`
- Test: `web/src/api/client.test.ts`
- Modify: `.gitignore` (add `web/node_modules/`, `web/dist/`)

**Interfaces:**
- Produces `web/src/api/types.ts`:
  ```ts
  export type Priority = "urgent" | "high" | "normal" | "low";
  export type Kind = "deadline" | "task" | "customer_waiting" | "event" | "money_owed" | "open_decision";
  export interface Issue { code: string; label: string; detail: string }
  export interface Source { file: string; evidence: string; due: string | null;
    match: "exact" | "close" | "missing" | "file gone"; start: number | null; end: number | null; context: [number, string][] }
  export interface Item { title: string; why: string; kind: Kind | string; priority: Priority; status: "open" | "done";
    due: string | null; days: number | null; owner: string | null; issues: Issue[]; sources: Source[] }
  export interface FileInfo { hash: string; note: string | null; kind?: "image"; reader?: string;
    vision?: { model: string; secs: number }; tesseract?: { conf: number; secs: number } }
  export interface AppState { status: string; files: Record<string, FileInfo>; items: Item[]; log: string[];
    reconciled_at: string | null; today: string; model: string; business: string; hosted: boolean;
    watched?: string; roots?: string[] }
  export interface Session { authenticated: boolean; auth_required: boolean; hosted: boolean }
  ```
- Produces `web/src/api/client.ts`:
  - `class UnauthorizedError extends Error`; `class ApiError extends Error { status: number }` (message = server's `error` field when JSON, else status text).
  - `getState(): Promise<AppState>`, `getSession(): Promise<Session>`, `login(password: string): Promise<void>`, `logout(): Promise<void>`, `uploadFile(name: string, file: Blob): Promise<void>` (`POST /api/upload?name=` + `encodeURIComponent(name)`, raw body), `setFolder(path: string, remove: boolean): Promise<string[]>` (returns `roots`). All use `credentials: "same-origin"`; any 401 (except from `login`, which throws `ApiError` with the server message) throws `UnauthorizedError`.
- `fixtures.ts`: `makeItem(over?: Partial<Item>): Item`, `makeState(over?: Partial<AppState>): AppState` — defaults: today `2026-10-26`, model `qwen2.5:3b`, business `Quill & Kettle`, status `watching`, hosted false.
- `package.json` scripts: `dev` (vite), `build` (`tsc -b && vite build`), `test` (`vitest run`), `lint` (`eslint .`), `format` (`prettier --write src`). `vite.config.ts`: React plugin, `server.proxy` `/api` → `http://127.0.0.1:8765`, Vitest `environment: "jsdom"`, `setupFiles: ["src/test/setup.ts"]` (imports `@testing-library/jest-dom/vitest`).
- `styles.css` = lines 8–175 of today's root `index.html`, verbatim, plus `.login` styles (centered `.panel`, max-width 360px).
- `web/index.html`: `<title>AMADEUS</title>`, `<div id="root">`, module script `/src/main.tsx`.

- [ ] **Step 1:** Scaffold with `npm create vite@latest web -- --template react-ts`, then add deps: `npm i @tanstack/react-query` and `npm i -D vitest jsdom @testing-library/react @testing-library/user-event @testing-library/jest-dom prettier`. Replace generated config/source with the files above; delete generated demo assets.
- [ ] **Step 2: Write failing tests** `client.test.ts` (stub `globalThis.fetch` with `vi.fn`):
  - `getState returns parsed json`; `getState throws UnauthorizedError on 401`; `login throws ApiError with server message on 401` (message `Wrong password.`); `uploadFile encodes name` (called with `/api/upload?name=a%2Fb%20c.txt`, method POST); `ApiError carries status 413 and message`.
- [ ] **Step 3: Run** `cd web && npm test` → FAIL.
- [ ] **Step 4: Implement** `client.ts` (and types/fixtures).
- [ ] **Step 5: Run** `cd web && npm test && npm run lint && npm run build` → tests PASS, lint clean, `web/dist/index.html` exists.
- [ ] **Step 6: Commit** `git add web .gitignore && git commit -m "web: Vite React TypeScript scaffold with API client and ported styles"`.

---

### Task 6: Pure dashboard logic

**Files:**
- Create: `web/src/lib/priority.ts`, `buckets.ts`, `format.ts`, `kpis.ts`, `timeline.ts`
- Test: `web/src/lib/*.test.ts`

**Interfaces:** (port today's `index.html` logic — lines 250–341 — exactly)
- `priority.ts`: `PRI: Record<Priority, {tone: Tone; icon: string; label: string; rank: number}>` (urgent critical `!` 0, high serious `↑` 1, normal neutral `·` 2, low neutral `↓` 3); `type Tone = "critical" | "serious" | "warning" | "good" | "neutral"`; `KIND: Record<string, string>` (`deadline` Deadline, `task` Task, `customer_waiting` Customer waiting, `event` Event, `money_owed` Money owed, `open_decision` Undecided); `priMeta(p: string)` (falls back to normal); `toneVar(t: Tone): string`.
- `type Indexed = Item & { id: number }` (id = index in `state.items`) — exported from `buckets.ts`.
- `buckets.ts`: `buckets(items: Indexed[]): { now; week; later; done }` — same rules/sort as today's `buckets()`; `type Filter = "now" | "week" | "issues" | "waiting" | "files" | null`; `applyFilter(list: Indexed[], f: Filter): Indexed[]`.
- `format.ts`: `relDue(days: number | null): string` (`today`, `tomorrow`, `in 3d`, `2d late`, `No date` for null); `dueLabel(due: string, locale?: string): string` (weekday short, day numeric, month short; parse as `due + "T12:00:00"`); `isLate(it: Item): boolean`; `fileBase(path: string): string` (handles `/` and `name:/` keys).
- `kpis.ts`: `kpiTiles(b, items: Indexed[], files: Record<string, FileInfo>): {key: Filter; label: string; tone: Tone; icon: string; value: string; note: string; color: string}[]` — the five tiles with today's labels, notes and colours.
- `timeline.ts`: constants `W=1000, H=150, PAD=28, DAYS=22, START=-7`; `x(day: number): number`; `dayTicks(today: string): {day; date: number; monday: boolean; monthLabel: string | null}[]`; `dots(items: Indexed[]): {id; cx; cy; tone: Tone | "good"; hasIssue: boolean}[]` (stacking 20px per same-day item, priority order); `undatedOpen(items): number`.

- [ ] **Step 1: Write failing tests**:
  - `buckets`: urgent with days 10 → `now`; normal with days -1 → `now`; high days 3 → `week`; normal days 8 → `later`; null days → `later`; done → `done` only; within a bucket urgent before high, then earlier days first.
  - `applyFilter`: `issues` keeps only items with issues; `waiting` only `customer_waiting`; `now`/`week`/`files`/null return the list unchanged.
  - `relDue`: 0 `today`, 1 `tomorrow`, 5 `in 5d`, -2 `2d late`, null `No date`.
  - `fileBase`: `notes/a.md` → `a.md`; `shop:/x/b.png` → `b.png`; `/abs/c.txt` → `c.txt`.
  - `kpiTiles`: with 2 files, one with `note` → files tile value `1/2`, note `1 can't be read yet`; waiting counts only open `customer_waiting`.
  - `timeline.dots`: items with days -8 and 15 excluded; two items on day 2 → cy values differ by 20, urgent lower (larger cy) first; `undatedOpen` excludes done.
- [ ] **Step 2: Run** `npm test` → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npm test && npm run lint` → PASS.
- [ ] **Step 5: Commit** `git commit -m "web: dashboard bucketing, KPI, due-date and timeline logic"`.

---

### Task 7: Session gate, login and logout

**Files:**
- Create: `web/src/api/hooks.ts`, `web/src/components/Login.tsx`
- Modify: `web/src/App.tsx`, `web/src/main.tsx` (wrap in `QueryClientProvider`, `retry: false` for 401s)
- Test: `web/src/App.test.tsx`

**Interfaces:**
- Consumes: `getSession`, `getState`, `login`, `logout`, `UnauthorizedError` (Task 5).
- Produces `hooks.ts`:
  - `useSession(): UseQueryResult<Session>` (key `["session"]`).
  - `useAppState(enabled: boolean): UseQueryResult<AppState>` — key `["state"]`, `refetchInterval: 3000`, `retry: false`; on `UnauthorizedError` it calls `queryClient.setQueryData(["session"], s => ({...s, authenticated: false}))`. `placeholderData: keepPreviousData` is not needed — TanStack keeps last `data` on error.
  - `useLogin()`, `useLogout()` mutations; success invalidates `["session"]` and (login) `["state"]`; logout clears the query cache.
- `App`: loading → nothing; `session.auth_required && !session.authenticated` → `<Login />`; else `<Dashboard hosted={session.hosted} />` (Dashboard placeholder until Task 8).
- `Login`: brand `AMADEUS`, password input (label "Password", `autoComplete="current-password"`), "Log in" `btn-primary`, error text from `ApiError.message` under the field; disables button while pending.
- Logout button: rendered by `TopBar` (Task 8) only when `session.auth_required`; text `Log out`.

- [ ] **Step 1: Write failing tests** (stub `fetch` per URL):
  - `shows dashboard in local mode` (session `{authenticated: true, auth_required: false}`).
  - `shows login when not authenticated`.
  - `logs in and shows dashboard` (type password, submit, session refetch returns authenticated).
  - `shows server error on wrong password` → text `Wrong password.` visible.
  - `shows login when state poll returns 401` (authenticated session, `/api/state` 401 → login screen appears).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** `npm test && npm run lint` → PASS.
- [ ] **Step 5: Commit** `git commit -m "web: login screen and session-gated app"`.

---

### Task 8: Dashboard — top bar, greeting, KPIs, timeline, board, side panels

**Files:**
- Create: `web/src/components/Dashboard.tsx`, `TopBar.tsx`, `Greeting.tsx`, `KpiTiles.tsx`, `Timeline.tsx`, `Board.tsx`, `ItemCard.tsx`, `DoneList.tsx`, `SidePanels.tsx`, `Marks.tsx`
- Test: `web/src/components/Dashboard.test.tsx`

**Interfaces:**
- Consumes: `useAppState`, `useLogout` (Task 7); everything in Task 6.
- Produces:
  - `TopBar` shows a `Log out` button (via `useLogout`) when `hosted`. Timeline dots carry `data-testid="tl-dot"`.
  - `Dashboard({hosted}: {hosted: boolean})` owns `filter: Filter`, `selected: number | null`, `sheetOpen: boolean`; renders TopBar, Greeting, KpiTiles, Timeline, Board + DoneList, SidePanels, and (Tasks 9–10) ItemDrawer and AddDataSheet. Items get `id` = array index.
  - `ItemCard({item, selected, onOpen}: {item: Indexed; selected: boolean; onOpen(id: number): void})`.
  - `onOpen(id)` from cards, timeline dots and discrepancy rows sets `selected`.
- Behaviour to match today exactly (see root `index.html` 348–396 for text): pill busy when `status !== "watching"`; pill text per Global Constraints; on query error that is not `UnauthorizedError`, pill text `engine not running` and last data still rendered; greeting `Good morning. It's {weekday long, day, month long}.`; subtitle counts; KPI click toggles filter, `now`/`week` filters show one column; board columns titles `Needs you now` / `This week` / `Later or undated`; empty column `Nothing here.`; Done summary `Done · N`; discrepancies list with count or `No discrepancies found.`; sources list with reader icon (`⚠` note, `◉` vision, `T` tesseract, `✓` text) and bar; `No files yet.`; activity log auto-scrolls to bottom when its content changes. Timeline tooltip is a fixed-position div showing title, priority label, due, `⚠ N`; hidden on mouse leave.

- [ ] **Step 1: Write failing tests** (render `Dashboard` inside a `QueryClientProvider` with `fetch` stubbed to `makeState(...)`):
  - `renders columns and counts` (3 column headings, card titles present).
  - `KPI click filters to one column and toggles back`.
  - `issues filter keeps only items with issues`.
  - `pill says on this server when hosted`.
  - `keeps last data and shows engine not running on network error` (first fetch OK, second rejects with `TypeError`; advance fake timers 3000 ms → `engine not running` visible and a card title still visible).
  - `timeline renders one dot per dated item in range` (query `[data-testid="tl-dot"]`).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** `npm test && npm run lint && npm run build` → PASS.
- [ ] **Step 5: Manual check:** with sample files in `watched/`, run `SPIKE_BUSINESS="Quill & Kettle, a small online tea shop" SPIKE_TODAY=2026-10-26 python3 engine.py`; `git show 5d64846:index.html > web/public/legacy.html` (do not commit; delete after); `cd web && npm run dev`. Compare `/` with `/legacy.html` in the Vite dev server (both use the proxied API): layout and colours match in light and dark.
- [ ] **Step 6: Commit** `git commit -m "web: dashboard panels, board, timeline and side panels"`.

---

### Task 9: Item drawer

**Files:**
- Create: `web/src/components/ItemDrawer.tsx`
- Modify: `web/src/components/Dashboard.tsx`
- Test: `web/src/components/ItemDrawer.test.tsx`

**Interfaces:**
- Consumes: `Indexed`, `AppState["files"]`, Marks (Task 8).
- Produces: `ItemDrawer({item, files, onClose}: {item: Indexed | null; files: Record<string, FileInfo>; onClose(): void})` — renders scrim + `aside.drawer` with `aria-label="Item detail"`; body class `open` toggled via effect while `item` non-null. Contents per root `index.html` 398–429: facts, discrepancies (or `None found.`), sources with match badge (`Quote found` / `Close match` / `Not in file`), `line A–B`, excerpt with `.hit` rows, image + reader line for image files (`/api/file?key=` + `encodeURIComponent(file)`), `Model quoted: “…”`. Closes on Close button, scrim click, Escape.
- Dashboard: if `selected !== null && selected >= items.length`, set `selected` to null.
- The drawer element must not remount across polls (stable component tree; no `key` tied to data).

- [ ] **Step 1: Write failing tests:**
  - `opens from a card and shows sources` (click card → heading = title, `Quote found` visible).
  - `closes on Escape`, `closes on scrim click`.
  - `shows scan image for image sources` (`img[src="/api/file?key=scan%2Fa.png"]`).
  - `closes drawer when selected index disappears` (open item 2; next poll returns 1 item → drawer gone, no throw).
  - `keeps the same drawer node across polls` (capture `aside` element, advance timer with identical data, `toBe` same node).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** `npm test && npm run lint` → PASS.
- [ ] **Step 5: Commit** `git commit -m "web: item detail drawer with sources and scans"`.

---

### Task 10: Add-data sheet, uploads, drag-and-drop, folder watching

**Files:**
- Create: `web/src/components/AddDataSheet.tsx`, `web/src/lib/walk.ts`
- Modify: `web/src/components/Dashboard.tsx`, `TopBar.tsx` (button toggles `sheetOpen`)
- Test: `web/src/components/AddDataSheet.test.tsx`, `web/src/lib/walk.test.ts`

**Interfaces:**
- Consumes: `uploadFile`, `setFolder`, `ApiError` (Task 5); `queryClient.invalidateQueries({queryKey: ["state"]})` after each batch.
- Produces:
  - `walk.ts`: `type Entry = { file: File; name: string }`; `entriesFromDataTransfer(dt: DataTransfer): Promise<Entry[]>` — recursive `webkitGetAsEntry` walk (port root `index.html` 471–478, 486–489), falls back to `dt.files`.
  - `AddDataSheet({open, onClose, hosted, roots}: {open: boolean; onClose(): void; hosted: boolean; roots: string[]})`. Page-wide drag listeners live in `Dashboard` (dragenter/leave depth counter, `dragging` class on body, overlay `Drop to add to AMADEUS`); a drop opens the sheet and uploads.
  - Upload loop: sequential; message `Adding {name}…` during; at end `Added {ok} of {n} file(s). They'll be read in turn.`; for each `ApiError` with status 413 append ` {name} is too large.` to the final message and continue.
  - Watch-a-folder form and roots list render **only when `!hosted`**; messages as today (`Watching {path}. New files are read within a few seconds.` / `Stopped watching {path}` / server error).
- [ ] **Step 1: Write failing tests:**
  - `uploads picked files sequentially and reports count` (two files → two POSTs in order; `Added 2 of 2 files.` text).
  - `reports too-large files and continues` (first 413 with `{"error": "File is larger than 25 MB."}`, second 200 → message contains `Added 1 of 2 files` and `big.bin is too large`).
  - `hides folder watching when hosted`; `shows roots and removes one when local` (click ✕ → POST `/api/folders` `{path, remove: true}`).
  - `walk.ts`: fake entries tree `dir/{a.txt, sub/b.txt}` → names `dir/a.txt`, `dir/sub/b.txt`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** `npm test && npm run lint && npm run build` → PASS.
- [ ] **Step 5: Commit** `git commit -m "web: add-data sheet with uploads, drag and drop, and folder watching"`.

---

### Task 11: Retire old page, Docker image, compose example, README

**Files:**
- Delete: `index.html` (root)
- Create: `Dockerfile`, `.dockerignore` (`web/node_modules`, `web/dist`, `venv`, `state.json`, `watched/*`, `.git`, `testdocs`, `samples`), `docker-compose.example.yml`
- Modify: `README.md`

**Interfaces:**
- `Dockerfile`: stage `web` from `node:26-slim`: `WORKDIR /web`, copy `web/package*.json`, `npm ci`, copy `web/`, `npm run build`. Stage `app` from `python:3.12-slim`: `apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng`, `pip install --no-cache-dir pillow`, copy `engine.py` to `/app/`, copy `--from=web /web/dist /app/web/dist`, `ENV AMADEUS_HOST=0.0.0.0 AMADEUS_DATA=/data AMADEUS_SECURE_COOKIE=1`, `VOLUME /data`, `EXPOSE 8765`, non-root user `amadeus` owning `/data`, `CMD ["python", "engine.py"]`. Engine must create `/data/watched` on start if missing.
- `docker-compose.example.yml`: services `amadeus` (build `.`, env `AMADEUS_PASSWORD`, `SPIKE_BUSINESS`, `AMADEUS_OLLAMA=http://ollama:11434`, `AMADEUS_TRUST_PROXY=1`, volume `amadeus-data:/data`, port `127.0.0.1:8765:8765` for the proxy) and `ollama` (image `ollama/ollama`, volume `ollama-models`, no published ports), plus a one-shot `ollama-pull` service running `ollama pull qwen2.5:3b && ollama pull granite3.2-vision:2b` against it. Comment at top: one copy of this file per business; put HTTPS in front.
- README: replace "Run it" with **Run locally** (`cd web && npm ci && npm run build`, then the existing commands), **Develop** (terminal 1 `python3 engine.py`, terminal 2 `cd web && npm run dev`), **Host for a business** (compose example, env var table including all `AMADEUS_*` vars with defaults from Global Constraints, one Ollama per business, HTTPS proxy, `AMADEUS_TRUST_PROXY=1` behind it, refuses to start on a public address without a password), **Tests** (`python3 -m unittest discover tests`, `cd web && npm test`). Reword "No file leaves the computer" to: locally nothing leaves your computer; hosted, files stay on that business's own server and its own model.

- [ ] **Step 1:** Delete root `index.html`; run `python3 -m unittest discover tests` → PASS (no test depends on it).
- [ ] **Step 2:** Write `Dockerfile`, `.dockerignore`, compose example.
- [ ] **Step 3: Verify image:** `docker build -t amadeus-priorities .` → success. `docker run --rm -e AMADEUS_PASSWORD= amadeus-priorities` → exits 2 with the `AMADEUS_PASSWORD` message. `docker run -d --name amd -p 127.0.0.1:18765:8765 -e AMADEUS_PASSWORD=pw amadeus-priorities` then `curl -s -o /dev/null -w '%{http_code}' localhost:18765/` → `200`, `curl -s -o /dev/null -w '%{http_code}' localhost:18765/api/state` → `401`; `docker rm -f amd`.
- [ ] **Step 4:** Update README.
- [ ] **Step 5: Full check:** `python3 -m unittest discover tests && (cd web && npm test && npm run lint && npm run build)` → all pass.
- [ ] **Step 6: Commit** `git add -A && git commit -m "Ship as a Docker image per business; retire the hand-written page; document hosting"`.
