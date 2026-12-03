# Web Worker Guide (`web_worker.md`)

> **Who is this for?**
> Any **Web Worker** invoked by the Orchestration Agent to build or refine UI components, pages, charts, or API hooks inside `all_in_one_web/`. Read **`AGENT.md`** before starting.

---

## 1. Scope & Boundaries
- **Owned Directory:** Exclusively `all_in_one_web/` (`src/`, `index.html`, `package.json`, `vite.config.ts`, `nginx.conf`, `Dockerfile`).
- **Gateway Responsibilities (`.agent/gateways/`):**
  - **Read First:** Read **`.agent/gateways/api_web_gateway.md`** before coding. Every type in `src/types/api.ts`, request in `src/services/hfApi.ts`, query bound (`limit`/`offset`/`maxLength`), and error handler must match the live API contract.
  - **Unidirectional Consumer:** `web_worker` never edits gateway files or backend code; it strictly consumes `api_web_gateway.md`.
- **Do Not Touch:** `all_in_one_api/`, `all_in_one_dbt/`, `all_in_one_orchestration/`, and `docker-compose.yml` unless explicitly instructed.

---

## 2. Stack & Architectural Standards
- **Stack:** React 18 + TypeScript (`strict: true`, `noUnusedLocals: true`, `noUnusedParameters: true`) + Vite 6 + Tailwind CSS v4 + React Router + TanStack Query v5 + Recharts + Lucide Icons.
- **Modular Separation:**
  - `src/types/` -> Strict TypeScript types matching FastAPI schemas (zero `any`).
  - `src/lib/` -> Pure utilities (`apiClient.ts`, `formatters.ts`, `exportCsv.ts`).
  - `src/services/` -> Endpoint calls (`hfApi.ts`).
  - `src/hooks/` -> TanStack Query hooks and `hfQueryKeys` factory.
  - `src/context/` -> Shared client state (`CompareContext`, `ToastContext`).
  - `src/components/` & `src/pages/` -> Focused, maintainable UI modules.
- **Monorepo & API Rules:**
  - `model_id` contains `/` (`org/model`): always use per-segment `encodeModelIdPath()`, never `encodeURIComponent(modelId)` or raw `encodeURI`.
  - Respect SlowAPI `30/minute`: keep TanStack Query caching (`staleTime: 60_000`), debounce search inputs (`>= 300ms`), gate dependent drawer queries (`modelQuery.isSuccess`), and handle `429` cleanly.
  - 3.28M-row discipline: keep default page sizes small (`20`/`24`) and clamp URL `page` parameters to safe integers (`[1..10000]`).

---

## 3. Visual Quality, Theming & Security Rules
- **Dual Theme Support (Light & Dark):** Every page, card, table, badge, scrollbar, and chart must maintain crisp contrast in both `:root` (Warm Parchment) and `.dark` (16-Bit Midnight Indigo).
- **Recharts Discipline:**
  - Every `<Tooltip>` must explicitly set `contentStyle`, `itemStyle={{ color: "var(--text)" }}`, and `labelStyle={{ color: "var(--text)", fontWeight: 600 }}`.
  - Horizontal `BarChart`s must set `YAxis interval={0}` with sufficient dynamic height and right margin so labels never clip.
- **Overflow & Responsive Safety:** Full-bleed bands with balanced inner containers (`max-w-[1360px]`); navigation collapses cleanly into a dropdown menu on `< lg` screens (zero horizontal overflow); long strings use `truncate` + `title`.
- **XSS & Storage Safety:** Never use `dangerouslySetInnerHTML` or `innerHTML`; external links (`huggingface.co`) require `target="_blank" rel="noopener noreferrer"` + `encodeModelIdPath()`; wrap `localStorage` access in `try/catch`.

---

## 4. Mandatory Verification
If Node.js is not installed on the host, build verification runs via multi-stage Docker (`tsc --noEmit && vite build`):
```bash
docker compose up -d --build --no-deps web
```
Then confirm affected routes return `HTTP 200` on `http://localhost:8080`.

---

## 5. Mandatory Handoff Report Format
1. **Modified / Added Files:** Role of each changed component/page and rationale.
2. **New NPM Packages (`package.json`):** Package + rationale, or "None".
3. **API & Gateway Alignment:** Endpoints consumed from `.agent/gateways/api_web_gateway.md` and cache/debounce strategy.
4. **Theme, Responsive & Security Check:** Light/dark contrast, Recharts tooltips, narrow/wide viewport checks, zero XSS/`any`.
5. **Verification Result:** TypeScript/Vite build and live route verification summary.
