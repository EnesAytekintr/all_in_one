const data = window.STATIC_DATA;

const state = {
  search: "",
  pipeline: "",
  license: "",
  modelSort: "downloads",
  authorSort: "downloads",
};

function formatCompact(value) {
  if (value === null || value === undefined) return "—";
  if (value >= 1e9) return `${(value / 1e9).toFixed(2)}B`;
  if (value >= 1e6) return `${(value / 1e6).toFixed(1)}M`;
  if (value >= 1e3) return `${(value / 1e3).toFixed(1)}K`;
  return String(value);
}

function formatFull(value) {
  return new Intl.NumberFormat("en-US").format(value);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function encodeModelIdPath(modelId) {
  return String(modelId ?? "")
    .split("/")
    .map((segment) => encodeURIComponent(segment))
    .join("/");
}

function readStorage(key) {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStorage(key, value) {
  try {
    window.localStorage.setItem(key, value);
  } catch {
  }
}

function pixelCrownSvg(fill) {
  return `
    <svg class="pixel-icon" width="16" height="14" viewBox="0 0 12 10" shape-rendering="crispEdges" aria-hidden="true">
      <rect x="1" y="2" width="2" height="5" fill="${fill}"></rect>
      <rect x="5" y="1" width="2" height="6" fill="${fill}"></rect>
      <rect x="9" y="2" width="2" height="5" fill="${fill}"></rect>
      <rect x="1" y="5" width="10" height="3" fill="${fill}"></rect>
      <rect x="1" y="8" width="10" height="1" fill="#1E1B2E"></rect>
    </svg>`;
}

function renderKpis() {
  const { summary } = data;
  const avgDownloads = summary.total_models
    ? Math.round(summary.total_downloads / summary.total_models)
    : 0;
  const kpis = [
    { label: "Tracked Models", value: formatFull(summary.total_models), meta: "GET /api/v1/analytics/summary" },
    { label: "Total Downloads", value: formatCompact(summary.total_downloads), meta: `${formatFull(summary.total_downloads)}` },
    { label: "Active Authors / Orgs", value: formatFull(summary.active_authors), meta: "dim_author_v1" },
    { label: "Avg Downloads / Model", value: formatCompact(avgDownloads), meta: `${formatFull(avgDownloads)} / model` },
  ];

  document.getElementById("kpi-grid").innerHTML = kpis
    .map(
      (kpi, idx) => `
      <article class="kpi-card kpi-accent-${idx}">
        <div class="kpi-label">${kpi.label}</div>
        <div class="kpi-value">${kpi.value}</div>
        <div class="kpi-meta">${kpi.meta}</div>
      </article>`
    )
    .join("");
}

function populateFilters() {
  const pipelineSelect = document.getElementById("pipeline-filter");
  const licenseSelect = document.getElementById("license-filter");

  const pipelines = [...new Set(data.models.map((m) => m.pipeline_tag).filter(Boolean))].sort();
  const licenses = [...new Set(data.models.map((m) => m.license).filter(Boolean))].sort();

  pipelines.forEach((p) => {
    const opt = document.createElement("option");
    opt.value = p;
    opt.textContent = p;
    pipelineSelect.appendChild(opt);
  });

  licenses.forEach((l) => {
    const opt = document.createElement("option");
    opt.value = l;
    opt.textContent = l;
    licenseSelect.appendChild(opt);
  });
}

function renderModels() {
  const tbody = document.getElementById("models-tbody");
  const empty = document.getElementById("models-empty");
  const query = state.search.trim().toLowerCase();

  const filtered = data.models
    .filter((m) => {
      if (state.pipeline && m.pipeline_tag !== state.pipeline) return false;
      if (state.license && m.license !== state.license) return false;
      if (query) {
        const hay = `${m.model_id} ${m.author} ${m.pipeline_tag || ""} ${m.library_name || ""}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    })
    .sort((a, b) => b[state.modelSort] - a[state.modelSort]);

  if (!filtered.length) {
    tbody.innerHTML = "";
    empty.hidden = false;
    return;
  }

  empty.hidden = true;
  tbody.innerHTML = filtered
    .map((m, idx) => {
      const repoName = m.model_id.includes("/") ? m.model_id.split("/").slice(1).join("/") : m.model_id;
      return `
      <tr data-model-id="${escapeHtml(m.model_id)}">
        <td class="col-rank">${idx + 1}</td>
        <td>
          <div class="model-cell">
            <span class="model-name">${escapeHtml(repoName)}</span>
            <span class="model-author">${escapeHtml(m.author)}</span>
          </div>
        </td>
        <td>${m.pipeline_tag ? `<span class="badge badge-sky">${escapeHtml(m.pipeline_tag)}</span>` : `<span class="badge badge-neutral">unspecified</span>`}</td>
        <td>${m.library_name ? `<span class="badge badge-neutral">${escapeHtml(m.library_name)}</span>` : "—"}</td>
        <td>${m.license ? `<span class="badge badge-emerald">${escapeHtml(m.license)}</span>` : "—"}</td>
        <td class="num">${formatCompact(m.downloads)}</td>
        <td class="num">${formatFull(m.likes)}</td>
      </tr>`;
    })
    .join("");
}

function renderPipelines() {
  const maxDl = Math.max(...data.pipelines.map((p) => p.total_downloads));
  document.getElementById("pipelines-list").innerHTML = data.pipelines
    .map((p) => {
      const pct = Math.max(4, (p.total_downloads / maxDl) * 100);
      return `
      <div class="bar-item">
        <div class="bar-top">
          <div class="bar-label-group">
            <span class="bar-title">${escapeHtml(p.pipeline_tag)}</span>
            ${p.dominant_library ? `<span class="badge badge-neutral">${escapeHtml(p.dominant_library)}</span>` : ""}
          </div>
          <div class="bar-stats">
            <span>${formatCompact(p.total_downloads)}</span>
            <span>${p.market_share_percentage}%</span>
          </div>
        </div>
        <div class="bar-track">
          <div class="bar-fill" style="width: ${pct.toFixed(1)}%"></div>
        </div>
      </div>`;
    })
    .join("");
}

function renderLicenses() {
  const maxDl = Math.max(...data.licenses.map((l) => l.total_downloads));
  document.getElementById("licenses-list").innerHTML = data.licenses
    .map((l) => {
      const pct = Math.max(4, (l.total_downloads / maxDl) * 100);
      const gatedClass = l.gated_percentage >= 3 ? "badge-rose" : "badge-amber";
      return `
      <div class="bar-item">
        <div class="bar-top">
          <div class="bar-label-group">
            <span class="bar-title">${escapeHtml(l.license)}</span>
            <span class="badge ${gatedClass}">gated ${l.gated_percentage}%</span>
          </div>
          <div class="bar-stats">
            <span>${formatCompact(l.total_downloads)}</span>
            <span>${l.market_share_percentage}%</span>
          </div>
        </div>
        <div class="bar-track">
          <div class="bar-fill license-fill" style="width: ${pct.toFixed(1)}%"></div>
        </div>
      </div>`;
    })
    .join("");
}

function renderAuthors() {
  const keyMap = {
    downloads: "total_downloads",
    likes: "total_likes",
    models: "total_models",
  };
  const crownFills = ["#FACC15", "#38BDF8", "#FB923C"];
  const sortKey = keyMap[state.authorSort];
  const sorted = [...data.authors].sort((a, b) => b[sortKey] - a[sortKey]);

  document.getElementById("authors-grid").innerHTML = sorted
    .map((a, idx) => {
      const podiumClass = idx < 3 ? ` podium-${idx + 1}` : "";
      const crown = idx < 3 ? pixelCrownSvg(crownFills[idx]) : "";
      return `
      <article class="author-card${podiumClass}">
        <div class="author-head">
          <span class="author-name-wrap">
            ${crown}
            <span class="author-name" title="${escapeHtml(a.author)}">${escapeHtml(a.author)}</span>
          </span>
          <span class="rank-chip">#${idx + 1}</span>
        </div>
        <div class="author-metrics">
          <div>
            <div class="author-metric-label">Downloads</div>
            <div class="author-metric-val">${formatCompact(a.total_downloads)}</div>
          </div>
          <div>
            <div class="author-metric-label">Likes</div>
            <div class="author-metric-val">${formatCompact(a.total_likes)}</div>
          </div>
          <div>
            <div class="author-metric-label">Models</div>
            <div class="author-metric-val">${formatFull(a.total_models)}</div>
          </div>
        </div>
      </article>`;
    })
    .join("");
}

function renderTags() {
  document.getElementById("tags-grid").innerHTML = data.tags
    .map(
      (t) => `
      <article class="tag-card">
        <div class="tag-name">#${escapeHtml(t.tag)}</div>
        <div class="tag-meta">
          <span>${formatFull(t.total_models_using_tag)} models</span>
          <span>${formatCompact(t.total_downloads)} dl</span>
        </div>
      </article>`
    )
    .join("");
}

const drawer = document.getElementById("model-drawer");
const backdrop = document.getElementById("drawer-backdrop");

function openDrawer(modelId) {
  const model = data.models.find((m) => m.model_id === modelId);
  if (!model) return;

  document.getElementById("drawer-title").textContent = model.model_id;
  document.getElementById("drawer-body").innerHTML = `
    <div class="drawer-kpis">
      <div class="drawer-kpi">
        <span>Total Downloads</span>
        <strong>${formatCompact(model.downloads)}</strong>
      </div>
      <div class="drawer-kpi">
        <span>Likes</span>
        <strong>${formatFull(model.likes)}</strong>
      </div>
    </div>

    <dl class="meta-list">
      <div class="meta-row"><dt>Author</dt><dd>${escapeHtml(model.author)}</dd></div>
      <div class="meta-row"><dt>Task (Pipeline)</dt><dd>${escapeHtml(model.pipeline_tag || "—")}</dd></div>
      <div class="meta-row"><dt>Library</dt><dd>${escapeHtml(model.library_name || "—")}</dd></div>
      <div class="meta-row"><dt>License</dt><dd>${escapeHtml(model.license || "—")}</dd></div>
      <div class="meta-row"><dt>Base Model</dt><dd>${escapeHtml(model.base_model || "—")}</dd></div>
      <div class="meta-row"><dt>Gated Status</dt><dd>${escapeHtml(model.gated_status)}</dd></div>
      <div class="meta-row"><dt>Last Modified</dt><dd>${escapeHtml(model.last_modified)}</dd></div>
    </dl>

    <a class="hf-link-btn" href="https://huggingface.co/${encodeModelIdPath(model.model_id)}" target="_blank" rel="noopener noreferrer">
      Open on Hugging Face ↗
    </a>
  `;

  backdrop.hidden = false;
  drawer.classList.add("open");
  drawer.setAttribute("aria-hidden", "false");
}

function closeDrawer() {
  drawer.classList.remove("open");
  drawer.setAttribute("aria-hidden", "true");
  backdrop.hidden = true;
}

function initTheme() {
  const saved = readStorage("hf_pulse_theme");
  const theme = saved || "light";
  applyTheme(theme);

  document.getElementById("theme-toggle").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    applyTheme(next);
    writeStorage("hf_pulse_theme", next);
  });
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  document.getElementById("icon-sun").hidden = theme === "light";
  document.getElementById("icon-moon").hidden = theme === "dark";
}

function bindEvents() {
  document.getElementById("model-search").addEventListener("input", (e) => {
    state.search = e.target.value;
    renderModels();
  });

  document.getElementById("pipeline-filter").addEventListener("change", (e) => {
    state.pipeline = e.target.value;
    renderModels();
  });

  document.getElementById("license-filter").addEventListener("change", (e) => {
    state.license = e.target.value;
    renderModels();
  });

  document.querySelectorAll("[data-sort]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-sort]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.modelSort = btn.dataset.sort;
      renderModels();
    });
  });

  document.querySelectorAll("[data-author-sort]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-author-sort]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.authorSort = btn.dataset.authorSort;
      renderAuthors();
    });
  });

  document.getElementById("models-tbody").addEventListener("click", (e) => {
    const row = e.target.closest("tr[data-model-id]");
    if (row) openDrawer(row.dataset.modelId);
  });

  document.getElementById("drawer-close").addEventListener("click", closeDrawer);
  backdrop.addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDrawer();
  });
}

initTheme();
renderKpis();
populateFilters();
renderModels();
renderPipelines();
renderLicenses();
renderAuthors();
renderTags();
bindEvents();
