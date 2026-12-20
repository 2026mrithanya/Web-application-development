// ErrPlain — Frontend Application Logic

const STORAGE_KEYS = {
  theme: 'errplain_theme',
  history: 'errplain_history_v1',
};

const MAX_HISTORY = 40;
const MAX_CHARS = 10000;

const state = {
  audience: 'beginner',
  categories: [],
  categoryMap: {},
  samples: [],
  dictionary: [],
  currentError: '',
  currentResult: null,
  history: [],
  aiConfigured: false,
};

// DOM helpers
const $ = (id) => document.getElementById(id);

function escapeHtml(text) {
  return String(text ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

// Safely render escaped text with inline **bold** and `code` formatting
function formatRichText(raw) {
  let safe = escapeHtml(raw);
  safe = safe.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  safe = safe.replace(/`([^`]+)`/g, '<code>$1</code>');
  return safe;
}

let toastTimer = null;
function showToast(message) {
  const el = $('toast');
  el.textContent = message;
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 2400);
}

async function copyText(text, label = 'Copied to clipboard') {
  try {
    await navigator.clipboard.writeText(text);
    showToast(label);
  } catch {
    const tmp = document.createElement('textarea');
    tmp.value = text;
    document.body.appendChild(tmp);
    tmp.select();
    document.execCommand('copy');
    tmp.remove();
    showToast(label);
  }
}

// Theme management
function initTheme() {
  let saved = null;
  try {
    saved = localStorage.getItem(STORAGE_KEYS.theme);
  } catch {
    saved = null;
  }
  const prefersLight = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches;
  const theme = saved || (prefersLight ? 'light' : 'dark');
  document.documentElement.setAttribute('data-theme', theme);
}

function toggleTheme() {
  const current = document.documentElement.getAttribute('data-theme') || 'dark';
  const next = current === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  try {
    localStorage.setItem(STORAGE_KEYS.theme, next);
  } catch {
    // Ignore storage quota / privacy mode issues
  }
}

// Navigation tabs
function switchTab(tabName) {
  document.querySelectorAll('.nav-tab').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.tab === tabName);
  });
  document.querySelectorAll('.tab-panel').forEach((panel) => {
    panel.classList.toggle('active', panel.id === `panel-${tabName}`);
  });
  $('hero-banner').hidden = tabName !== 'translator';
  if (tabName === 'history') renderHistory();
  if (tabName === 'dictionary') renderDictionary();
}

// LocalStorage history
function loadHistory() {
  try {
    const raw = localStorage.getItem(STORAGE_KEYS.history);
    const parsed = raw ? JSON.parse(raw) : [];
    state.history = Array.isArray(parsed) ? parsed : [];
  } catch {
    state.history = [];
  }
  updateHistoryCount();
}

function saveHistory() {
  try {
    localStorage.setItem(STORAGE_KEYS.history, JSON.stringify(state.history.slice(0, MAX_HISTORY)));
  } catch {
    // Storage quota full — silently keep in-memory state
  }
  updateHistoryCount();
}

function updateHistoryCount() {
  $('history-count').textContent = String(state.history.length);
}

function makeHistoryId(errorText) {
  return errorText.trim().slice(0, 140).toLowerCase();
}

function recordHistory(errorText, result) {
  const key = makeHistoryId(errorText);
  const existing = state.history.find((item) => item.key === key);
  const entry = {
    id: existing ? existing.id : `h_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
    key,
    error: errorText,
    title: result.title,
    error_type: result.error_type,
    category: result.category,
    severity: result.severity,
    audience: result.audience,
    saved: existing ? Boolean(existing.saved) : false,
    timestamp: new Date().toISOString(),
    result,
  };
  state.history = [entry, ...state.history.filter((item) => item.key !== key)].slice(0, MAX_HISTORY);
  saveHistory();
  syncBookmarkButton();
}

function syncBookmarkButton() {
  const btn = $('bookmark-btn');
  const label = $('bookmark-label');
  if (!state.currentError) {
    btn.classList.remove('saved');
    label.textContent = 'Save';
    return;
  }
  const key = makeHistoryId(state.currentError);
  const item = state.history.find((h) => h.key === key);
  const isSaved = Boolean(item && item.saved);
  btn.classList.toggle('saved', isSaved);
  label.textContent = isSaved ? 'Saved' : 'Save';
}

// Validation helpers
function showInputError(msg) {
  const el = $('input-error');
  el.textContent = msg;
  el.hidden = false;
}

function clearInputError() {
  const el = $('input-error');
  el.hidden = true;
  el.textContent = '';
}

function updateCharCounter() {
  const len = $('error-input').value.length;
  const counter = $('char-counter');
  counter.textContent = `${len.toLocaleString()} / ${MAX_CHARS.toLocaleString()}`;
  counter.classList.toggle('warn', len > MAX_CHARS * 0.9);
}

// Server API calls
async function loadHealth() {
  const pill = $('engine-status');
  const text = $('engine-status-text');
  try {
    const res = await fetch('/api/health');
    if (!res.ok) throw new Error('Health check failed');
    const data = await res.json();
    state.aiConfigured = Boolean(data.ai_configured);
    if (state.aiConfigured) {
      pill.classList.add('ai');
      text.textContent = `${data.pattern_count} rules + ${data.ai_provider.toUpperCase()} AI`;
    } else {
      text.textContent = `${data.pattern_count} rules ready`;
    }
  } catch {
    pill.classList.add('offline');
    text.textContent = 'API unreachable';
  }
}

async function loadSamples() {
  try {
    const res = await fetch('/api/samples');
    if (!res.ok) throw new Error('Failed to load samples');
    const data = await res.json();
    state.categories = data.categories || [];
    state.samples = data.samples || [];
    state.categoryMap = Object.fromEntries(state.categories.map((c) => [c.id, c]));

    const langSelect = $('language-select');
    const dictCat = $('dict-category');
    state.categories.forEach((cat) => {
      const opt1 = document.createElement('option');
      opt1.value = cat.id;
      opt1.textContent = cat.label;
      langSelect.appendChild(opt1);

      const opt2 = document.createElement('option');
      opt2.value = cat.id;
      opt2.textContent = cat.label;
      dictCat.appendChild(opt2);
    });

    const chipList = $('sample-chips');
    chipList.innerHTML = '';
    state.samples.forEach((sample) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'sample-chip';
      const color = state.categoryMap[sample.language]?.color || '#6366f1';
      btn.innerHTML = `<span class="chip-dot" style="background:${escapeHtml(color)}"></span>${escapeHtml(sample.label)}`;
      btn.addEventListener('click', () => {
        $('error-input').value = sample.error;
        $('language-select').value = 'auto';
        updateCharCounter();
        clearInputError();
        translateError();
      });
      chipList.appendChild(btn);
    });
  } catch {
    showToast('Could not load sample errors from the server.');
  }
}

async function loadDictionary() {
  try {
    const res = await fetch('/api/errors');
    if (!res.ok) throw new Error('Failed to load dictionary');
    const data = await res.json();
    state.dictionary = data.items || [];
    $('dict-count').textContent = String(state.dictionary.length);
    renderDictionary();
  } catch {
    $('dict-count').textContent = '0';
  }
}

function setLoading(loading) {
  const btn = $('translate-btn');
  const label = btn.querySelector('.btn-label');
  const spinner = btn.querySelector('.btn-spinner');
  btn.disabled = loading;
  label.textContent = loading ? 'Translating...' : 'Translate Error';
  spinner.hidden = !loading;
}

async function translateError() {
  clearInputError();
  const raw = $('error-input').value.trim();

  if (!raw) {
    showInputError('Please paste an error message or pick a sample chip below.');
    $('error-input').focus();
    return;
  }
  if (raw.length < 3) {
    showInputError('Please include a little more context (at least 3 characters).');
    return;
  }
  if (raw.length > MAX_CHARS) {
    showInputError(`Error message exceeds the ${MAX_CHARS.toLocaleString()} character limit.`);
    return;
  }

  setLoading(true);
  try {
    const res = await fetch('/api/translate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        error: raw,
        audience: state.audience,
        language: $('language-select').value,
        use_ai: $('use-ai-toggle').checked,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      showInputError(data.error || 'Translation failed. Please try again.');
      return;
    }
    state.currentError = raw;
    state.currentResult = data;
    renderResult(data);
    recordHistory(raw, data);
    if (window.innerWidth <= 980) {
      $('output-card').scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  } catch {
    showInputError('Unable to reach the ErrPlain server. Make sure `python app.py` is running.');
  } finally {
    setLoading(false);
  }
}

// Render translation output
function renderResult(data) {
  $('output-empty').hidden = true;
  $('output-result').hidden = false;

  const cat = data.category || { label: 'General', color: '#64748b' };
  $('res-category').innerHTML = `<span class="chip-dot" style="background:${escapeHtml(cat.color)}"></span>${escapeHtml(cat.label)}`;
  $('res-type').textContent = data.error_type || 'Error';

  const sev = $('res-severity');
  sev.className = `badge severity-badge ${data.severity || 'error'}`;
  sev.textContent = (data.severity || 'error').toUpperCase();

  const pct = Math.round((data.confidence || 0) * 100);
  const confEl = $('res-confidence');
  if (data.source && data.source.startsWith('ai:')) {
    confEl.textContent = `AI (${data.source.slice(3).toUpperCase()})`;
  } else if (data.match_mode === 'heuristic') {
    confEl.textContent = 'Analyzer Mode';
  } else {
    confEl.textContent = `${pct}% match`;
  }

  $('res-title').textContent = data.title || 'Error Translation';

  const noticeEl = $('res-notice');
  if (data.notice) {
    noticeEl.innerHTML = formatRichText(data.notice);
    noticeEl.hidden = false;
  } else {
    noticeEl.hidden = true;
  }

  $('res-summary').innerHTML = formatRichText(data.summary || '');
  $('res-explanation').innerHTML = formatRichText(data.explanation || '');

  // Context chips
  const chipsWrap = $('res-chips-wrap');
  const chipsEl = $('res-chips');
  const chips = data.context_chips || [];
  if (chips.length) {
    chipsEl.innerHTML = chips
      .map(
        (c) =>
          `<span class="context-chip"><span class="ck">${escapeHtml(c.label)}:</span><span class="cv">${escapeHtml(c.value)}</span></span>`
      )
      .join('');
    chipsWrap.hidden = false;
  } else {
    chipsWrap.hidden = true;
  }

  // Stack trace frames
  const stackWrap = $('res-stack-wrap');
  const stackEl = $('res-stack');
  const frames = data.stack && Array.isArray(data.stack.frames) ? data.stack.frames : [];
  const primary = data.stack?.primary_frame;
  if (frames.length) {
    stackEl.innerHTML = frames
      .map((f) => {
        const isPrimary = primary && f.file === primary.file && f.line === primary.line;
        const loc = f.column ? `${f.file}:${f.line}:${f.column}` : `${f.file}:${f.line}`;
        return `<div class="stack-item${isPrimary ? ' primary' : ''}"><span class="stack-fn">${escapeHtml(f.function)}</span><span class="stack-loc">${escapeHtml(loc)}</span></div>`;
      })
      .join('');
    stackWrap.hidden = false;
  } else {
    stackWrap.hidden = true;
  }

  // Causes & steps
  $('res-causes').innerHTML = (data.causes || [])
    .map((c) => `<li>${formatRichText(c)}</li>`)
    .join('');
  $('res-steps').innerHTML = (data.steps || [])
    .map((s) => `<li>${formatRichText(s)}</li>`)
    .join('');

  // Code example
  const exWrap = $('res-example-wrap');
  if (data.example && (data.example.before || data.example.after)) {
    $('res-before').textContent = data.example.before || '';
    $('res-after').textContent = data.example.after || '';
    $('res-example-caption').innerHTML = formatRichText(data.example.caption || '');
    exWrap.hidden = false;
  } else {
    exWrap.hidden = true;
  }

  // Tip
  const tipWrap = $('res-tip-wrap');
  if (data.tip) {
    $('res-tip').innerHTML = formatRichText(data.tip);
    tipWrap.hidden = false;
  } else {
    tipWrap.hidden = true;
  }

  // Docs query
  const docsWrap = $('res-docs-wrap');
  if (data.docs_query) {
    $('res-docs-query').textContent = data.docs_query;
    docsWrap.hidden = false;
  } else {
    docsWrap.hidden = true;
  }

  syncBookmarkButton();
}

function buildMarkdownReport(errorText, data) {
  const lines = [
    `# ${data.title}`,
    '',
    `- **Category:** ${data.category?.label || 'General'}`,
    `- **Type:** \`${data.error_type}\``,
    `- **Severity:** ${data.severity.toUpperCase()}`,
    '',
    '## Original Error',
    '```text',
    errorText,
    '```',
    '',
    '## Plain-English Summary',
    data.summary,
    '',
    '## What Happened',
    data.explanation,
    '',
    '## Common Causes',
    ...(data.causes || []).map((c) => `- ${c}`),
    '',
    '## How to Fix It',
    ...(data.steps || []).map((s, i) => `${i + 1}. ${s}`),
  ];
  if (data.example) {
    lines.push(
      '',
      '## Example Fix',
      '**Before:**',
      `\`\`\`${data.example.language || ''}`,
      data.example.before,
      '```',
      '**After:**',
      `\`\`\`${data.example.language || ''}`,
      data.example.after,
      '```'
    );
  }
  if (data.tip) {
    lines.push('', `> **Pro tip:** ${data.tip}`);
  }
  return lines.join('\n');
}

// Render Dictionary
function renderDictionary() {
  const q = $('dict-search').value.trim().toLowerCase();
  const cat = $('dict-category').value;
  const sev = $('dict-severity').value;

  const filtered = state.dictionary.filter((item) => {
    if (cat !== 'all' && item.category !== cat) return false;
    if (sev !== 'all' && item.severity !== sev) return false;
    if (q) {
      const hay = `${item.title} ${item.error_type} ${item.sample} ${item.summary} ${item.category}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  $('dict-showing-count').textContent = `${filtered.length} ${filtered.length === 1 ? 'error' : 'errors'}`;
  const grid = $('dict-grid');
  const empty = $('dict-empty');

  if (!filtered.length) {
    grid.innerHTML = '';
    empty.hidden = false;
    return;
  }

  empty.hidden = true;
  grid.innerHTML = '';
  filtered.forEach((item) => {
    const meta = state.categoryMap[item.category] || { label: item.category, color: '#64748b' };
    const card = document.createElement('button');
    card.type = 'button';
    card.className = 'dict-card';
    card.innerHTML = `
      <div class="badge-row">
        <span class="badge category-badge"><span class="chip-dot" style="background:${escapeHtml(meta.color)}"></span>${escapeHtml(meta.label)}</span>
        <span class="badge severity-badge ${escapeHtml(item.severity)}">${escapeHtml(item.severity.toUpperCase())}</span>
      </div>
      <h3>${escapeHtml(item.title)}</h3>
      <p>${escapeHtml(item.summary)}</p>
      <div class="dict-sample">${escapeHtml(item.sample)}</div>
    `;
    card.addEventListener('click', () => {
      switchTab('translator');
      $('error-input').value = item.sample;
      $('language-select').value = 'auto';
      updateCharCounter();
      translateError();
    });
    grid.appendChild(card);
  });
}

// Render History
function renderHistory() {
  const savedOnly = $('filter-saved-only').checked;
  const items = savedOnly ? state.history.filter((h) => h.saved) : state.history;
  const list = $('history-list');
  const empty = $('history-empty');

  if (!items.length) {
    list.innerHTML = '';
    empty.hidden = false;
    empty.textContent = savedOnly
      ? 'No bookmarked translations yet. Click "Save" on any translation to bookmark it.'
      : 'No translations saved yet. Translate an error message to build your personal debugging log.';
    return;
  }

  empty.hidden = true;
  list.innerHTML = '';
  items.forEach((item) => {
    const row = document.createElement('div');
    row.className = 'history-item';
    const when = new Date(item.timestamp).toLocaleString([], {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
    const cat = item.category || { label: 'General', color: '#64748b' };

    row.innerHTML = `
      <div class="history-main">
        <div class="badge-row">
          <span class="badge category-badge"><span class="chip-dot" style="background:${escapeHtml(cat.color)}"></span>${escapeHtml(cat.label)}</span>
          <span class="badge severity-badge ${escapeHtml(item.severity || 'error')}">${escapeHtml((item.severity || 'error').toUpperCase())}</span>
          <span class="history-meta">${escapeHtml(when)}</span>
        </div>
        <h4>${escapeHtml(item.title)}</h4>
        <div class="history-snippet">${escapeHtml(item.error.split('\n')[0])}</div>
      </div>
      <div class="history-actions">
        <button type="button" class="icon-action-btn${item.saved ? ' saved' : ''}" data-action="save">
          ${item.saved ? 'Saved' : 'Save'}
        </button>
        <button type="button" class="ghost-btn small danger" data-action="delete">Delete</button>
      </div>
    `;

    row.querySelector('.history-main').addEventListener('click', () => {
      switchTab('translator');
      $('error-input').value = item.error;
      updateCharCounter();
      state.currentError = item.error;
      state.currentResult = item.result;
      renderResult(item.result);
    });

    row.querySelector('[data-action="save"]').addEventListener('click', () => {
      item.saved = !item.saved;
      saveHistory();
      renderHistory();
      syncBookmarkButton();
    });

    row.querySelector('[data-action="delete"]').addEventListener('click', () => {
      state.history = state.history.filter((h) => h.id !== item.id);
      saveHistory();
      renderHistory();
      syncBookmarkButton();
    });

    list.appendChild(row);
  });
}

// Event Wiring
function bindEvents() {
  $('theme-toggle').addEventListener('click', toggleTheme);

  document.querySelectorAll('.nav-tab').forEach((btn) => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });

  document.querySelector('[data-nav="translator"]').addEventListener('click', (e) => {
    e.preventDefault();
    switchTab('translator');
  });

  $('error-input').addEventListener('input', () => {
    updateCharCounter();
    clearInputError();
  });

  $('error-input').addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      e.preventDefault();
      translateError();
    } else if (e.key === 'Escape') {
      $('error-input').value = '';
      updateCharCounter();
      clearInputError();
    }
  });

  $('translate-form').addEventListener('submit', (e) => {
    e.preventDefault();
    translateError();
  });

  $('clear-btn').addEventListener('click', () => {
    $('error-input').value = '';
    $('language-select').value = 'auto';
    updateCharCounter();
    clearInputError();
    $('output-result').hidden = true;
    $('output-empty').hidden = false;
    state.currentError = '';
    state.currentResult = null;
    $('error-input').focus();
  });

  // Segmented audience buttons
  document.querySelectorAll('.seg-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.audience = btn.dataset.audience;
      document.querySelectorAll('.seg-btn').forEach((b) => {
        const active = b === btn;
        b.classList.toggle('active', active);
        b.setAttribute('aria-checked', String(active));
      });
      if ($('error-input').value.trim().length >= 3 && state.currentResult) {
        translateError();
      }
    });
  });

  $('bookmark-btn').addEventListener('click', () => {
    if (!state.currentError) return;
    const key = makeHistoryId(state.currentError);
    const item = state.history.find((h) => h.key === key);
    if (item) {
      item.saved = !item.saved;
      saveHistory();
      syncBookmarkButton();
      showToast(item.saved ? 'Saved to bookmarks' : 'Removed from bookmarks');
    }
  });

  $('copy-md-btn').addEventListener('click', () => {
    if (!state.currentResult) return;
    const md = buildMarkdownReport(state.currentError, state.currentResult);
    copyText(md, 'Markdown summary copied!');
  });

  $('copy-query-btn').addEventListener('click', () => {
    copyText($('res-docs-query').textContent, 'Search query copied!');
  });

  document.querySelectorAll('.mini-copy').forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = $(btn.dataset.copyTarget);
      if (target) copyText(target.textContent, 'Code snippet copied!');
    });
  });

  // Dictionary filters
  $('dict-search').addEventListener('input', renderDictionary);
  $('dict-category').addEventListener('change', renderDictionary);
  $('dict-severity').addEventListener('change', renderDictionary);

  // History actions
  $('filter-saved-only').addEventListener('change', renderHistory);

  $('export-history-btn').addEventListener('click', () => {
    if (!state.history.length) {
      showToast('History is empty — nothing to export.');
      return;
    }
    const blob = new Blob([JSON.stringify(state.history, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `errplain-history-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
    showToast('Exported history JSON');
  });

  $('clear-history-btn').addEventListener('click', () => {
    if (!state.history.length) return;
    state.history = [];
    saveHistory();
    renderHistory();
    syncBookmarkButton();
    showToast('History cleared');
  });
}

// Initialize app
async function init() {
  initTheme();
  loadHistory();
  updateCharCounter();
  bindEvents();
  await Promise.all([loadHealth(), loadSamples(), loadDictionary()]);
}

init();
