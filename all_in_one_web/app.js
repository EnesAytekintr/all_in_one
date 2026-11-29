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
  return new Intl.NumberFormat("tr-TR").format(value);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function renderKpis() {
  const { summary } = data;
  const kpis = [
    { label: "Takip Edilen Model", value: formatFull(summary.total_models), meta: "GET /api/v1/analytics/summary" },
    { label: "Toplam İndirme", value: formatCompact(summary.total_downloads), meta: `${formatFull(summary.total_downloads)}` },
    { label: "Aktif Yazar / Kurum", value: formatFull(summary.active_authors), meta: "dim_author_v1" },
    { label: "Toplam Beğeni", value: formatCompact(summary.total_likes), meta: "fct_model_metrics_v1" },
  ];

  document.getElementById("kpi-grid").innerHTML = kpis
    .map(
      (kpi) => `
      <article class="kpi-card">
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
        <td>${m.pipeline_tag ? `<span class="badge badge-sky">${escapeHtml(m.pipeline_tag)}</span>` : `<span class="badge badge-neutral">belirtilmemiş</span>`}</td>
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
            <span>%${p.market_share_percentage}</span>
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
            <span class="badge ${gatedClass}">gated %${l.gated_percentage}</span>
          </div>
          <div class="bar-stats">
            <span>${formatCompact(l.total_downloads)}</span>
            <span>%${l.market_share_percentage}</span>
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
  const sortKey = keyMap[state.authorSort];
  const sorted = [...data.authors].sort((a, b) => b[sortKey] - a[sortKey]);

  document.getElementById("authors-grid").innerHTML = sorted
    .map(
      (a, idx) => `
      <article class="author-card">
        <div class="author-head">
          <span class="author-name" title="${escapeHtml(a.author)}">${escapeHtml(a.author)}</span>
          <span class="rank-chip">#${idx + 1}</span>
        </div>
        <div class="author-metrics">
          <div>
            <div class="author-metric-label">İndirme</div>
            <div class="author-metric-val">${formatCompact(a.total_downloads)}</div>
          </div>
          <div>
            <div class="author-metric-label">Beğeni</div>
            <div class="author-metric-val">${formatCompact(a.total_likes)}</div>
          </div>
          <div>
            <div class="author-metric-label">Model</div>
            <div class="author-metric-val">${formatFull(a.total_models)}</div>
          </div>
        </div>
      </article>`
    )
    .join("");
}

function renderTags() {
  document.getElementById("tags-grid").innerHTML = data.tags
    .map(
      (t) => `
      <article class="tag-card">
        <div class="tag-name">#${escapeHtml(t.tag)}</div>
        <div class="tag-meta">
          <span>${formatFull(t.total_models_using_tag)} model</span>
          <span>${formatCompact(t.total_downloads)} dl</span>
        </div>
      </article>`
    )
    .join("");
}

/* Detail Drawer */
const drawer = document.getElementById("model-drawer");
const backdrop = document.getElementById("drawer-backdrop");

function openDrawer(modelId) {
  const model = data.models.find((m) => m.model_id === modelId);
  if (!model) return;

  document.getElementById("drawer-title").textContent = model.model_id;
  document.getElementById("drawer-body").innerHTML = `
    <div class="drawer-kpis">
      <div class="drawer-kpi">
        <span>Toplam İndirme</span>
        <strong>${formatCompact(model.downloads)}</strong>
      </div>
      <div class="drawer-kpi">
        <span>Beğeni</span>
        <strong>${formatFull(model.likes)}</strong>
      </div>
    </div>

    <dl class="meta-list">
      <div class="meta-row"><dt>Yazar</dt><dd>${escapeHtml(model.author)}</dd></div>
      <div class="meta-row"><dt>Görev (Pipeline)</dt><dd>${escapeHtml(model.pipeline_tag || "—")}</dd></div>
      <div class="meta-row"><dt>Kütüphane</dt><dd>${escapeHtml(model.library_name || "—")}</dd></div>
      <div class="meta-row"><dt>Lisans</dt><dd>${escapeHtml(model.license || "—")}</dd></div>
      <div class="meta-row"><dt>Base Model</dt><dd>${escapeHtml(model.base_model || "—")}</dd></div>
      <div class="meta-row"><dt>Gated Durumu</dt><dd>${escapeHtml(model.gated_status)}</dd></div>
      <div class="meta-row"><dt>Son Güncelleme</dt><dd>${escapeHtml(model.last_modified)}</dd></div>
    </dl>

    <a class="hf-link-btn" href="https://huggingface.co/${encodeURI(model.model_id)}" target="_blank" rel="noopener noreferrer">
      Hugging Face'te Aç ↗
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

/* Theme Toggle */
function initTheme() {
  const saved = localStorage.getItem("hf_pulse_theme");
  const theme = saved || "dark";
  applyTheme(theme);

  document.getElementById("theme-toggle").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    applyTheme(next);
    localStorage.setItem("hf_pulse_theme", next);
  });
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  document.getElementById("icon-sun").hidden = theme === "light";
  document.getElementById("icon-moon").hidden = theme === "dark";
}

/* Events */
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

/* Init */
initTheme();
renderKpis();
populateFilters();
renderModels();
renderPipelines();
renderLicenses();
renderAuthors();
renderTags();
bindEvents();
