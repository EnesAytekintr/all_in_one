# Change & Decision Log (`EXPLANATION.md`)

> **Why does this file exist?**
> This file records the work performed by agents across the repository — especially changes to the core platform outside the web app (`all_in_one_api`, `all_in_one_dbt`, `all_in_one_orchestration`, `docker-compose.yml`) and their technical rationale — clearly and transparently in one place so maintainers and contributors never lose sight of how the codebase evolved.

---

## 2026-11-29 — Step 1: Modern Modular Web Application (`all_in_one_web`) & Live FastAPI Integration

### Core System Changes (Non-Web)
1. **[all_in_one_api/main.py](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/main.py)**
   - **What was done?** Added `CORSMiddleware` (`allow_methods=["GET", "OPTIONS"]`, `CORS_ORIGINS` environment variable, default `*`).
   - **Why was it done?** Required so browser requests from a different origin/port (e.g., Vite dev server `:5173` or a separate frontend domain) can read `FastAPI` responses. In production, `CORS_ORIGINS` must be restricted (see `DEPLOY.md`).
   - **Verification:** `pytest all_in_one_api/tests` (14/14 passed) + live request with `Origin` header verified `HTTP 200 OK`.

2. **[docker-compose.yml](file:///home/enes/Desktop/Projects/all_in_one/docker-compose.yml)**
   - **What was done?** Added `web` (`hf_web_service`, `${WEB_PORT:-8080}:80`, `depends_on: [api]`) as the 4th service on the `hf_net` network.
   - **Why was it done?** Eliminates any host Node.js requirement; the multi-stage Docker image (`node:22-alpine` -> `nginx:1.27-alpine`) builds and serves the application via Nginx and reverse-proxies `/api/` requests directly to `http://api:8000` over the internal Docker network.

### Web Application (`all_in_one_web/`)
Replaced the old static prototype with a modular **React 18 + TypeScript (strict) + Vite 6 + Tailwind CSS v4 + TanStack Query v5 + Recharts + Lucide** foundation:
- **`src/types/api.ts`**: Strict TypeScript types matching FastAPI Pydantic schemas 1-to-1.
- **`src/lib/apiClient.ts`**: `AbortController` timeout (`12s`), structured `ApiError` (`404`/`422`/`429`/offline), and per-segment path encoding (`encodeModelIdPath`) for `model_id` values containing `/`.
- **`src/services/hfApi.ts`**: Service functions covering all 11 initial FastAPI endpoints.
- **`src/hooks/useHfQueries.ts`**: Centralized `hfQueryKeys` factory, `staleTime: 60s` (SlowAPI `30/min` friendly), `keepPreviousData` for seamless pagination, and smart retry disabling for `404`/`422`/`429`.
- **`src/components/`**: Dedicated single-responsibility components:
  - `layout/` (`Topbar` live `/health/` indicator + manual refresh + theme switch, `Footer`),
  - `ui/` (`Badge`, `Skeleton`, `ErrorState`),
  - `overview/KpiGrid.tsx` (`/analytics/summary` KPI cards),
  - `models/ModelsSection.tsx` (server-side `pipeline_tag`/`license`/`gated_status` filters, Downloads/Likes sorting, pagination, page search),
  - `analytics/AnalyticsSection.tsx` & `TagsSection.tsx` (interactive Recharts horizontal bar charts + tag cards),
  - `authors/AuthorsSection.tsx` (clickable leaderboard cards),
  - `drawers/DetailDrawer.tsx` (both Model Detail `/models/{id}` and Author Models `/authors/{author}/models` panels).
- **`Dockerfile` & `nginx.conf`**: Multi-stage production build (`tsc --noEmit && vite build`), gzip compression, immutable `/assets/` caching, SPA fallback, and `/api/` reverse proxy.

### Project Governance Files
- Created and maintained `DEPLOY.md`, `EXPLANATION.md`, and `AGENT.md`.

---

## 2026-11-29 — Step 2: Multi-Page SPA (`react-router-dom`), Power BI-Style Slicer & Model Comparison (`feat/web-app`)

### Git & Governance Changes
- **[.gitignore](file:///home/enes/Desktop/Projects/all_in_one/.gitignore)**: Added `all_in_one_web/node_modules/` and `all_in_one_web/dist/`.
- Created clean baseline commit on `feat/web-app` (`632778f` — `feat(web): connect React+TS app to FastAPI with Docker/Nginx`).
- **Core system changes:** **None** (all new features built strictly inside `all_in_one_web/`).

### Web Application Enhancements (`all_in_one_web/`)
1. **Instant Multi-Page Routing (`react-router-dom` BrowserRouter)**
   - `/` ([OverviewPage.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/pages/OverviewPage.tsx)): KPI cards, Top 6 model preview, and clickable analytics overview.
   - `/models` ([ModelsPage.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/pages/ModelsPage.tsx)): Left Slicer panel + live models table + pagination + compare selection.
   - `/analytics` ([AnalyticsPage.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/pages/AnalyticsPage.tsx)): Recharts task/license charts (clicking a bar navigates to `/models` pre-filtered) + popular tags.
   - `/authors` ([AuthorsPage.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/pages/AuthorsPage.tsx)): Filterable and sortable author leaderboard.
   - `/compare` ([ComparePage.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/pages/ComparePage.tsx)): Side-by-side comparison matrix for up to 4 models + Recharts Downloads/Likes comparison charts.
2. **Power BI-Style Slicer Panel ([SlicerPanel.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/components/slicer/SlicerPanel.tsx))**
   - Searchable slicer lists for Task (`pipeline_tag`) and License (`license`), Access (`gated_status`) and Sort tiles, active filter chips, and URL query sync (`?pipeline=...&license=...&gated=...&page=...`).
3. **Model Comparison ([CompareContext.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/context/CompareContext.tsx), [CompareDock.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/components/compare/CompareDock.tsx))**
   - `localStorage`-persisted comparison list (max 4 models), floating bottom quick-access dock, add/remove toggles from table rows and detail drawer, winning metric highlights, and engagement ratio (`Likes / 10K Downloads`).

### Chart Fixes (`AnalyticsSection.tsx` & `ComparePage.tsx`)
- Added `interval={0}` on Recharts `YAxis` and dynamic container height (`items.length * 34px`) so cramped category labels never hide odd-indexed categories.
- Widened axis area, added `truncateLabel` to prevent left clipping of long labels, and set right margin to `28px` to avoid right-edge X-axis clipping.

### Theme-Aware Scrollbars (`src/index.css`)
- Added `color-scheme: light` on `:root`, `color-scheme: dark` on `.dark`, and `--scrollbar-thumb` variables for thin theme-matched scrollbars across Firefox and Chromium/Safari.

---

## 2026-11-29 — Step 3: UI Polish & Additional Visualizations (`feat/ui-polish`)

- **Core system changes:** **None** (all changes under `all_in_one_web/`).
- **New Visualizations ([AnalyticsInsights.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/components/analytics/AnalyticsInsights.tsx)):**
  - **License Market Share Donut Chart** (center licensed-model counter, clickable slices, and custom legend linking to `/models?license=...`).
  - **Pipeline Efficiency (Avg Downloads per Model)** horizontal bar chart (`total_models >= 50` categories, clickable `/models?pipeline=...`).
- **Productivity & Micro-Interactions:**
  - [ToastContext.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/context/ToastContext.tsx): Auto-dismissing toast notifications for copy, CSV export, and compare actions.
  - [exportCsv.ts](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/lib/exportCsv.ts): One-click RFC 4180 CSV export on `/models` and `/compare` plus clipboard `model_id` copy.
  - [TagsSection.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/components/analytics/TagsSection.tsx): Tag search, popularity meter bar, and one-click copy.
  - [KpiGrid.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/components/overview/KpiGrid.tsx), [index.css](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/index.css), [App.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/App.tsx): Automatic scroll-to-top on route navigation and KPI styling refinements.

### UI Bug Fixes & Configurable CSV Export
- **Donut & Chart Tooltip Contrast:** Added `itemStyle` and `labelStyle` (`color: var(--text)`) to all Recharts `<Tooltip>` components to fix unreadable dark-on-dark tooltip text.
- **Models Table Overflow Fix ([ModelsPage.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/pages/ModelsPage.tsx)):** Controlled truncation (`truncate` + `title`) on long task/license/model names, responsive `xl` visibility for `Library`, and sticky right-aligned `Compare` column to eliminate clipping.
- **Custom Row-Count CSV Export ([CsvExportPopover.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/components/models/CsvExportPopover.tsx)):** Users can specify between `1` and `10,000` rows (or pick quick presets) and download directly from FastAPI starting at rank #1 (`offset=0`) with all active slicer filters applied.

---

## 2026-11-30 — Step 4: Server-Side Search & Filtered Sorting Across 3.28M Models (`feat/api-model-search`)

### Core System Changes (Non-Web)
- **[all_in_one_api/routers/models.py](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/routers/models.py)**
  - **What was done?** Added two optional parameters to `GET /api/v1/models/`: `search` (`model_id ILIKE '%...%'`) and `sort_by` (`Literal["model_id", "downloads", "likes", "last_modified"]`, defaulting to legacy `"model_id"`). Added `model_id ASC` as deterministic tie-breaker.
  - **Why was it done?** Prevents filtered slicer views from falling back to alphabetical `model_id` sorting and enables searching across all **3.28M models** instead of only the current 20-row page (zero breaking changes to existing endpoints/schemas).
- **[all_in_one_api/tests/test_models.py](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/tests/test_models.py)**
  - Added async tests for case-insensitive search + `is_current=True` isolation, filtered `downloads`/`likes`/`last_modified` sorting, and `422` validation on invalid `sort_by`.
- **Verification:** `pytest all_in_one_api/tests` (**16/16 PASS**), rebuilt `api` + `web` Docker containers, and verified live against the 3.28M-row database (`?pipeline_tag=text-generation&sort_by=downloads` -> `openai-community/gpt2`, `?search=llama&sort_by=downloads` -> `meta-llama/Llama-3.1-8B-Instruct`).

### Web Application (`all_in_one_web/`)
- [SlicerPanel.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/components/slicer/SlicerPanel.tsx): Unlocked sort controls when filters are active so **Downloads / Likes / Recent** work in every combination.
- [ModelsPage.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/pages/ModelsPage.tsx) & [useHfQueries.ts](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/hooks/useHfQueries.ts): Connected search box to server-side `?q=...` with 350ms debounce and active search chip.
- [CsvExportPopover.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/components/models/CsvExportPopover.tsx): CSV export preserves active `search` and `sort_by` starting from `offset=0`.
- [ModelsPage.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/pages/ModelsPage.tsx): Added `Access (gated_status)` column (`Open` / `Auto` / `Manual` badges) and balanced column widths across all 9 columns without horizontal overflow.

---

## 2026-12-03 — Step 5: SCD Type 2 History Chart, Model Metadata (Tags/Languages/Datasets) & 661K Server-Side Author Search/Sorting (Parallel Worktrees + Deep Review)

### Execution Flow
- Ran `api_worker` (`all_in_one_api/`) and `web_worker` (`all_in_one_web/`) concurrently in isolated git worktrees.
- Orchestrator Security Gate -> integration into main workspace -> live verification -> deep **`review_worker`** audit (`REV-20261203-001`) -> bounced `HIGH`/`MEDIUM` findings back to both workers for remediation -> second live verification completed.

### Core System Changes (Non-Web — `all_in_one_api/`)
1. **[all_in_one_api/data_models.py](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/data_models.py)**
   - **What was done?** Added dynamic version loader for `all_in_one_dbt/hf_models/models/intermediate/_int_models.yml` and ORM models `ModelTag` (`int_model_tags_v*`), `ModelLanguage` (`int_model_language_v*`), and `ModelDataset` (`int_model_dataset_v*`).
   - **Why was it done?** Exposes existing dbt intermediate tag, language, and dataset tables through FastAPI while preserving dynamic dbt versioning.
2. **[all_in_one_api/schemas/models.py](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/schemas/models.py)**
   - **What was done?** Added Pydantic response schema `ModelMetadataResponse(model_id, tags, languages, datasets)`.
3. **[all_in_one_api/routers/models.py](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/routers/models.py)**
   - **New Endpoint — `GET /api/v1/models/history/{model_id:path}`:** Accepts `limit` (`1..500`, default `100`), fetches the most recent `N` SCD Type 2 versions (`ORDER BY dbt_valid_from DESC NULLS LAST, last_modified DESC NULLS LAST, pk_model_version_id DESC LIMIT :limit`), and reverses them in Python into chronological ascending order so `is_current=True` is never dropped; returns `404` when not found and `422` for empty `model_id`. Declared before `/{model_id:path}`.
   - **New Endpoint — `GET /api/v1/models/metadata/{model_id:path}`:** Reads `ModelTag`, `ModelLanguage`, and `ModelDataset` sorted ascending (`limit 500` per table; returns empty lists `[]` for sparse models and `422` for empty `model_id`).
   - **Security & Hardening (`REV-20261203-001` fixes):** Applied `utils.escape_like` (`escape="\\"`) on `GET /api/v1/models/?search=`, capped all `offset` parameters at `le=1_000_000`, and removed redundant SQL `.distinct()` from metadata queries since `int_model_*` already materialize `SELECT DISTINCT`.
4. **[all_in_one_api/routers/author.py](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/routers/author.py)**
   - **What was done?** Added optional `search` (`min_length=1, max_length=200`, `escape_like` + `ilike`), `sort_by` (`Literal["downloads", "likes", "models"]` allowlist), and `offset` cap (`le=1_000_000`) to `GET /api/v1/authors/leaderboard`. 100% backward compatible with existing callers.
5. **[all_in_one_api/rate_limit.py](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/rate_limit.py), [utils.py](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/utils.py), [main.py](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/main.py), [routers/analytics.py](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/routers/analytics.py), [routers/health.py](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/routers/health.py), [Dockerfile](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/Dockerfile), [.dockerignore](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/.dockerignore)**
   - **What was done?** Consolidated all routers onto a single shared `rate_limit.limiter` instance, centralized `escape_like` in `utils.py` (DRY), added `le=1_000_000` to `analytics.py` offsets, updated Uvicorn `CMD` with `--proxy-headers --forwarded-allow-ips=*` so real client IPs work behind Nginx, and added `all_in_one_api/.dockerignore` to prevent accidental `.env` baking into API images.
   - **New Python Dependencies:** None.
6. **[all_in_one_api/tests/test_models.py](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/tests/test_models.py) & [test_author.py](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_api/tests/test_author.py)**
   - **What was done?** Added 9 async tests covering chronological SCD2 history + latest-N `limit` preservation, `/` in `model_id`, `404` & `422` validation (limits, empty `model_id`, int64-overflowing `offset`), sorted metadata & empty lists, author search + `%`/`_`/whitespace LIKE escaping, and `downloads`/`likes`/`models` sorting.
   - **Verification:** `.venv/bin/pytest all_in_one_api/tests -v` -> **25/25 PASS (`0.26s`)**.

### Web Application (`all_in_one_web/`)
- **[types/api.ts](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/types/api.ts), [services/hfApi.ts](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/services/hfApi.ts), [hooks/useHfQueries.ts](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/hooks/useHfQueries.ts):** Added `getModelHistory`, `getModelMetadata` (using `encodeModelIdPath`), updated `getAuthorLeaderboard(AuthorsFilterParams)`, and TanStack Query hooks (`keepPreviousData`, `staleTime: 60_000`).
- **[DetailDrawer.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/components/drawers/DetailDrawer.tsx):**
  - **SCD Type 2 History:** Recharts `AreaChart` (`Downloads`/`Likes` toggle, unique `id` XAxis key, dark/light safe tooltip, naive UTC `Z` normalization) + version history table when `>= 2` snapshots exist, or single-snapshot summary card when `1` snapshot exists.
  - **Tags, Languages & Datasets:** Grouped click-to-copy badges (`Toast`) with collapsible `+N more` toggle above 12 items.
  - Added `modelQuery.isSuccess` guard to prevent wasted parallel history/metadata calls on `404` models and switched external HF link to `encodeModelIdPath`.
- **[AuthorsPage.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/pages/AuthorsPage.tsx) & [ModelsPage.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/pages/ModelsPage.tsx):** 350ms debounced server-side search (`?q=...`), sorting (`?sort=...`), 24-per-page pagination (`?page=...`), safe integer `page` clamping (`1..10000`), `maxLength={200}`, and global rank badge during search.
- **[nginx.conf](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/nginx.conf):** Added `server_tokens off`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Cache-Control: no-cache` on `/index.html`.

---

## 2026-12-04 — Step 6: Cross-Layer Gateways, Deterministic Sync Script & Studio UI Polish

- **Cross-Layer Gateways (`.agent/gateways/` & [sync_gateways.py](file:///home/enes/Desktop/Projects/all_in_one/.agent/scripts/sync_gateways.py)):**
  - Created 4 live-state gateway files (`pipeline_dbt_gateway.md`, `dbt_orchestration_gateway.md`, `dbt_api_gateway.md`, `api_web_gateway.md`) in compact signature format (~69% reduction from 433 to 135 lines, `--check` 4/4 `OK`).
  - Established strict upstream-first flow (`Extracting -> Dagster <-> dbt -> API -> Web`), scoped gateways exclusively to workers, set `review_worker` to explicit user-request only, and codified the sequential-default / parallel-worktree decision rules in `orchestration.md`.
- **Command Palette ([CommandPalette.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/components/ui/CommandPalette.tsx)):** Added global `Ctrl+K` / `Cmd+K` quick-navigation and 350ms debounced live model/author search palette (`enabled` guarded to respect SlowAPI `30/min`).

---

## 2026-12-04 — Step 7: 16-Bit Pixel Art / Neo-Brutalist Web Portal Redesign & Full English Open-Source Localization

- **Core system changes:** **None** (only `all_in_one_web/`, `AGENT.md`, `.agent/**`, `.gitignore`, `reports/README.md`, and Turkish comment removal in `all_in_one_orchestration/requirements.txt`).
- **16-Bit Pixel Art / Neo-Brutalist Design System ([index.html](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/index.html), [index.css](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/index.css), [useTheme.ts](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/hooks/useTheme.ts), [PixelIcons.tsx](file:///home/enes/Desktop/Projects/all_in_one/all_in_one_web/src/components/ui/PixelIcons.tsx)):**
  - Replaced dark-navy dot-grid dashboard layout with Warm Parchment (`#FBF7EA`) light default + 16-Bit Midnight Indigo (`#171525`) dark theme, `0px` sharp corners, `2px-3px` ink borders, hard offset pixel shadows (`.px-card`, `.px-btn`), and custom crisp pixel-art SVGs (`PixelMascotLogo`, `PixelStar`, `PixelCrown`, `PixelHeart`, `PixelDownload`, `PixelSearch`).
  - Removed the `max-w-7xl` layout cap via edge-to-edge tinted bands (`w-full`) with centered `max-w-[1360px]` content, and replaced horizontal-scrolling narrow navbars with a collapsible `MENU` dropdown below `lg` (`1024px`).
  - Kept all data visualizations as **real Recharts charts** styled to match the pixel theme (linear SCD2 `AreaChart` with bordered markers, Donut `PieChart` with crisp ink slice borders, flat solid `BarChart`s with `radius={0}`).
- **Open-Source English Localization & `.gitignore`:**
  - Translated 100% of `all_in_one_web/`, `AGENT.md`, `.agent/**`, and `reports/README.md` into English (`en-US` Intl formatting, `<html lang="en">`) and stripped all code comments from `all_in_one_web/src/`.
  - Updated [.gitignore](file:///home/enes/Desktop/Projects/all_in_one/.gitignore) to track `.agent/` and `reports/README.md` for open-source contributors while keeping generated `reports/REV-*` reports ignored.
- **Verification:** Repo-wide Turkish scan (`0` matches), `sync_gateways.py --check` (4/4 `OK`), Docker `tsc --noEmit && vite build` (`8.0s`, zero errors), and 5/5 SPA routes + `/api/v1/health/` live `HTTP 200 OK`.
