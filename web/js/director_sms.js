/**
 * Director Overview, Parent SMS Notifications & Offline Sync Status.
 *
 * Rendered inside #page-body for:
 *   - 'dashboard'     -> school KPI overview + quick navigation (director/headteacher)
 *   - 'communication' -> notification templates, SMS delivery logs, send modal,
 *                       and the offline sync queue panel
 *
 * Conventions mirror billing.js / academics.js / students.js.
 */

import { api, ApiError } from './api.js';
import { getRole } from './auth.js';

const OVERVIEW_ROLES = ['director', 'headteacher'];

export function isDirectorSmsSection(sectionId, role) {
  return OVERVIEW_ROLES.includes(role) && (sectionId === 'dashboard' || sectionId === 'communication');
}

/* ------------------------------------------------------------------ */
/* Helpers                                                             */
/* ------------------------------------------------------------------ */

function escapeHtml(str) {
  return String(str ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[c]));
}

function showToast(message, type = 'info') {
  const container = document.getElementById('toast-container');
  if (!container) return;
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  toast.setAttribute('role', 'status');
  const text = document.createElement('span');
  text.textContent = message;
  const close = document.createElement('button');
  close.type = 'button';
  close.setAttribute('aria-label', 'Dismiss');
  close.textContent = '×';
  close.addEventListener('click', () => toast.remove());
  toast.append(text, close);
  container.appendChild(toast);
  setTimeout(() => toast.remove(), 5000);
}

function errorMessage(err, fallback = 'Something went wrong.') {
  if (err instanceof ApiError) return err.message;
  return err?.message || fallback;
}

function fmtDateTime(value) {
  if (!value) return '—';
  const d = new Date(value);
  return Number.isNaN(d.getTime())
    ? String(value)
    : d.toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' });
}

function fmtMoney(value) {
  const n = Number(value ?? 0);
  return Number.isFinite(n)
    ? `UGX ${n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
    : 'UGX 0.00';
}

function statusBadge(status) {
  const s = String(status || 'unknown').toLowerCase();
  const cls = ['sent', 'queued', 'failed', 'delivered', 'paid', 'partial', 'pending', 'published', 'draft', 'generated'].includes(s)
    ? s
    : 'unknown';
  return `<span class="badge-status ${cls}">${escapeHtml(status)}</span>`;
}

function openModal(title, bodyHtml, wide = false) {
  closeModal();
  const overlay = document.createElement('div');
  overlay.className = 'modal-overlay';
  overlay.innerHTML = `
    <div class="modal ${wide ? 'modal-wide' : ''}" role="dialog" aria-modal="true" aria-label="${escapeHtml(title)}">
      <div class="modal-header">
        <h3>${escapeHtml(title)}</h3>
        <button type="button" class="modal-close" aria-label="Close">&times;</button>
      </div>
      <div class="modal-body">${bodyHtml}</div>
    </div>`;
  const close = () => closeModal();
  overlay.addEventListener('click', (e) => {
    if (e.target === overlay) close();
  });
  overlay.querySelector('.modal-close').addEventListener('click', close);
  document.addEventListener('keydown', function onKey(e) {
    if (e.key === 'Escape') {
      close();
      document.removeEventListener('keydown', onKey);
    }
  });
  document.body.appendChild(overlay);
  return overlay;
}

function closeModal() {
  document.querySelectorAll('.modal-overlay').forEach((el) => el.remove());
}

function navigateTo(sectionId) {
  const btn = document.querySelector(`.nav-item[data-section="${sectionId}"]`);
  if (btn) btn.click();
}

/* ------------------------------------------------------------------ */
/* Offline sync queue (localStorage)                                   */
/* ------------------------------------------------------------------ */

const QUEUE_KEY = 'sms_sync_queue';
const LAST_SYNC_KEY = 'sms_sync_last_result';

export function loadSyncQueue() {
  try {
    const raw = localStorage.getItem(QUEUE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveSyncQueue(items) {
  try {
    localStorage.setItem(QUEUE_KEY, JSON.stringify(items));
  } catch {
    /* storage unavailable */
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('sms-sync-queue-changed'));
  }
}

/**
 * True when a request failed because the device is offline or the network
 * is unreachable — as opposed to an HTTP error (400/403/422/500) which
 * should NOT be queued for later sync.
 */
export function isOfflineFailure(err) {
  if (typeof navigator !== 'undefined' && !navigator.onLine) return true;
  return err instanceof ApiError && err.status === 0;
}

/** Enqueue an offline mutation for later /sync/push flush. */
export function enqueueSyncMutation(mutation) {
  const queue = loadSyncQueue();
  queue.push({
    client_mutation_id: crypto.randomUUID(),
    entity_type: mutation.entity_type, // 'mark' | 'attendance'
    entity_id: mutation.entity_id || null,
    operation: mutation.operation || 'create',
    payload: mutation.payload || {},
    client_timestamp: new Date().toISOString(),
    queued_at: new Date().toISOString(),
  });
  saveSyncQueue(queue);
  return queue.length;
}

function getLastSyncResult() {
  try {
    const raw = localStorage.getItem(LAST_SYNC_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function setLastSyncResult(result) {
  try {
    localStorage.setItem(LAST_SYNC_KEY, JSON.stringify(result));
  } catch {
    /* ignore */
  }
}

/* ------------------------------------------------------------------ */
/* Sync status panel                                                   */
/* ------------------------------------------------------------------ */

let syncPanelRefs = null;
let syncContainer = null;
let connectivityBound = false;

function syncPanelHtml() {
  const queue = loadSyncQueue();
  const last = getLastSyncResult();
  const online = typeof navigator !== 'undefined' ? navigator.onLine : true;
  return `
    <div class="sync-panel">
      <div class="sync-status-row">
        <span class="sync-dot ${online ? 'online' : 'offline'}"></span>
        <strong>${online ? 'Online' : 'Offline'}</strong>
        <span class="muted">· ${queue.length} pending mutation(s)</span>
        ${last ? `<span class="muted">· last sync ${escapeHtml(fmtDateTime(last.at))}: ${last.synced} synced, ${last.failed} failed</span>` : ''}
      </div>
      <div class="sync-actions">
        <button type="button" id="sync-now" class="btn btn-primary btn-sm" ${queue.length ? '' : 'disabled'}>Sync Now</button>
        <button type="button" id="sync-clear" class="btn btn-secondary btn-sm" ${queue.length ? '' : 'disabled'}>Clear Queue</button>
      </div>
      <div id="sync-result" class="muted"></div>
    </div>`;
}

/**
 * Flush the localStorage sync queue to POST /sync/push.
 * Returns { synced, failed, remaining } — safe to call from anywhere
 * (e.g. the global 'online' auto-flush); DOM panel updates are skipped
 * when the sync panel isn't on screen.
 */
export async function flushSyncQueue({ silent = false } = {}) {
  const queue = loadSyncQueue();
  if (!queue.length) {
    if (!silent) showToast('Sync queue is empty.', 'info');
    return { synced: 0, failed: 0, remaining: 0 };
  }
  const btn = document.getElementById('sync-now');
  const resultEl = document.getElementById('sync-result');
  if (btn) {
    btn.disabled = true;
    btn.textContent = 'Syncing…';
  }
  if (resultEl) resultEl.textContent = '';

  try {
    const res = await api.post('/sync/push', { mutations: queue });
    const results = res.results || [];
    const failedIds = new Set(
      results.filter((r) => !r.processed).map((r) => r.client_mutation_id),
    );
    const remaining = queue.filter((m) => failedIds.has(m.client_mutation_id));
    saveSyncQueue(remaining);

    const synced = results.length - failedIds.size;
    setLastSyncResult({
      at: new Date().toISOString(),
      synced,
      failed: failedIds.size,
    });
    if (resultEl) {
      resultEl.innerHTML = `Synced ${synced}, failed ${failedIds.size}.` +
        (failedIds.size
          ? ' <span class="amount-due">Failed items remain queued for retry.</span>'
          : '');
    }
    showToast(
      failedIds.size
        ? `Sync complete: ${synced} synced, ${failedIds.size} failed.`
        : `Sync complete: ${synced} mutation(s) synced.`,
      failedIds.size ? 'error' : 'success',
    );
    return { synced, failed: failedIds.size, remaining: remaining.length };
  } catch (err) {
    if (resultEl) {
      resultEl.innerHTML = `<span class="amount-due">${escapeHtml(errorMessage(err, 'Sync failed — mutations remain queued.'))}</span>`;
    }
    showToast(errorMessage(err, 'Sync failed.'), 'error');
    return { synced: 0, failed: queue.length, remaining: queue.length };
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = 'Sync Now';
    }
    if (syncContainer) renderSyncPanel(syncContainer);
  }
}

function renderSyncPanel(rootEl) {
  const panel = rootEl.querySelector('#sync-panel-slot');
  if (!panel) return;
  syncContainer = rootEl;
  panel.innerHTML = syncPanelHtml();
  syncPanelRefs = panel;

  const syncBtn = panel.querySelector('#sync-now');
  const clearBtn = panel.querySelector('#sync-clear');
  if (syncBtn) syncBtn.addEventListener('click', flushSyncQueue);
  if (clearBtn) {
    clearBtn.addEventListener('click', () => {
      saveSyncQueue([]);
      showToast('Sync queue cleared.', 'info');
      renderSyncPanel(rootEl);
    });
  }
}

function bindConnectivity(rootEl) {
  if (connectivityBound) return;
  connectivityBound = true;
  const update = () => {
    if (syncContainer) renderSyncPanel(syncContainer);
  };
  window.addEventListener('online', update);
  window.addEventListener('offline', update);
}

/* ------------------------------------------------------------------ */
/* Director overview                                                   */
/* ------------------------------------------------------------------ */

const kpiState = { loading: false, data: null, error: '' };

async function loadKpis() {
  kpiState.loading = true;
  kpiState.error = '';
  const [studentsRes, classesRes, invoicesRes, rcRes, notifRes] = await Promise.allSettled([
    api.get('/students?limit=1'),
    api.get('/classes?limit=100'),
    api.get('/invoices?limit=100'),
    api.get('/report-cards?status=published&limit=1'),
    api.get('/notifications/logs?limit=100'),
  ]);

  const data = {};
  data.students =
    studentsRes.status === 'fulfilled' ? studentsRes.value?.total ?? 0 : null;
  data.classes =
    classesRes.status === 'fulfilled' ? (classesRes.value || []).length : null;
  data.publishedCards =
    rcRes.status === 'fulfilled' ? rcRes.value?.total ?? 0 : null;
  data.notifications =
    notifRes.status === 'fulfilled' ? notifRes.value?.total ?? 0 : null;

  // Finance: billed / collected / outstanding from invoice details.
  if (invoicesRes.status === 'fulfilled') {
    const invoices = Array.isArray(invoicesRes.value) ? invoicesRes.value : [];
    const details = await Promise.all(
      invoices.map((inv) =>
        api.get(`/invoices/${inv.id}`).catch(() => ({
          ...inv,
          paid_amount: 0,
          balance: inv.total_amount ?? 0,
        })),
      ),
    );
    data.finance = details.reduce(
      (acc, inv) => {
        acc.billed += Number(inv.total_amount ?? 0);
        acc.paid += Number(inv.paid_amount ?? 0);
        acc.balance += Number(inv.balance ?? 0);
        return acc;
      },
      { billed: 0, paid: 0, balance: 0 },
    );
    data.financePartial = invoices.length >= 100;
  } else {
    data.finance = null;
  }

  kpiState.data = data;
  kpiState.loading = false;
}

function kpiCard(label, value, sub = '') {
  return `
    <div class="summary-card kpi-card">
      <span class="summary-label">${escapeHtml(label)}</span>
      <span class="summary-value">${value}</span>
      ${sub ? `<span class="kpi-sub">${escapeHtml(sub)}</span>` : ''}
    </div>`;
}

function renderOverview(container) {
  container.innerHTML = `
    <div class="director-overview">
      <div id="kpi-grid" class="billing-summary">
        ${kpiState.loading ? '<p class="muted">Loading school metrics…</p>' : ''}
      </div>

      <h3 class="section-heading">Quick Access</h3>
      <div class="quick-nav-grid">
        <button type="button" class="quick-nav-card" data-nav="fees">
          <strong>Bursary &amp; Billing</strong>
          <span class="muted">Invoices, payments &amp; ledger</span>
        </button>
        <button type="button" class="quick-nav-card" data-nav="academics">
          <strong>Academics</strong>
          <span class="muted">Marks entry &amp; report cards</span>
        </button>
        <button type="button" class="quick-nav-card" data-nav="students">
          <strong>Students &amp; Attendance</strong>
          <span class="muted">Directory, guardians &amp; register</span>
        </button>
        <button type="button" class="quick-nav-card" data-nav="communication">
          <strong>SMS &amp; Notifications</strong>
          <span class="muted">Parent messages &amp; delivery logs</span>
        </button>
      </div>

      <h3 class="section-heading">System</h3>
      <div id="sync-panel-slot"></div>
    </div>`;

  container.querySelectorAll('[data-nav]').forEach((btn) =>
    btn.addEventListener('click', () => navigateTo(btn.dataset.nav)),
  );

  renderKpis(container);
  renderSyncPanel(container);
  bindConnectivity(container);
}

function renderKpis(container) {
  const grid = container.querySelector('#kpi-grid');
  if (!grid) return;
  if (kpiState.loading) {
    grid.innerHTML = '<p class="muted">Loading school metrics…</p>';
    return;
  }
  const d = kpiState.data || {};
  const fin = d.finance;
  grid.innerHTML = [
    kpiCard('Total Students', d.students ?? '—'),
    kpiCard('Active Classes', d.classes ?? '—'),
    kpiCard('Fees Billed', fin ? fmtMoney(fin.billed) : '—', fin?.partial ? 'based on latest 100 invoices' : ''),
    kpiCard('Collected', fin ? fmtMoney(fin.paid) : '—', fin?.partial ? 'based on latest 100 invoices' : ''),
    kpiCard(
      'Outstanding',
      fin ? fmtMoney(fin.balance) : '—',
      fin?.partial ? 'based on latest 100 invoices' : '',
    ),
    kpiCard('Report Cards Published', d.publishedCards ?? '—'),
    kpiCard('Notifications Sent', d.notifications ?? '—'),
  ].join('');
}

/* ------------------------------------------------------------------ */
/* SMS & notifications view                                            */
/* ------------------------------------------------------------------ */

const smsState = {
  tab: 'logs',
  logs: [],
  logsTotal: 0,
  templates: [],
  templatesTotal: 0,
  filters: { status: '', channel: '', event_type: '' },
  loading: false,
  loadError: '',
};

const EVENT_TYPES = ['payment_received', 'fee_reminder', 'report_card_published'];
const CHANNELS = ['sms', 'in_app'];
const LOG_STATUSES = ['queued', 'sent', 'failed'];
const PROVIDERS = ['mock', 'africastalking', 'mtn_sms', 'airtel_sms'];

function smsShellHtml() {
  return `
    <div class="sms-view">
      <div class="academics-toolbar">
        <div class="academics-tabs sms-tabs">
          <button type="button" class="academics-tab ${smsState.tab === 'logs' ? 'active' : ''}" data-tab="logs">Message Logs</button>
          <button type="button" class="academics-tab ${smsState.tab === 'templates' ? 'active' : ''}" data-tab="templates">Templates</button>
        </div>
        <div class="academics-actions">
          <button type="button" id="sms-send" class="btn btn-primary">Send SMS</button>
          <button type="button" id="sms-refresh" class="btn btn-secondary btn-sm">Refresh</button>
        </div>
      </div>

      <div id="sms-filters" class="academics-toolbar" ${smsState.tab === 'logs' ? '' : 'hidden'}>
        <div class="academics-filters">
          <div class="filter-field">
            <label for="sms-f-status">Status</label>
            <select id="sms-f-status" class="academics-select">
              <option value="">All statuses</option>
              ${LOG_STATUSES.map((s) => `<option value="${s}" ${smsState.filters.status === s ? 'selected' : ''}>${s[0].toUpperCase() + s.slice(1)}</option>`).join('')}
            </select>
          </div>
          <div class="filter-field">
            <label for="sms-f-channel">Channel</label>
            <select id="sms-f-channel" class="academics-select">
              <option value="">All channels</option>
              ${CHANNELS.map((c) => `<option value="${c}" ${smsState.filters.channel === c ? 'selected' : ''}>${c.toUpperCase()}</option>`).join('')}
            </select>
          </div>
          <div class="filter-field">
            <label for="sms-f-event">Event</label>
            <select id="sms-f-event" class="academics-select">
              <option value="">All events</option>
              ${EVENT_TYPES.map((e) => `<option value="${e}" ${smsState.filters.event_type === e ? 'selected' : ''}>${e.replace(/_/g, ' ')}</option>`).join('')}
            </select>
          </div>
        </div>
      </div>

      ${smsState.loadError ? `<div class="alert alert-error" role="alert">${escapeHtml(smsState.loadError)}</div>` : ''}
      <div id="sms-table-wrap"></div>

      <h3 class="section-heading">Offline Sync</h3>
      <div id="sync-panel-slot"></div>
    </div>`;
}

function logRow(log) {
  const preview = String(log.message_body || '').slice(0, 90);
  return `
    <tr>
      <td>${fmtDateTime(log.sent_at || log.created_at)}</td>
      <td><code>${escapeHtml(log.recipient_phone)}</code></td>
      <td>${escapeHtml(String(log.event_type || '').replace(/_/g, ' '))}</td>
      <td>${escapeHtml(String(log.channel || '').toUpperCase())}</td>
      <td class="sms-preview" title="${escapeHtml(log.message_body || '')}">${escapeHtml(preview)}${String(log.message_body || '').length > 90 ? '…' : ''}</td>
      <td>${statusBadge(log.status)}</td>
    </tr>`;
}

function templateRow(t) {
  return `
    <tr>
      <td>${escapeHtml(String(t.event_type || '').replace(/_/g, ' '))}</td>
      <td>${escapeHtml(String(t.channel || '').toUpperCase())}</td>
      <td class="sms-preview" title="${escapeHtml(t.body_template || '')}">${escapeHtml(String(t.body_template || '').slice(0, 110))}${String(t.body_template || '').length > 110 ? '…' : ''}</td>
      <td>${t.is_active ? '<span class="badge-status active">active</span>' : '<span class="badge-status archived">inactive</span>'}</td>
    </tr>`;
}

function renderSmsTable() {
  const wrap = document.getElementById('sms-table-wrap');
  if (!wrap) return;
  if (smsState.tab === 'logs') {
    const rows = smsState.logs;
    wrap.innerHTML = `
      <div class="academics-table-wrap">
        <table class="billing-table">
          <thead>
            <tr>
              <th>Time</th>
              <th>Recipient</th>
              <th>Event</th>
              <th>Channel</th>
              <th>Message</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            ${rows.length
              ? rows.map(logRow).join('')
              : `<tr><td colspan="6" class="empty-cell">${smsState.loading ? 'Loading logs…' : 'No notifications logged yet.'}</td></tr>`}
          </tbody>
        </table>
        ${smsState.logsTotal > rows.length ? `<p class="muted table-note">Showing ${rows.length} of ${smsState.logsTotal} log entries.</p>` : ''}
      </div>`;
  } else {
    const rows = smsState.templates;
    wrap.innerHTML = `
      <div class="academics-table-wrap">
        <table class="billing-table">
          <thead>
            <tr>
              <th>Event</th>
              <th>Channel</th>
              <th>Template</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            ${rows.length
              ? rows.map(templateRow).join('')
              : `<tr><td colspan="4" class="empty-cell">${smsState.loading ? 'Loading templates…' : 'No templates found.'}</td></tr>`}
          </tbody>
        </table>
      </div>`;
  }
}

async function loadSmsData() {
  smsState.loading = true;
  smsState.loadError = '';
  renderSmsTable();
  try {
    if (smsState.tab === 'logs') {
      const params = new URLSearchParams({ limit: '100' });
      if (smsState.filters.status) params.set('status', smsState.filters.status);
      if (smsState.filters.channel) params.set('channel', smsState.filters.channel);
      if (smsState.filters.event_type) params.set('event_type', smsState.filters.event_type);
      const data = await api.get(`/notifications/logs?${params.toString()}`);
      smsState.logs = data.logs || [];
      smsState.logsTotal = data.total ?? smsState.logs.length;
    } else {
      const data = await api.get('/notifications/templates?limit=100');
      smsState.templates = data.templates || [];
      smsState.templatesTotal = data.total ?? smsState.templates.length;
    }
  } catch (err) {
    smsState.loadError = errorMessage(err, 'Failed to load notifications.');
  } finally {
    smsState.loading = false;
    renderSmsTable();
  }
}

/* ------------------------------------------------------------------ */
/* Send notification modal                                             */
/* ------------------------------------------------------------------ */

async function openSendModal() {
  let students = [];
  try {
    const data = await api.get('/students?limit=100&status=active');
    students = data.students || [];
  } catch {
    students = [];
  }

  const overlay = openModal('Send Notification', `
    <form id="send-form" class="billing-form">
      <div class="form-group">
        <label for="send-recipient">Recipient *</label>
        <select id="send-recipient">
          <option value="">Select a student (uses primary guardian phone)…</option>
          ${students
            .map((s) => `<option value="${escapeHtml(s.id)}">${escapeHtml([s.first_name, s.last_name].filter(Boolean).join(' '))} — ${escapeHtml(s.admission_number)}</option>`)
            .join('')}
        </select>
        <span class="hint">Leave empty to send directly to a phone number below.</span>
      </div>

      <div class="form-row">
        <div class="form-group">
          <label for="send-phone">Or Phone Number</label>
          <input type="tel" id="send-phone" maxlength="30" placeholder="e.g. +2567XXXXXXXX">
        </div>
        <div class="form-group">
          <label for="send-channel">Channel</label>
          <select id="send-channel">
            ${CHANNELS.map((c) => `<option value="${c}">${c.toUpperCase()}</option>`).join('')}
          </select>
        </div>
      </div>

      <div class="form-row">
        <div class="form-group">
          <label for="send-event">Event Type</label>
          <select id="send-event">
            ${EVENT_TYPES.map((e) => `<option value="${e}">${e.replace(/_/g, ' ')}</option>`).join('')}
          </select>
        </div>
        <div class="form-group">
          <label for="send-provider">Provider</label>
          <select id="send-provider">
            <option value="">Auto</option>
            ${PROVIDERS.map((p) => `<option value="${p}">${p}</option>`).join('')}
          </select>
        </div>
      </div>

      <div class="form-group">
        <label for="send-body">Message *</label>
        <textarea id="send-body" rows="4" maxlength="2000" required placeholder="e.g. Dear parent, fees for Term 3 are due on 15 Dec 2026."></textarea>
      </div>

      <div id="send-error" class="alert alert-error" role="alert" hidden></div>
      <div class="modal-actions">
        <button type="button" class="btn btn-secondary" id="send-cancel">Cancel</button>
        <button type="submit" class="btn btn-primary" id="send-submit">Send</button>
      </div>
    </form>`);

  overlay.querySelector('#send-cancel').addEventListener('click', closeModal);

  overlay.querySelector('#send-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const errorEl = overlay.querySelector('#send-error');
    const submitBtn = overlay.querySelector('#send-submit');
    errorEl.hidden = true;

    const studentId = overlay.querySelector('#send-recipient').value || null;
    const phone = overlay.querySelector('#send-phone').value.trim() || null;
    const body = overlay.querySelector('#send-body').value.trim();

    if (!studentId && !phone) {
      errorEl.textContent = 'Select a student or enter a recipient phone number.';
      errorEl.hidden = false;
      return;
    }
    if (!body) {
      errorEl.textContent = 'Message body is required.';
      errorEl.hidden = false;
      return;
    }

    const provider = overlay.querySelector('#send-provider').value || null;
    const payload = {
      event_type: overlay.querySelector('#send-event').value,
      channel: overlay.querySelector('#send-channel').value,
      message_body: body,
      idempotency_key: `ui-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    };
    if (studentId) payload.student_id = studentId;
    if (phone) payload.recipient_phone = phone;
    if (provider) payload.provider = provider;

    submitBtn.disabled = true;
    submitBtn.textContent = 'Sending…';
    try {
      const log = await api.post('/notifications/send', payload);
      closeModal();
      showToast(
        `Notification ${log?.status === 'sent' ? 'sent' : 'queued'} to ${log?.recipient_phone || 'recipient'}.`,
        log?.status === 'failed' ? 'error' : 'success',
      );
      if (smsState.tab === 'logs') loadSmsData();
    } catch (err) {
      errorEl.textContent = errorMessage(err, 'Failed to send notification.');
      errorEl.hidden = false;
      submitBtn.disabled = false;
      submitBtn.textContent = 'Send';
    }
  });
}

function renderSmsView(container) {
  container.innerHTML = smsShellHtml();

  container.querySelectorAll('.sms-tabs .academics-tab').forEach((tab) =>
    tab.addEventListener('click', () => {
      smsState.tab = tab.dataset.tab;
      container.querySelectorAll('.sms-tabs .academics-tab').forEach((t) => {
        t.classList.toggle('active', t.dataset.tab === smsState.tab);
      });
      container.querySelector('#sms-filters').hidden = smsState.tab !== 'logs';
      loadSmsData();
    }),
  );

  container.querySelector('#sms-send').addEventListener('click', openSendModal);
  container.querySelector('#sms-refresh').addEventListener('click', loadSmsData);

  ['status', 'channel', 'event'].forEach((key) => {
    const id = `sms-f-${key === 'event' ? 'event' : key}`;
    const sel = container.querySelector(`#${id}`);
    if (!sel) return;
    sel.addEventListener('change', () => {
      smsState.filters[key === 'event' ? 'event_type' : key] = sel.value;
      loadSmsData();
    });
  });

  renderSmsTable();
  renderSyncPanel(container);
  bindConnectivity(container);
  loadSmsData();
}

/* ------------------------------------------------------------------ */
/* Global sync badge & auto-flush (all roles)                          */
/* ------------------------------------------------------------------ */

let syncBadgeBound = false;
let syncFlushInFlight = false;

function updateSyncBadge() {
  let badge = document.getElementById('sync-status-badge');
  if (!badge) {
    const topbarRight = document.querySelector('.topbar-right');
    if (!topbarRight) return;
    badge = document.createElement('button');
    badge.type = 'button';
    badge.id = 'sync-status-badge';
    badge.className = 'sync-badge';
    badge.addEventListener('click', () => {
      if (loadSyncQueue().length) flushSyncQueue();
    });
    topbarRight.prepend(badge);
  }

  const pending = loadSyncQueue().length;
  const online = typeof navigator !== 'undefined' ? navigator.onLine : true;

  if (!online) {
    badge.className = 'sync-badge offline';
    badge.textContent = pending ? `Offline · ${pending} queued` : 'Offline';
    badge.title = pending ? 'Reconnect to sync queued changes' : 'No internet connection';
  } else if (pending) {
    badge.className = 'sync-badge pending';
    badge.textContent = `${pending} queued`;
    badge.title = 'Click to sync now';
  } else {
    badge.className = 'sync-badge idle';
    badge.textContent = 'Synced';
    badge.title = 'All changes synced';
  }
}

async function autoFlushOnOnline() {
  updateSyncBadge();
  if (syncFlushInFlight || !loadSyncQueue().length) return;
  syncFlushInFlight = true;
  try {
    await flushSyncQueue({ silent: true });
  } finally {
    syncFlushInFlight = false;
    updateSyncBadge();
  }
}

/**
 * Install the global top-bar sync badge and wire automatic queue flushing
 * when the browser regains connectivity. Safe to call on every login —
 * listeners are bound once.
 */
export function initGlobalSyncBadge() {
  if (syncBadgeBound) {
    updateSyncBadge();
    return;
  }
  syncBadgeBound = true;
  updateSyncBadge();
  window.addEventListener('sms-sync-queue-changed', updateSyncBadge);
  window.addEventListener('online', autoFlushOnOnline);
  window.addEventListener('offline', updateSyncBadge);
}

/* ------------------------------------------------------------------ */
/* Entry point                                                         */
/* ------------------------------------------------------------------ */

export async function renderDirectorSms(sectionId) {
  const pageBody = document.getElementById('page-body');
  if (!pageBody) return;

  pageBody.innerHTML = '<div id="director-root"><p class="muted">Loading…</p></div>';
  const root = document.getElementById('director-root');

  if (sectionId === 'dashboard') {
    const loading = loadKpis();
    renderOverview(root);
    loading.then(() => renderKpis(root));
    return;
  }

  renderSmsView(root);
}
