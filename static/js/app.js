/**
 * DataQuery AI v0.3 — Pure Vanilla JS Client (Zero npm, Zero CDN)
 */
(function () {
  const DATA_TYPES = [
    'text', 'numeric', 'datetime', 'categorical',
    'identifier', 'email', 'phone', 'address', 'general',
  ];

  const state = {
    sessionId: null,
    schema: null,
    relationships: [],
    uploadedFiles: [],
    messages: [],
    providerStatus: null,
    selectedPreset: 'rules',
    theme: localStorage.getItem('dq_theme') || 'dark',
    sidebarOpen: true,
    view: 'upload',
  };

  function esc(v) {
    return String(v ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function formatBytes(bytes) {
    if (!bytes) return '0 B';
    const k = 1024, sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return `${(bytes / Math.pow(k, i)).toFixed(1)} ${sizes[i]}`;
  }

  async function api(url, opts = {}) {
    const res = await fetch(url, opts);
    const data = await res.json();
    if (!res.ok && data.success === undefined) {
      throw new Error(data.error || `HTTP ${res.status}`);
    }
    return data;
  }

  // ------------------------------------------------------------------
  // Theme, Sidebar & View Switching
  // ------------------------------------------------------------------
  function applyTheme() {
    document.documentElement.setAttribute('data-theme', state.theme);
    const lbl = document.getElementById('theme-label');
    if (lbl) lbl.textContent = state.theme === 'dark' ? '☀ Light' : '☾ Dark';
    localStorage.setItem('dq_theme', state.theme);
  }

  function setView(viewName) {
    state.view = viewName;
    document.querySelectorAll('.view').forEach((v) => v.classList.remove('active'));
    document.getElementById(`view-${viewName}`)?.classList.add('active');
    document.querySelectorAll('.nav-item').forEach((b) => {
      b.classList.toggle('active', b.dataset.view === viewName);
    });
    if (viewName === 'chat') {
      document.getElementById('chat-input')?.focus();
      renderChat();
    } else if (viewName === 'provider') {
      renderProviderView();
    }
  }

  function updateSidebarBadges() {
    const tableCount = state.schema ? Object.keys(state.schema).length : 0;
    const fBadge = document.getElementById('badge-files');
    const tBadge = document.getElementById('badge-tables');
    const mBadge = document.getElementById('badge-messages');

    fBadge.textContent = String(state.uploadedFiles.length);
    fBadge.classList.toggle('hidden', state.uploadedFiles.length === 0);

    tBadge.textContent = `${tableCount}t`;
    tBadge.classList.toggle('hidden', tableCount === 0);

    mBadge.textContent = String(state.messages.length);
    mBadge.classList.toggle('hidden', state.messages.length === 0);

    document.getElementById('nav-schema').disabled = tableCount === 0 && state.uploadedFiles.length === 0;
    document.getElementById('nav-chat').disabled = tableCount === 0;

    const pTag = document.getElementById('sidebar-provider');
    const active = state.providerStatus?.active_provider || 'rules';
    pTag.textContent = active.toUpperCase();
    pTag.title = active;
  }

  // ------------------------------------------------------------------
  // Session & Provider Bootstrap
  // ------------------------------------------------------------------
  async function ensureSession() {
    const res = await api('/api/sessions', { method: 'POST' });
    state.sessionId = res.session_id;
  }

  async function refreshProviderStatus() {
    try {
      const res = await api('/api/provider');
      state.providerStatus = res;
      state.selectedPreset = res.config?.provider || 'rules';
      updateSidebarBadges();
    } catch (e) {
      console.error('Provider status error:', e);
    }
  }

  async function resetSession() {
    if (state.sessionId) {
      await api(`/api/sessions/${state.sessionId}`, { method: 'DELETE' }).catch(() => {});
    }
    state.schema = null;
    state.relationships = [];
    state.uploadedFiles = [];
    state.messages = [];
    await ensureSession();
    renderUploadedFiles();
    renderSchema();
    renderChat();
    updateSidebarBadges();
    setView('upload');
  }

  // ------------------------------------------------------------------
  // File Upload
  // ------------------------------------------------------------------
  function renderUploadedFiles() {
    const card = document.getElementById('uploaded-files-card');
    const list = document.getElementById('uploaded-files-list');
    card.classList.toggle('hidden', state.uploadedFiles.length === 0);
    list.innerHTML = state.uploadedFiles
      .map(
        (f) => `
      <div class="file-row">
        <div>
          <strong>${esc(f.name)}</strong>
          <div class="small muted">${formatBytes(f.size)} · ${(f.tables || []).map(esc).join(', ')}</div>
        </div>
        <span class="mono-tag tag-green">LOADED</span>
      </div>`
      )
      .join('');
  }

  async function handleFiles(fileList) {
    if (!fileList || !fileList.length) return;
    const errBox = document.getElementById('upload-error');
    const title = document.getElementById('dropzone-title');
    errBox.classList.add('hidden');
    title.textContent = 'Materializing tables into DuckDB...';

    try {
      if (!state.sessionId) await ensureSession();
      const fd = new FormData();
      Array.from(fileList).forEach((f) => fd.append('files', f));
      const res = await api(`/api/sessions/${state.sessionId}/upload`, {
        method: 'POST',
        body: fd,
      });
      if (!res.success) throw new Error(res.error || 'Upload failed');
      state.uploadedFiles = res.uploaded_files || [];
      renderUploadedFiles();
      await loadSchema();
      setView('schema');
    } catch (e) {
      errBox.textContent = e.message || 'Upload failed';
      errBox.classList.remove('hidden');
    } finally {
      title.textContent = 'Drag & drop CSV or Excel files';
    }
  }

  // ------------------------------------------------------------------
  // Schema & Relationships
  // ------------------------------------------------------------------
  async function loadSchema() {
    if (!state.sessionId) return;
    const res = await api(`/api/sessions/${state.sessionId}/schema`);
    if (res.success) {
      state.schema = res.schema || {};
      state.relationships = res.relationships || [];
      state.uploadedFiles = res.uploaded_files || state.uploadedFiles;
      renderSchema();
      renderUploadedFiles();
      updateSidebarBadges();
    }
  }

  async function persistSchemaOverrides() {
    if (!state.sessionId || !state.schema) return;
    const overrides = {};
    Object.entries(state.schema).forEach(([tname, tinfo]) => {
      overrides[tname] = {
        columns: Object.fromEntries(
          (tinfo.columns || []).map((c) => [
            c.name,
            { semantic_type: c.semantic_type, description: c.description },
          ])
        ),
      };
    });
    await api(`/api/sessions/${state.sessionId}/schema`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ schema_overrides: overrides }),
    });
  }

  function renderSchema() {
    const entries = state.schema ? Object.entries(state.schema) : [];
    document.getElementById('schema-subtitle').textContent =
      `${entries.length} materialized table${entries.length === 1 ? '' : 's'}`;
    const container = document.getElementById('schema-container');

    if (entries.length === 0) {
      container.innerHTML = `<div class="card" style="text-align:center"><p class="muted">No tables loaded yet. Upload a CSV or Excel file first.</p></div>`;
      return;
    }

    let html = '';
    if (state.relationships.length > 0) {
      html += `
        <div class="card rel-card">
          <h3>Detected Table Relationships</h3>
          <div class="pill-wrap">
            ${state.relationships
              .map(
                (r) =>
                  `<span class="rel-pill" title="${esc(r.reason)}">${esc(r.left_table)}.${esc(r.left_column)} = ${esc(r.right_table)}.${esc(r.right_column)}</span>`
              )
              .join('')}
          </div>
        </div>`;
    }

    entries.forEach(([tname, tinfo]) => {
      const colRows = (tinfo.columns || [])
        .map((c) => {
          const badgeClass = `badge badge-${['numeric', 'identifier', 'categorical', 'datetime', 'text'].includes(c.semantic_type) ? c.semantic_type : ''}`;
          const keys =
            (c.is_primary_key ? `<span class="badge-key">PK</span>` : '') +
            (c.is_foreign_key ? `<span class="badge-key badge-fk">FK</span>` : '');
          const opts = DATA_TYPES.map(
            (dt) => `<option value="${dt}" ${dt === c.semantic_type ? 'selected' : ''}>${dt}</option>`
          ).join('');
          return `
            <tr>
              <td class="mono"><strong>${esc(c.name)}</strong>${keys}</td>
              <td class="mono muted">${esc(c.type)}</td>
              <td>
                <select class="input-field sem-select" data-table="${esc(tname)}" data-col="${esc(c.name)}" style="padding:4px 8px;font-size:12px;width:130px">
                  ${opts}
                </select>
              </td>
              <td class="muted">${esc(c.description)}</td>
            </tr>`;
        })
        .join('');

      let sampleHtml = '';
      if (tinfo.sample_data && tinfo.sample_data.length > 0) {
        const sCols = Object.keys(tinfo.sample_data[0]);
        sampleHtml = `
          <div class="sample-box">
            <div class="sample-label">SAMPLE PREVIEW</div>
            <div class="table-scroll">
              <table class="data-table mono" style="font-size:12px">
                <thead><tr>${sCols.map((k) => `<th>${esc(k)}</th>`).join('')}</tr></thead>
                <tbody>
                  ${tinfo.sample_data
                    .slice(0, 3)
                    .map(
                      (r) =>
                        `<tr>${sCols
                          .map((k) => `<td>${r[k] === null ? '<span class="muted">null</span>' : esc(r[k])}</td>`)
                          .join('')}</tr>`
                    )
                    .join('')}
                </tbody>
              </table>
            </div>
          </div>`;
      }

      html += `
        <div class="card">
          <div class="card-header-row">
            <div>
              <h3 class="mono">${esc(tname)}</h3>
              <p class="subtitle">${Number(tinfo.row_count || 0).toLocaleString()} rows · ${(tinfo.columns || []).length} columns</p>
            </div>
            <button class="btn-secondary btn-sm btn-danger drop-table-btn" data-table="${esc(tname)}">Drop</button>
          </div>
          <div class="table-scroll">
            <table class="data-table">
              <thead><tr><th>Column</th><th>DuckDB Type</th><th>Semantic Type</th><th>Description</th></tr></thead>
              <tbody>${colRows}</tbody>
            </table>
          </div>
          ${sampleHtml}
        </div>`;
    });

    container.innerHTML = html;

    container.querySelectorAll('.sem-select').forEach((sel) => {
      sel.addEventListener('change', async () => {
        const tn = sel.dataset.table, cn = sel.dataset.col;
        const col = state.schema[tn].columns.find((c) => c.name === cn);
        if (col) col.semantic_type = sel.value;
        await persistSchemaOverrides();
      });
    });

    container.querySelectorAll('.drop-table-btn').forEach((btn) => {
      btn.addEventListener('click', async () => {
        await api(`/api/sessions/${state.sessionId}/tables/${encodeURIComponent(btn.dataset.table)}`, {
          method: 'DELETE',
        });
        await loadSchema();
      });
    });
  }

  // ------------------------------------------------------------------
  // Export Helpers
  // ------------------------------------------------------------------
  function downloadText(content, filename, mime) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function exportCSV(rows) {
    if (!rows.length) return;
    const cols = Object.keys(rows[0]);
    const cell = (v) => {
      if (v === null || v === undefined) return '';
      const s = String(v);
      return s.includes(',') || s.includes('"') || s.includes('\n') ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const csv = [cols.map(cell).join(','), ...rows.map((r) => cols.map((c) => cell(r[c])).join(','))].join('\n');
    downloadText(csv, `dataquery_${new Date().toISOString().slice(0, 10)}.csv`, 'text/csv');
  }

  // ------------------------------------------------------------------
  // Chat & Results Rendering
  // ------------------------------------------------------------------
  function renderChat() {
    const wrap = document.getElementById('chat-messages');
    const tables = state.schema ? Object.keys(state.schema) : [];

    if (state.messages.length === 0) {
      const suggestions = state.schema
        ? Object.values(state.schema).flatMap((t) => t.suggested_queries || []).slice(0, 6)
        : [];
      wrap.innerHTML = `
        <div class="card" style="text-align:center;padding:38px 24px">
          <h3>Ready to analyze locally</h3>
          <p class="subtitle">Loaded tables: <span class="mono">${tables.map(esc).join(', ')}</span></p>
          <div class="suggest-grid">
            ${suggestions.map((q) => `<button class="suggest-btn" data-q="${esc(q)}">${esc(q)}</button>`).join('')}
          </div>
        </div>`;
      wrap.querySelectorAll('.suggest-btn').forEach((b) => {
        b.addEventListener('click', () => {
          const inp = document.getElementById('chat-input');
          inp.value = b.dataset.q;
          inp.focus();
        });
      });
      return;
    }

    wrap.innerHTML = state.messages
      .map((m, idx) => {
        if (m.type === 'user') {
          return `<div class="msg-row"><div class="msg-avatar user">U</div><div class="msg-content"><div class="msg-user-bubble">${esc(m.content)}</div></div></div>`;
        }
        if (m.type === 'error') {
          return `<div class="msg-row"><div class="msg-avatar error">!</div><div class="msg-content"><div class="alert alert-error" style="margin:0">${esc(m.content)}</div></div></div>`;
        }

        const rows = m.data || [];
        const cols = rows.length ? Object.keys(rows[0]) : [];
        const numCols = cols.filter((c) => rows.some((r) => typeof r[c] === 'number' && Number.isFinite(r[c])));
        const isChartable = rows.length >= 2 && numCols.length >= 1;
        const warnings = (m.warnings || []).length
          ? `<div class="alert alert-warn" style="margin-top:8px">${esc(m.warnings.join(' '))}</div>`
          : '';

        const mode = m.viewMode || 'table';
        const showAll = !!m.showAll;
        const visibleRows = showAll ? rows : rows.slice(0, 12);

        const bodyHtml =
          rows.length === 0
            ? `<p class="muted small">Query returned 0 rows.</p>`
            : mode === 'chart' && isChartable
            ? `<div class="chart-controls">
                 <select class="input-field chart-type" data-idx="${idx}">
                   ${['bar', 'line', 'scatter', 'pie'].map((t) => `<option value="${t}" ${m.chartType === t ? 'selected' : ''}>${t[0].toUpperCase() + t.slice(1)}</option>`).join('')}
                 </select>
                 <select class="input-field chart-x" data-idx="${idx}">
                   ${cols.map((c) => `<option value="${esc(c)}" ${m.xCol === c ? 'selected' : ''}>X: ${esc(c)}</option>`).join('')}
                 </select>
                 <select class="input-field chart-y" data-idx="${idx}">
                   ${numCols.map((c) => `<option value="${esc(c)}" ${m.yCol === c ? 'selected' : ''}>Y: ${esc(c)}</option>`).join('')}
                 </select>
               </div>
               <div class="chart-wrap" id="chart-slot-${idx}"></div>`
            : `<div class="table-scroll">
                 <table class="data-table">
                   <thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join('')}</tr></thead>
                   <tbody>
                     ${visibleRows
                       .map(
                         (r) =>
                           `<tr>${cols
                             .map((c) => {
                               const v = r[c];
                               return `<td>${v === null || v === undefined ? '<span class="muted">null</span>' : typeof v === 'number' ? v.toLocaleString() : esc(String(v).length > 56 ? String(v).slice(0, 53) + '…' : v)}</td>`;
                             })
                             .join('')}</tr>`
                       )
                       .join('')}
                   </tbody>
                 </table>
               </div>
               ${rows.length > 12 ? `<div style="text-align:center;margin-top:10px"><button class="btn-secondary btn-sm toggle-rows-btn" data-idx="${idx}">${showAll ? 'Show Less' : `Show All ${rows.length} Rows`}</button></div>` : ''}`;

        return `
          <div class="msg-row">
            <div class="msg-avatar">AI</div>
            <div class="msg-content">
              <div class="card">
                <div class="card-header-row" style="margin-bottom:4px">
                  <span class="subtitle" style="margin:0">${esc(m.explanation || 'Query executed')}</span>
                  <div class="header-actions mono" style="font-size:11px">
                    <span class="badge badge-text">${esc(m.provider || 'rules')}</span>
                    <span class="muted">${esc(m.execution_ms)} ms</span>
                  </div>
                </div>
                ${warnings}
                <div class="sql-box">
                  <div class="sql-toolbar">
                    <span>&lt;/&gt; DUCKDB SQL</span>
                    <div>
                      <button class="link-btn edit-sql-btn" data-idx="${idx}">${m.editingSql ? 'Cancel' : 'Edit &amp; Re-run'}</button>
                      <button class="link-btn copy-sql-btn" data-idx="${idx}">Copy</button>
                    </div>
                  </div>
                  ${
                    m.editingSql
                      ? `<textarea class="sql-editor" id="sql-edit-${idx}">${esc(m.sql_query)}</textarea>
                         <button class="btn-primary btn-sm run-sql-btn" data-idx="${idx}">▶ Run SQL</button>`
                      : `<pre class="sql-code">${esc(m.sql_query)}</pre>`
                  }
                </div>
              </div>

              <div class="card results-card">
                <div class="results-toolbar">
                  <div class="header-actions">
                    <span class="mono small muted">${rows.length.toLocaleString()} ROWS · ${cols.length} COLS</span>
                    ${
                      isChartable
                        ? `<div class="seg-toggle">
                             <button class="seg-btn mode-btn ${mode === 'table' ? 'active' : ''}" data-idx="${idx}" data-mode="table">Table</button>
                             <button class="seg-btn mode-btn ${mode === 'chart' ? 'active' : ''}" data-idx="${idx}" data-mode="chart">Chart</button>
                           </div>`
                        : ''
                    }
                  </div>
                  <div class="header-actions">
                    <button class="btn-secondary btn-sm exp-csv-btn" data-idx="${idx}">CSV</button>
                    <button class="btn-secondary btn-sm exp-json-btn" data-idx="${idx}">JSON</button>
                  </div>
                </div>
                <div class="results-body">${bodyHtml}</div>
              </div>
            </div>
          </div>`;
      })
      .join('');

    // Wire events + draw visible charts
    state.messages.forEach((m, idx) => {
      if (m.type === 'assistant' && m.viewMode === 'chart' && m.data?.length >= 2) {
        const slot = document.getElementById(`chart-slot-${idx}`);
        if (slot && window.DQCharts) {
          window.DQCharts.render(slot, {
            type: m.chartType || 'bar',
            rows: m.data,
            xCol: m.xCol,
            yCol: m.yCol,
            isDark: state.theme !== 'light',
          });
        }
      }
    });

    wrap.querySelectorAll('.mode-btn').forEach((b) =>
      b.addEventListener('click', () => {
        const m = state.messages[Number(b.dataset.idx)];
        m.viewMode = b.dataset.mode;
        if (m.viewMode === 'chart' && m.data?.length) {
          const cols = Object.keys(m.data[0]);
          const numCols = cols.filter((c) => m.data.some((r) => typeof r[c] === 'number' && Number.isFinite(r[c])));
          m.xCol = m.xCol || cols[0];
          m.yCol = m.yCol || numCols.find((c) => c !== m.xCol) || numCols[0];
          m.chartType = m.chartType || 'bar';
        }
        renderChat();
      })
    );
    wrap.querySelectorAll('.chart-type').forEach((s) =>
      s.addEventListener('change', () => {
        state.messages[Number(s.dataset.idx)].chartType = s.value;
        renderChat();
      })
    );
    wrap.querySelectorAll('.chart-x').forEach((s) =>
      s.addEventListener('change', () => {
        state.messages[Number(s.dataset.idx)].xCol = s.value;
        renderChat();
      })
    );
    wrap.querySelectorAll('.chart-y').forEach((s) =>
      s.addEventListener('change', () => {
        state.messages[Number(s.dataset.idx)].yCol = s.value;
        renderChat();
      })
    );
    wrap.querySelectorAll('.toggle-rows-btn').forEach((b) =>
      b.addEventListener('click', () => {
        const m = state.messages[Number(b.dataset.idx)];
        m.showAll = !m.showAll;
        renderChat();
      })
    );
    wrap.querySelectorAll('.edit-sql-btn').forEach((b) =>
      b.addEventListener('click', () => {
        const m = state.messages[Number(b.dataset.idx)];
        m.editingSql = !m.editingSql;
        renderChat();
      })
    );
    wrap.querySelectorAll('.copy-sql-btn').forEach((b) =>
      b.addEventListener('click', () => {
        const m = state.messages[Number(b.dataset.idx)];
        navigator.clipboard.writeText(m.sql_query || '');
        b.textContent = 'Copied!';
        setTimeout(() => (b.textContent = 'Copy'), 1200);
      })
    );
    wrap.querySelectorAll('.run-sql-btn').forEach((b) =>
      b.addEventListener('click', () => {
        const idx = Number(b.dataset.idx);
        const sql = document.getElementById(`sql-edit-${idx}`)?.value?.trim();
        state.messages[idx].editingSql = false;
        if (sql) runQuery('Edited SQL', sql);
      })
    );
    wrap.querySelectorAll('.exp-csv-btn').forEach((b) =>
      b.addEventListener('click', () => exportCSV(state.messages[Number(b.dataset.idx)].data || []))
    );
    wrap.querySelectorAll('.exp-json-btn').forEach((b) =>
      b.addEventListener('click', () =>
        downloadText(
          JSON.stringify(state.messages[Number(b.dataset.idx)].data || [], null, 2),
          `dataquery_${new Date().toISOString().slice(0, 10)}.json`,
          'application/json'
        )
      )
    );

    const sc = document.getElementById('chat-scroll');
    sc.scrollTop = sc.scrollHeight;
  }

  async function runQuery(queryText, sqlOverride = null) {
    if (!state.sessionId) await ensureSession();
    state.messages.push({ type: 'user', content: sqlOverride ? 'Run edited SQL' : queryText });
    updateSidebarBadges();
    renderChat();

    const btn = document.getElementById('chat-send-btn');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>';

    try {
      const payload = { query: queryText };
      if (sqlOverride) payload.sql_override = sqlOverride;
      const res = await api(`/api/sessions/${state.sessionId}/query`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (res.success) {
        state.messages.push({
          type: 'assistant',
          data: res.data || [],
          sql_query: res.sql_query,
          provider: res.provider,
          explanation: res.explanation,
          warnings: res.warnings || [],
          execution_ms: res.execution_ms,
          viewMode: 'table',
        });
      } else {
        state.messages.push({ type: 'error', content: res.error || 'Query failed' });
      }
    } catch (e) {
      state.messages.push({ type: 'error', content: e.message || 'Query failed' });
    } finally {
      btn.disabled = false;
      btn.textContent = 'Ask →';
      updateSidebarBadges();
      renderChat();
    }
  }

  // ------------------------------------------------------------------
  // AI Provider Configuration UI
  // ------------------------------------------------------------------
  function showProviderStatus(msg, ok) {
    const box = document.getElementById('prov-status-box');
    box.textContent = msg;
    box.className = `alert ${ok ? 'alert-success' : 'alert-error'}`;
  }

  function renderProviderView() {
    const presets = state.providerStatus?.presets || {};
    const cfg = state.providerStatus?.config || {};
    const grid = document.getElementById('preset-grid');

    grid.innerHTML = Object.entries(presets)
      .map(
        ([key, meta]) => `
      <button type="button" class="preset-card ${state.selectedPreset === key ? 'active' : ''}" data-preset="${esc(key)}">
        <div class="preset-title">${esc(meta.label)}</div>
        <div class="preset-desc">${esc(meta.description)}</div>
      </button>`
      )
      .join('');

    grid.querySelectorAll('.preset-card').forEach((card) => {
      card.addEventListener('click', () => {
        const key = card.dataset.preset;
        state.selectedPreset = key;
        const meta = presets[key];
        document.getElementById('prov-base-url').value =
          key === cfg.provider && cfg.base_url ? cfg.base_url : meta.default_base_url || '';
        document.getElementById('prov-model').value = key === cfg.provider ? cfg.model || '' : '';
        document.getElementById('prov-api-key').value = '';
        document.getElementById('prov-clear-key').checked = false;
        grid.querySelectorAll('.preset-card').forEach((c) => c.classList.toggle('active', c === card));
      });
    });

    const isRules = state.selectedPreset === 'rules';
    document.getElementById('prov-base-url').value =
      state.selectedPreset === cfg.provider ? cfg.base_url || '' : presets[state.selectedPreset]?.default_base_url || '';
    document.getElementById('prov-model').value = state.selectedPreset === cfg.provider ? cfg.model || '' : '';
    document.getElementById('prov-temp').value = cfg.temperature ?? 0;
    document.getElementById('prov-timeout').value = cfg.timeout_s ?? 45;

    const hint = document.getElementById('prov-key-hint');
    if (cfg.has_api_key) {
      hint.textContent = `Saved API key on disk: ${cfg.api_key_masked} (leave blank to keep it)`;
      hint.classList.remove('hidden');
    } else {
      hint.classList.add('hidden');
    }
    document.getElementById('prov-clear-key-wrap').classList.toggle('hidden', !cfg.has_api_key);
    document.getElementById('prov-base-url').disabled = isRules;
    document.getElementById('prov-api-key').disabled = isRules;
    document.getElementById('prov-model').disabled = isRules;
    document.getElementById('prov-fetch-models-btn').disabled = isRules;
  }

  function bindEvents() {
    document.querySelectorAll('.nav-item').forEach((btn) =>
      btn.addEventListener('click', () => !btn.disabled && setView(btn.dataset.view))
    );

    const sidebar = document.getElementById('sidebar');
    const main = document.getElementById('main-content');
    const fab = document.getElementById('sidebar-open-btn');
    document.getElementById('sidebar-close-btn').addEventListener('click', () => {
      sidebar.classList.add('collapsed');
      main.classList.add('expanded');
      fab.classList.remove('hidden');
    });
    fab.addEventListener('click', () => {
      sidebar.classList.remove('collapsed');
      main.classList.remove('expanded');
      fab.classList.add('hidden');
    });

    document.getElementById('theme-toggle-btn').addEventListener('click', () => {
      state.theme = state.theme === 'dark' ? 'light' : 'dark';
      applyTheme();
      if (state.view === 'chat') renderChat();
    });

    document.getElementById('reset-session-btn').addEventListener('click', resetSession);
    document.getElementById('go-schema-btn').addEventListener('click', () => setView('schema'));
    document.getElementById('go-chat-btn').addEventListener('click', () => setView('chat'));
    document.getElementById('refresh-schema-btn').addEventListener('click', loadSchema);

    // Dropzone
    const dz = document.getElementById('dropzone');
    const fi = document.getElementById('file-input');
    dz.addEventListener('click', () => fi.click());
    fi.addEventListener('change', (e) => {
      handleFiles(e.target.files);
      fi.value = '';
    });
    dz.addEventListener('dragover', (e) => {
      e.preventDefault();
      dz.classList.add('dragover');
    });
    dz.addEventListener('dragleave', () => dz.classList.remove('dragover'));
    dz.addEventListener('drop', (e) => {
      e.preventDefault();
      dz.classList.remove('dragover');
      handleFiles(e.dataTransfer.files);
    });

    // Chat form
    document.getElementById('chat-form').addEventListener('submit', (e) => {
      e.preventDefault();
      const inp = document.getElementById('chat-input');
      const q = inp.value.trim();
      if (!q) return;
      inp.value = '';
      runQuery(q);
    });

    // Provider settings
    document.getElementById('prov-fetch-models-btn').addEventListener('click', async () => {
      try {
        const res = await api('/api/provider/models', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            provider: state.selectedPreset,
            base_url: document.getElementById('prov-base-url').value.trim(),
            api_key: document.getElementById('prov-api-key').value.trim(),
          }),
        });
        if (!res.success) return showProviderStatus(res.error || 'Failed to fetch models', false);
        const dl = document.getElementById('prov-models-list');
        dl.innerHTML = res.models.map((m) => `<option value="${esc(m)}"></option>`).join('');
        if (res.models.length && !document.getElementById('prov-model').value) {
          document.getElementById('prov-model').value = res.models[0];
        }
        showProviderStatus(`Found ${res.models.length} model(s). Select one from the Model field.`, true);
      } catch (e) {
        showProviderStatus(e.message, false);
      }
    });

    document.getElementById('prov-test-btn').addEventListener('click', async () => {
      const res = await api('/api/provider/test', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          provider: state.selectedPreset,
          base_url: document.getElementById('prov-base-url').value.trim(),
          model: document.getElementById('prov-model').value.trim(),
          api_key: document.getElementById('prov-api-key').value.trim(),
        }),
      });
      if (res.models?.length) {
        document.getElementById('prov-models-list').innerHTML = res.models
          .map((m) => `<option value="${esc(m)}"></option>`)
          .join('');
      }
      showProviderStatus(`${res.message} (${res.latency_ms} ms)`, !!res.ok);
    });

    document.getElementById('provider-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        const res = await api('/api/provider', {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            provider: state.selectedPreset,
            base_url: document.getElementById('prov-base-url').value.trim(),
            model: document.getElementById('prov-model').value.trim(),
            api_key: document.getElementById('prov-api-key').value.trim(),
            clear_api_key: document.getElementById('prov-clear-key').checked,
            temperature: Number(document.getElementById('prov-temp').value || 0),
            timeout_s: Number(document.getElementById('prov-timeout').value || 45),
          }),
        });
        if (!res.success) return showProviderStatus(res.error || 'Failed to save', false);
        state.providerStatus = res;
        document.getElementById('prov-api-key').value = '';
        updateSidebarBadges();
        renderProviderView();
        showProviderStatus(`Saved! Active engine: ${res.active_provider}`, true);
      } catch (err) {
        showProviderStatus(err.message, false);
      }
    });

    document.getElementById('provider-reset-btn').addEventListener('click', async () => {
      const res = await api('/api/provider', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ provider: 'rules', base_url: '', model: '', clear_api_key: true }),
      });
      state.providerStatus = res;
      state.selectedPreset = 'rules';
      updateSidebarBadges();
      renderProviderView();
      showProviderStatus('Switched to Built-in DuckDB Rules (100% air-gapped).', true);
    });
  }

  async function init() {
    applyTheme();
    bindEvents();
    await ensureSession();
    await refreshProviderStatus();
    renderSchema();
    renderChat();
  }

  document.addEventListener('DOMContentLoaded', init);
})();
