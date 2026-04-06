# Sprint 8: Dashboard UI

**Last Updated:** 2026-04-06 (deep research + context7 verification + 5-agent review)

## Goal

Build a visual dashboard for browsing findings, filtering, and viewing evidence. Local web UI (FastAPI + React 19) embedded in pywebview. Frontend served as static assets from FastAPI — no separate dev server in production.

## Prerequisites

- Sprint 2 (Database with findings — verify pagination/filtering/state-update query patterns exist)
- Sprint 4 (Analysis Engine)

---

# Sprint 8a: MVP Dashboard

**Duration:** 2 weeks | **Hours:** 40-60 | **Risk:** Medium

## Tech Stack (Audited + Reviewed April 2026)

| Layer | Technology | Version | Notes |
|-------|-----------|---------|-------|
| Backend | FastAPI | ≥0.115.0 | SSE via `sse-starlette` + `StreamingResponse` |
| Frontend | React 19 | 19.x | No React Compiler (deferred — experimental risk) |
| Bundler | Vite | 7.x | Built-in tsconfig paths, Environment API |
| Styling | Tailwind CSS | v4 | `@tailwindcss/vite` plugin, `@theme` directives |
| Components | shadcn/ui | latest | `npx shadcn@latest init -t vite`, unified `radix-ui` package |
| Data Fetching | TanStack Query | v5 | `useMutation` + `onMutate` for optimistic updates |
| Virtual Scroll | TanStack Virtual | v3 | Framework-agnostic, best-in-class |
| Code Highlighting | Shiki | v4 | `codeToHtml` / `codeToHast` + `createCssVariablesTheme` |
| API Codegen | @hey-api/openapi-ts | latest | Auto-generate TS client from FastAPI OpenAPI schema |
| Desktop Shell | pywebview | latest | Native window loading `127.0.0.1:{port}` |
| Testing | Vitest v4 + Testing Library + Playwright | v4 / v1.58 | Breaking: test options as 2nd arg, flattened pool config |
| Accessibility | axe-core | latest | WCAG 2.2 AA automated checks |

**Dropped from MVP (moved to Sprint 8b):**
- React Compiler (experimental risk, React 19 works fine without it)
- Tremor charts/sparklines (show counts as plain text in MVP)
- Command palette + keyboard navigation (nice-to-have, not MVP)
- Dark mode (ship light-only, add theming in 8b)
- Visual regression tests (baselines meaningless on brand-new UI)

---

## Architecture

```
CLI (Typer) → verdis serve
                ↓
    FastAPI (127.0.0.1:7680)
    ├── /api/* → REST endpoints (OpenAPI auto-generated)
    │   ├── GET  /api/projects            → list projects
    │   ├── GET  /api/findings            → paginated, filtered
    │   ├── GET  /api/findings/:id        → single finding detail
    │   ├── GET  /api/findings/:id/history → triage audit trail
    │   ├── GET  /api/sessions            → analysis history
    │   ├── GET  /api/runs/:id            → analysis run status (SSE fallback)
    │   ├── GET  /api/stream/findings     → SSE (sse-starlette)
    │   ├── POST /api/analyze             → trigger analysis (returns run_id)
    │   ├── PATCH /api/findings/:id/state → triage state change
    │   ├── POST /api/findings/bulk-triage → bulk state changes
    │   └── GET  /api/health              → server health
    ├── Host header validation middleware (DNS rebinding protection)
    ├── Session token auth middleware (X-Session-Token header)
    └── /* → StaticFiles(frontend/dist)  ← embedded React app (mounted LAST)
                ↓
    pywebview (native window)
    └── loads http://127.0.0.1:7680
    └── sets X-Session-Token header via JS bridge (NOT query string)
```

### Type Safety Chain

```
SQLAlchemy Model → Pydantic Finding → FastAPI OpenAPI → @hey-api/openapi-ts → TypeScript types
```

### Security (Localhost Hardening)

- Bind to `127.0.0.1` only (never `0.0.0.0`)
- Host header validation middleware (blocks DNS rebinding)
- CORS: allow only `http://127.0.0.1:{port}` (no wildcard, no `null` origin)
- Session token via `X-Session-Token` header (NOT query string — avoids leaking to logs/Referer/browser history)
- pywebview JS bridge sets the header on all fetch requests
- Auto port discovery (bind to port 0, read back assigned port) to avoid conflicts
- `SameSite=Strict` if cookie-based auth is added later

### State Management

- **Server state:** TanStack Query (findings, projects, sessions, analysis runs)
- **Client state:** React context for UI state (sidebar open/closed, filter selections, active finding)
- No Zustand/Redux needed at this scale — reassess if client state grows

---

## Tasks

### Week 1: Backend + React Shell

- [ ] Set up FastAPI backend (`src/verdis/api/server.py`):
  - Bind to `127.0.0.1` only
  - Host header validation middleware
  - Session token auth via `X-Session-Token` header
  - Async SQLite session dependency (existing `aiosqlite` + `sqlalchemy[asyncio]`)
  - Set `pool_size=2, max_overflow=0` to avoid thread starvation
  - Mount API routers FIRST, then StaticFiles LAST (prevents route shadowing)
- [ ] Create API endpoints (`src/verdis/api/routes/`):
  - `GET /api/projects` — list projects
  - `GET /api/findings?project_id=&severity=&state=&limit=&offset=` — paginated findings
  - `GET /api/findings/:id` — single finding detail
  - `GET /api/findings/:id/history` — triage audit trail
  - `GET /api/sessions?project_id=` — analysis history
  - `GET /api/runs/:id` — analysis run status (SSE fallback/polling)
  - `POST /api/analyze` — trigger analysis (returns `{ run_id }`)
  - `GET /api/health` — server health
  - `PATCH /api/findings/:id/state` — triage state change
  - `POST /api/findings/bulk-triage` — bulk state changes
- [ ] Set up SSE endpoint using `sse-starlette`:
  - `GET /api/stream/findings?run_id=` — live finding stream
  - Check `request.is_disconnected()` in async generator loop (prevent task leaks)
  - Keep-alive pings every 15s during long LLM generations
  - Pattern: async generator yielding `ServerSentEvent` objects
- [ ] Set up React 19 frontend (`src/dashboard/`):
  - Vite 7 with `@vitejs/plugin-react` (NO React Compiler in MVP)
  - Enable `resolve.tsconfigPaths: true` in vite.config.ts
  - Tailwind CSS v4 via `@tailwindcss/vite` plugin:
    ```ts
    // vite.config.ts
    import tailwindcss from "@tailwindcss/vite"
    export default defineConfig({ plugins: [tailwindcss()] })
    ```
  - CSS entry: `@import "tailwindcss"` (not `@tailwind base/components/utilities`)
  - shadcn/ui: `npx shadcn@latest init -t vite`
  - Build output → `frontend/dist/` (served by FastAPI)
- [ ] Set up OpenAPI TypeScript codegen:
  - `@hey-api/openapi-ts` generating from `http://127.0.0.1:7680/openapi.json`
  - npm script: `"codegen": "npx @hey-api/openapi-ts -i http://127.0.0.1:7680/openapi.json -o src/api"`
- [ ] Create app shell:
  - `Layout` component with sidebar navigation, main content area, header
  - `ErrorBoundary` wrapper for graceful error handling
  - Loading skeleton components for each panel
  - `ProjectSelector` in header
- [ ] Install TanStack Query v5 for server state
- [ ] Create `verdis serve` command (`src/verdis/cli/serve.py`):
  - Starts FastAPI with auto port discovery (default 7680)
  - `--port` flag override
  - Generates random session token, passes to pywebview JS bridge
  - Opens pywebview native window

### Week 2: Core Components + Triage + Testing

**Findings:**
- [ ] Create `FindingsPanel` component: virtual scrolling list (TanStack Virtual v3)
  - Severity badges with accessible colors:
    - Critical: `#ef4444` (NOT #dc2626 — fails AA on dark bg) + circle-X icon
    - High: `#f97316` + triangle-! icon
    - Medium: `#a16207` on light / `#eab308` on dark (NOT #eab308 on light — 1.92:1 fail) + diamond icon
    - Low: `#3b82f6` + info-circle icon
  - Confidence badges (verified=green, likely=yellow, possible=orange, uncertain=gray)
  - Icons are REQUIRED alongside colors (not color-only — WCAG + color blindness)
  - Distinct shapes per severity for deuteranopia/protanopia safety
  - ARIA: `aria-rowcount`, `aria-rowindex` on virtual list, live region for count updates
- [ ] Create `FindingCard` component: expandable card with title, severity, description
- [ ] Create `FindingDetail` view: full evidence with Shiki v4 syntax highlighting
  - Use `codeToHtml(code, { lang, theme: 'github-light' })` for MVP (light-only)
  - Dark mode Shiki (using `createCssVariablesTheme`) deferred to Sprint 8b
- [ ] Create `FilterBar` component: severity, state, agent, text search
- [ ] Create `QualityGateBanner`: pass/fail/warning hero metric
  - Ensure sticky banner does not obscure focused elements (WCAG 2.4.11)

**Triage Workflow:**
- [ ] Finding states: Acknowledge, Dismiss (with reason), False Positive, Won't Fix, Reopen
- [ ] Use TanStack Query `useMutation` with `onMutate` for optimistic updates (single pattern):
  - Cancel outgoing refetches: `queryClient.cancelQueries({ queryKey: ['findings'] })`
  - Snapshot previous value for rollback in `onError`
  - Optimistically update cache in `onMutate`
  - Invalidate on `onSettled` for consistency
  - (NO `useOptimistic` — avoid dual optimistic pattern conflict)

**Real-time:**
- [ ] SSE integration with TanStack Query:
  - SSE events trigger `queryClient.invalidateQueries()` (invalidation signal pattern)
  - Live finding count updates during analysis
  - Degraded mode banner when Ollama is unavailable ("Viewing cached results")

**Testing:**
- [ ] API tests: pytest + httpx `AsyncClient`
  - All CRUD endpoints
  - SSE stream lifecycle (`tests/api/test_sse.py`) — connect, receive events, disconnect
  - Security middleware (`tests/security/`) — host validation, token auth, CORS
- [ ] Component tests: Vitest v4 + React Testing Library
  - Core components: FindingsPanel, FilterBar, triage flow
  - Test options as 2nd argument (Vitest v4 syntax)
- [ ] E2E tests: Playwright
  - Critical flow: view dashboard → drill into finding → triage → verify state change
  - Manual keyboard navigation tests (Tab order, Escape, focus restoration)
- [ ] Accessibility: axe-core via `@axe-core/playwright`
  - Run on all main views
  - Target: zero critical/serious violations (not "zero violations" — warn on minor)

---

## Acceptance Criteria (Sprint 8a)

- [ ] `uv run verdis serve` opens pywebview with dashboard at `127.0.0.1:7680`
- [ ] Quality gate banner shows pass/fail at top of dashboard
- [ ] Findings display with filtering, sorting, virtual scrolling
- [ ] Finding detail shows code evidence with Shiki syntax highlighting
- [ ] Triage workflow: acknowledge, dismiss, false positive, won't fix, reopen
- [ ] Real-time updates: start analysis from dashboard, see findings appear live via SSE
- [ ] TypeScript API client is auto-generated from OpenAPI schema
- [ ] Localhost security: Host header validation, `X-Session-Token` header, `127.0.0.1` binding
- [ ] Session token NOT in URL query string
- [ ] API routes mounted before StaticFiles (no route shadowing)
- [ ] SSE endpoint checks `request.is_disconnected()` (no task leaks)
- [ ] Severity colors pass WCAG AA contrast in light mode
- [ ] `make check` passes
- [ ] Playwright E2E tests pass
- [ ] axe-core reports zero critical/serious WCAG violations

---

# Sprint 8b: Dashboard Polish

**Duration:** 1-2 weeks | **Hours:** 30-40 | **Risk:** Low
**Prerequisites:** Sprint 8a complete

## Tasks

**Dark Mode:**
- [ ] Implement three-way toggle: System / Light / Dark
  - Tailwind v4 dark mode via `@custom-variant` directive:
    ```css
    @import "tailwindcss";
    @custom-variant dark (&:where([data-theme=dark], [data-theme=dark] *));
    ```
  - Set `<html data-theme="dark">` via JS (not class-based)
  - `prefers-color-scheme` detection with manual override
  - Store preference in `localStorage`
  - Smooth transitions: `transition: background-color 0.2s, color 0.2s`
  - Dark background: `#0d1117` (not pure black)
  - Severity/chart colors tested for contrast in BOTH modes
- [ ] Shiki dark mode: switch to `createCssVariablesTheme` with `--shiki-*` CSS vars

**Charts & Metrics:**
- [ ] Add Tremor dashboard components (copy-paste pattern, like shadcn):
  - KPI cards (total findings, by severity, by agent)
  - Sparkline trends (findings over time)
  - Agent consensus distribution chart
  - (Tremor wraps Recharts — no separate Recharts dependency needed)

**Command Palette + Keyboard Navigation:**
- [ ] Add shadcn/ui Command component (`npx shadcn@latest add command`):
  - `CommandDialog` with `Cmd+K` trigger
  - Groups: Navigation, Actions (re-run analysis, export SARIF), Filters
  - Each item: `CommandItem` with icon + label + `CommandShortcut`
  - Async items with `Command.Loading` for finding search
  - `useCommandState` hook for enhanced empty state
  - Additional actions: export findings, copy finding permalink, toggle sidebar, bulk triage
- [ ] Install `react-hotkeys-hook` for keyboard shortcuts:
  - `j`/`k` for list navigation, `Enter` to expand, `Esc` to close
  - `g f` go to findings, `g d` go to dashboard (Linear-style chords)
  - `/` for search/filter focus
  - `a`/`d`/`f` for quick triage (acknowledge/dismiss/false-positive)
  - `?` to show keyboard shortcut help overlay (auto-generated from registry)
  - Focus management: skip-to-content link, focus restoration after dialogs

**React Compiler:**
- [ ] Enable `babel-plugin-react-compiler` in Vite config
  - Test thoroughly — React Compiler is still experimental
  - Verify no breakage in TanStack Query hooks or shadcn/ui components
  - Remove any manual `useMemo`/`useCallback` after enabling

**Additional Testing:**
- [ ] Visual regression: Playwright `toHaveScreenshot()` with Docker-based runner for consistency
- [ ] Keyboard navigation Playwright tests (Tab order, chord shortcuts, focus traps)
- [ ] Security middleware dedicated tests
- [ ] Contract testing: OpenAPI schema diff in CI (catch breaking API changes before TS build)
- [ ] Performance: Lighthouse CI or `web-vitals` assertions for virtual scroll with 1000+ findings

**Triage Enhancements:**
- [ ] Add Snooze/Defer state (with date picker for re-surface)
- [ ] Bulk triage UI (select multiple findings, apply action)

---

## Acceptance Criteria (Sprint 8b)

- [ ] Three-way dark mode toggle works (System/Light/Dark)
- [ ] Severity colors pass WCAG AA contrast in both light AND dark modes
- [ ] Command palette opens with `Cmd+K` and supports fuzzy search
- [ ] Keyboard navigation works (j/k/Enter/Esc, `g f`/`g d` chords, `?` help, `/` for search)
- [ ] Tremor KPI cards and sparkline charts display on dashboard
- [ ] Visual regression tests pass in Docker-based Playwright
- [ ] React Compiler enabled without breaking existing functionality
- [ ] Snooze/Defer triage state works with date picker

---

## Claude Code Workflow

### Sprint 8a
```
1. "Let's start Sprint 8a. Set up FastAPI backend with security middleware and API endpoints"
2. Use context7: "Fetch React 19, TanStack Query v5, and Tailwind CSS v4 documentation"
3. "Create the React dashboard shell with Vite 7 + Tailwind v4 (@tailwindcss/vite) + shadcn/ui"
4. "Set up OpenAPI codegen with @hey-api/openapi-ts"
5. "Build FindingsPanel with TanStack Virtual and accessible severity badges"
6. "Build FindingDetail with Shiki v4 (light mode only)"
7. "Add FilterBar and QualityGateBanner"
8. "Implement SSE with sse-starlette + TanStack Query invalidation"
9. "Add triage workflow with useMutation optimistic updates"
10. "Write API tests (including SSE + security middleware)"
11. "Write Playwright E2E + axe-core accessibility tests"
12. /check
```

### Sprint 8b
```
1. "Implement three-way dark mode with Tailwind v4 @custom-variant"
2. "Add Shiki CSS variables theme for dark mode code blocks"
3. "Add Tremor dashboard KPI cards and sparkline charts"
4. "Add shadcn/ui Command palette and react-hotkeys-hook keyboard navigation"
5. "Enable React Compiler and verify no breakage"
6. "Add visual regression tests with Docker Playwright"
7. /check
```

## Key Files

| File | Purpose |
|------|---------|
| `src/verdis/api/server.py` | FastAPI app with security middleware |
| `src/verdis/api/routes/findings.py` | Finding endpoints + SSE stream |
| `src/verdis/api/routes/projects.py` | Project endpoints |
| `src/verdis/api/routes/sessions.py` | Session endpoints |
| `src/verdis/api/middleware.py` | Host validation + session token auth |
| `src/verdis/cli/serve.py` | `verdis serve` command |
| `src/dashboard/src/App.tsx` | React app shell |
| `src/dashboard/src/components/Layout.tsx` | Layout shell with sidebar |
| `src/dashboard/src/components/ErrorBoundary.tsx` | Error boundary wrapper |
| `src/dashboard/src/components/QualityGateBanner.tsx` | Quality gate hero |
| `src/dashboard/src/components/DashboardMetrics.tsx` | KPI cards + charts (Sprint 8b) |
| `src/dashboard/src/components/FindingsPanel.tsx` | Virtual scrolling finding list |
| `src/dashboard/src/components/FindingDetail.tsx` | Finding detail with Shiki |
| `src/dashboard/src/components/FindingCard.tsx` | Expandable finding card |
| `src/dashboard/src/components/FilterBar.tsx` | Filters |
| `src/dashboard/src/components/CommandPalette.tsx` | shadcn/ui Command (Sprint 8b) |
| `src/dashboard/src/components/DarkModeToggle.tsx` | Three-way theme toggle (Sprint 8b) |
| `src/dashboard/src/contexts/UIContext.tsx` | Client-side UI state (sidebar, filters) |
| `src/dashboard/src/api/` | Auto-generated TypeScript client |
| `frontend/dist/` | Built frontend assets (served by FastAPI) |

## NOT in Scope

- Tauri desktop wrapper (future — evaluate PyTauri after web UI works)
- CRDT sync / multi-user (Phase 3)
- Team features (Phase 3)
- Mobile responsive design
- Agent configuration UI
- CodeMirror 6 (replaced by Shiki for read-only display)
- Manual API client (replaced by OpenAPI codegen)
- `tailwind.config.js` (Tailwind v4 uses CSS-first config with `@theme`)
- PostCSS for Tailwind (replaced by `@tailwindcss/vite` plugin)
- `useOptimistic` for triage (use TanStack Query `useMutation` only — avoid dual pattern)

## Review Findings Applied (5-Agent Review — 2026-04-06)

### Backend (applied)
- Session token moved from query string to `X-Session-Token` header
- Added `GET /api/findings/:id/history`, `GET /api/runs/:id`, `POST /api/findings/bulk-triage`
- SSE: document `request.is_disconnected()` cleanup
- StaticFiles mounted LAST after API routers
- aiosqlite: set `pool_size=2, max_overflow=0`

### Frontend (applied)
- Dropped dual optimistic pattern (`useOptimistic` removed, TanStack Query `useMutation` only)
- Removed explicit Recharts dep (Tremor wraps it)
- Added state management section (TanStack Query + React context)
- Added `ErrorBoundary`, `Layout`, loading skeletons to key files

### Testing (applied)
- Added SSE test plan (`tests/api/test_sse.py`)
- Added security middleware tests (`tests/security/`)
- Visual regression deferred to Sprint 8b with Docker Playwright
- Acceptance: "zero critical/serious" instead of "zero violations"
- Added keyboard navigation Playwright tests

### UX & Accessibility (applied)
- Fixed critical red: `#dc2626` → `#ef4444` (passes AA on dark bg)
- Fixed medium yellow: `#eab308` → `#a16207` on light backgrounds
- Added distinct shapes per severity (circle-X, triangle-!, diamond, info-circle)
- Added triage states: Won't Fix, Reopen (plus Snooze/Defer in 8b)
- Added ARIA attributes for virtual scrolling (`aria-rowcount`, `aria-rowindex`)
- Sticky banner: note WCAG 2.4.11 focus-obscured risk

### Scope & Timeline (applied)
- Split into Sprint 8a (MVP, 2 weeks) and Sprint 8b (polish, 1-2 weeks)
- Deferred: React Compiler, dark mode, command palette, keyboard nav, Tremor charts, visual regression
- React Compiler dropped from MVP (highest risk, lowest value)

## Research Sources (April 2026 — verified via context7)

- React 19 stable — `useOptimistic` + `startTransition` pattern, `useActionState` for form actions
- Vite 7.0.0 — RSC template, built-in tsconfig paths, Environment API (Vite 8 beta exists)
- Tailwind CSS v4.2 — `@tailwindcss/vite` plugin, `@custom-variant` for dark mode, `@import "tailwindcss"`
- shadcn/ui — `npx shadcn@latest init -t vite`, Command component wraps cmdk natively
- TanStack Query v5.96 — `useMutation` `onMutate`/`onError`/`onSettled` for optimistic updates
- TanStack Virtual v3.13 — unchanged, still best-in-class
- Shiki v4 — `codeToHtml`, `codeToHast` + `hast-util-to-jsx-runtime`, `createCssVariablesTheme`
- FastAPI — `StreamingResponse` for streaming; SSE via `sse-starlette`
- Tremor — copy-paste component pattern (like shadcn), built on Recharts + Tailwind
- Vitest v4.0 — test options as 2nd arg, flattened pool config, `coverage.include`/`exclude`
- Playwright v1.58 — `toHaveScreenshot()` for visual regression, `@playwright/experimental-ct-react`
- @hey-api/openapi-ts — recommended by FastAPI docs for TS codegen
- DNS rebinding protection — CVE-2025-66414, VS Code/Jupyter session token pattern
- WCAG 2.2 AA — axe-core automated compliance, manual keyboard flow tests
