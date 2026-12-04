/**
 * Parent Portal — strictly read-only views scoped to the parent's linked
 * children via /parents/me/* endpoints.
 *
 * Sections handled (role === 'parent'):
 *   - 'dashboard'     -> child selector + fee/attendance KPI overview
 *   - 'fees'          -> invoices, balance, payment receipts (PDF)
 *   - 'attendance'    -> recent attendance records + status counts
 *   - 'reports'       -> published report cards + PDF download
 *   - 'communication' -> parent-scoped SMS/notification delivery logs
 *
 * Conventions mirror billing.js / academics.js / director_sms.js.
 * No mutation UI is rendered for parents anywhere in this module.
 */

import { api, apiBlob, ApiError } from './api.js';

export function isParentPortalSection(sectionId, role) {
  return (
    role === 'parent' &&
    ['dashboard', 'fees', 'attendance', 'reports', 'communication'].includes(sectionId)
  );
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

function errorMessage(err, fallback) {
  if (err instanceof ApiError) return err.message || fallback;
  return err?.message || fallback;
}

function fmtMoney(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return '—';
  return `UGX ${n.toLocaleString('en-US', { maximumFractionDigits: 0 })}`;
}

function fmtDate(value) {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

function fmtDateTime(value) {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleString('en-GB', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function statusBadge(status) {
  const cls = String(status || 'unknown').toLowerCase().replace(/\s+/g, '-');
  return `<span class="badge-status ${escapeHtml(cls)}">${escapeHtml(String(status || 'unknown').replace(/_/g, ' '))}</span>`;
}

function childName(child) {
  return [child.first_name, child.last_name].filter(Boolean).join(' ');
}

async function downloadPdf(path, fallbackName) {
  try {
    const blob = await apiBlob(path);
    const url = URL.createObjectURL(blob);
    const win = window.open(url, '_blank');
    setTimeout(() => URL.revokeObjectURL(url), 60000);
    if (!win) {
      const a = document.createElement('a');
      a.href = url;
      a.download = fallbackName || 'document.pdf';
      a.click();
    }
  } catch (err) {
    showToast(errorMessage(err, 'Failed to download PDF.'), 'error');
  }
}

/* ------------------------------------------------------------------ */
/* State                                                               */
/* ------------------------------------------------------------------ */

const state = {
  section: null,
  me: null,               // /parents/me response
  childId: null,          // selected child student_id
  loading: false,
  error: null,
  // per-child caches
  invoices: {},           // childId -> InvoiceWithBalance[]
  balance: {},            // childId -> StudentBalanceResponse
  ledger: {},             // childId -> LedgerEntryResponse[]
  attendance: {},         // childId -> ParentAttendanceSummary
  reportCards: {},        // childId -> ReportCard[]
  messages: null,         // NotificationLogListResponse
  messagesLoading: false,
};

async function loadMe() {
  state.me = await api.get('/parents/me');
  const children = state.me?.children || [];
  if (!state.childId || !children.some((c) => c.id === state.childId)) {
    state.childId = children[0]?.id || null;
  }
  return state.me;
}

function childSelectorHtml() {
  const children = state.me?.children || [];
  if (children.length <= 1) return '';
  return `
    <div class="academics-filters child-selector">
      <label for="parent-child-select">Child</label>
      <select id="parent-child-select" class="academics-select">
        ${children
          .map(
            (c) =>
              `<option value="${escapeHtml(c.id)}" ${c.id === state.childId ? 'selected' : ''}>
                ${escapeHtml(childName(c))} (${escapeHtml(c.admission_number)})
              </option>`,
          )
          .join('')}
      </select>
    </div>`;
}

function bindChildSelector(container) {
  const sel = container.querySelector('#parent-child-select');
  if (!sel) return;
  sel.addEventListener('change', () => {
    state.childId = sel.value;
    renderCurrent();
  });
}

function selectedChild() {
  return (state.me?.children || []).find((c) => c.id === state.childId) || null;
}

function kpiCard(label, value, sub = '') {
  return `
    <div class="summary-card kpi-card">
      <span class="summary-label">${escapeHtml(label)}</span>
      <span class="summary-value">${escapeHtml(value)}</span>
      ${sub ? `<span class="kpi-sub">${escapeHtml(sub)}</span>` : ''}
    </div>`;
}

/* ------------------------------------------------------------------ */
/* Data loaders                                                        */
/* ------------------------------------------------------------------ */

async function loadInvoices(childId) {
  if (state.invoices[childId]) return state.invoices[childId];
  const data = await api.get(`/parents/me/students/${childId}/invoices`);
  state.invoices[childId] = Array.isArray(data) ? data : [];
  return state.invoices[childId];
}

async function loadBalance(childId) {
  if (state.balance[childId]) return state.balance[childId];
  const data = await api.get(`/parents/me/students/${childId}/balance`);
  state.balance[childId] = data;
  return data;
}

async function loadLedger(childId) {
  if (state.ledger[childId]) return state.ledger[childId];
  const data = await api.get(`/ledger/student/${childId}`, { } );
  state.ledger[childId] = Array.isArray(data) ? data : [];
  return state.ledger[childId];
}

async function loadAttendance(childId) {
  if (state.attendance[childId]) return state.attendance[childId];
  const data = await api.get(`/parents/me/students/${childId}/attendance?limit=60`);
  state.attendance[childId] = data;
  return data;
}

async function loadReportCards(childId) {
  if (state.reportCards[childId]) return state.reportCards[childId];
  const data = await api.get(`/parents/me/students/${childId}/report-cards`);
  state.reportCards[childId] = data?.report_cards || [];
  return state.reportCards[childId];
}

async function loadMessages() {
  state.messagesLoading = true;
  try {
    state.messages = await api.get('/notifications/logs?limit=100');
  } finally {
    state.messagesLoading = false;
  }
  return state.messages;
}

/* ------------------------------------------------------------------ */
/* Dashboard                                                           */
/* ------------------------------------------------------------------ */

function renderDashboard(container) {
  const child = selectedChild();
  container.innerHTML = `
    <div class="parent-portal">
      ${childSelectorHtml()}
      ${child ? `<p class="muted">Viewing <strong>${escapeHtml(childName(child))}</strong> · ${escapeHtml(child.class_name || 'Class not set')} · ${escapeHtml(child.admission_number)}</p>` : ''}
      <div id="parent-kpi-grid" class="billing-summary">
        <p class="muted">Loading summary…</p>
      </div>
      <h3 class="section-heading">Quick Access</h3>
      <div class="quick-nav-grid">
        <button type="button" class="quick-nav-card" data-nav="fees">
          <strong>Fees &amp; Receipts</strong>
          <span class="muted">Invoices, balances &amp; payment receipts</span>
        </button>
        <button type="button" class="quick-nav-card" data-nav="attendance">
          <strong>Attendance</strong>
          <span class="muted">Recent register records for ${escapeHtml(child ? childName(child) : 'your child')}</span>
        </button>
        <button type="button" class="quick-nav-card" data-nav="reports">
          <strong>Report Cards</strong>
          <span class="muted">Published UNEB report cards</span>
        </button>
        <button type="button" class="quick-nav-card" data-nav="communication">
          <strong>Messages</strong>
          <span class="muted">SMS notifications sent to you</span>
        </button>
      </div>
    </div>`;

  bindChildSelector(container);
  container.querySelectorAll('[data-nav]').forEach((btn) =>
    btn.addEventListener('click', () => navigateTo(btn.dataset.nav)),
  );

  if (!child) {
    container.querySelector('#parent-kpi-grid').innerHTML =
      '<p class="muted">No children are linked to this account yet. Please contact the school office.</p>';
    return;
  }
  loadDashboardKpis(container, child.id);
}

async function loadDashboardKpis(container, childId) {
  const grid = container.querySelector('#parent-kpi-grid');
  if (!grid) return;
  try {
    const [invoices, balance, attendance] = await Promise.all([
      loadInvoices(childId),
      loadBalance(childId).catch(() => null),
      loadAttendance(childId).catch(() => null),
    ]);

    const billed = invoices.reduce((s, i) => s + Number(i.total_amount || 0), 0);
    const paid = invoices.reduce((s, i) => s + Number(i.paid_amount || 0), 0);
    const outstanding = balance?.balance ?? invoices.reduce((s, i) => s + Number(i.balance || 0), 0);
    const counts = attendance?.counts || {};
    const present = Number(counts.present || 0);
    const total = attendance?.total || 0;
    const rate = total ? Math.round((present / total) * 100) : null;

    grid.innerHTML = [
      kpiCard('Fees Billed', fmtMoney(billed), `${invoices.length} invoice(s)`),
      kpiCard('Amount Paid', fmtMoney(paid)),
      kpiCard('Outstanding', fmtMoney(outstanding), outstanding > 0 ? 'balance due' : 'account clear'),
      kpiCard('Attendance', rate === null ? '—' : `${rate}%`, `${present}/${total} recent records present`),
    ].join('');
  } catch (err) {
    grid.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(errorMessage(err, 'Failed to load summary.'))}</div>`;
  }
}

/* ------------------------------------------------------------------ */
/* Fees & receipts                                                     */
/* ------------------------------------------------------------------ */

function invoiceRow(inv) {
  return `
    <tr>
      <td><code>${escapeHtml(inv.invoice_number || '—')}</code></td>
      <td>${fmtDate(inv.due_date)}</td>
      <td class="num">${escapeHtml(fmtMoney(inv.total_amount))}</td>
      <td class="num">${escapeHtml(fmtMoney(inv.paid_amount))}</td>
      <td class="num">${escapeHtml(fmtMoney(inv.balance))}</td>
      <td>${statusBadge(inv.status)}</td>
    </tr>`;
}

function paymentRow(entry) {
  return `
    <tr>
      <td>${fmtDateTime(entry.created_at)}</td>
      <td><code>${escapeHtml(entry.reference_id || '—')}</code></td>
      <td>${escapeHtml(String(entry.source || '').replace(/_/g, ' '))}</td>
      <td class="num">${escapeHtml(fmtMoney(entry.amount))}</td>
      <td class="actions-col">
        <button type="button" class="btn btn-sm btn-secondary" data-receipt="${escapeHtml(entry.id)}">Receipt (PDF)</button>
      </td>
    </tr>`;
}

function renderFees(container) {
  const child = selectedChild();
  container.innerHTML = `
    <div class="parent-portal">
      ${childSelectorHtml()}
      ${child ? `<p class="muted">Fees for <strong>${escapeHtml(childName(child))}</strong> · ${escapeHtml(child.admission_number)}</p>` : ''}
      <div id="fees-content"><p class="muted">Loading invoices…</p></div>
    </div>`;

  bindChildSelector(container);
  if (!child) {
    container.querySelector('#fees-content').innerHTML =
      '<p class="muted">No children are linked to this account yet.</p>';
    return;
  }
  loadFeesView(container, child.id);
}

async function loadFeesView(container, childId) {
  const el = container.querySelector('#fees-content');
  if (!el) return;
  try {
    const [invoices, ledger] = await Promise.all([loadInvoices(childId), loadLedger(childId)]);
    const payments = ledger.filter((e) => String(e.source) === 'payment');
    const billed = invoices.reduce((s, i) => s + Number(i.total_amount || 0), 0);
    const paid = invoices.reduce((s, i) => s + Number(i.paid_amount || 0), 0);
    const outstanding = invoices.reduce((s, i) => s + Number(i.balance || 0), 0);

    el.innerHTML = `
      <div class="billing-summary">
        ${kpiCard('Total Billed', fmtMoney(billed), `${invoices.length} invoice(s)`)}
        ${kpiCard('Total Paid', fmtMoney(paid))}
        ${kpiCard('Outstanding', fmtMoney(outstanding))}
      </div>

      <h3 class="section-heading">Invoices</h3>
      <div class="academics-table-wrap">
        <table class="billing-table">
          <thead>
            <tr><th>Invoice</th><th>Due Date</th><th class="num">Total</th><th class="num">Paid</th><th class="num">Balance</th><th>Status</th></tr>
          </thead>
          <tbody>
            ${invoices.length
              ? invoices.map(invoiceRow).join('')
              : '<tr><td colspan="6" class="empty-cell">No invoices found for this student.</td></tr>'}
          </tbody>
        </table>
      </div>

      <h3 class="section-heading">Payment Receipts</h3>
      <div class="academics-table-wrap">
        <table class="billing-table">
          <thead>
            <tr><th>Date</th><th>Reference</th><th>Method</th><th class="num">Amount</th><th></th></tr>
          </thead>
          <tbody>
            ${payments.length
              ? payments.map(paymentRow).join('')
              : '<tr><td colspan="5" class="empty-cell">No payments recorded yet.</td></tr>'}
          </tbody>
        </table>
      </div>
      <p class="muted table-note">Receipts are downloaded as PDF. All figures are read-only.</p>`;

    el.querySelectorAll('[data-receipt]').forEach((btn) =>
      btn.addEventListener('click', () =>
        downloadPdf(`/ledger/entries/${btn.dataset.receipt}/pdf`, `receipt-${btn.dataset.receipt}.pdf`),
      ),
    );
  } catch (err) {
    el.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(errorMessage(err, 'Failed to load fees.'))}</div>`;
  }
}

/* ------------------------------------------------------------------ */
/* Attendance                                                          */
/* ------------------------------------------------------------------ */

function attendanceRow(rec) {
  return `
    <tr>
      <td>${fmtDate(rec.date)}</td>
      <td>${statusBadge(rec.status)}</td>
      <td>${escapeHtml(rec.notes || '—')}</td>
    </tr>`;
}

function renderAttendance(container) {
  const child = selectedChild();
  container.innerHTML = `
    <div class="parent-portal">
      ${childSelectorHtml()}
      ${child ? `<p class="muted">Attendance for <strong>${escapeHtml(childName(child))}</strong> · ${escapeHtml(child.admission_number)}</p>` : ''}
      <div id="attendance-content"><p class="muted">Loading attendance…</p></div>
    </div>`;

  bindChildSelector(container);
  if (!child) {
    container.querySelector('#attendance-content').innerHTML =
      '<p class="muted">No children are linked to this account yet.</p>';
    return;
  }
  loadAttendanceView(container, child.id);
}

async function loadAttendanceView(container, childId) {
  const el = container.querySelector('#attendance-content');
  if (!el) return;
  try {
    const data = await loadAttendance(childId);
    const counts = data?.counts || {};
    const records = data?.records || [];

    el.innerHTML = `
      <div class="billing-summary">
        ${kpiCard('Records', data?.total ?? records.length)}
        ${['present', 'absent', 'late', 'excused']
          .map((s) => kpiCard(s[0].toUpperCase() + s.slice(1), counts[s] ?? 0))
          .join('')}
      </div>
      <h3 class="section-heading">Recent Records</h3>
      <div class="academics-table-wrap">
        <table class="billing-table">
          <thead>
            <tr><th>Date</th><th>Status</th><th>Notes</th></tr>
          </thead>
          <tbody>
            ${records.length
              ? records.map(attendanceRow).join('')
              : '<tr><td colspan="3" class="empty-cell">No attendance records yet.</td></tr>'}
          </tbody>
        </table>
      </div>
      ${data?.total > records.length ? `<p class="muted table-note">Showing the ${records.length} most recent of ${data.total} records.</p>` : ''}`;
  } catch (err) {
    el.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(errorMessage(err, 'Failed to load attendance.'))}</div>`;
  }
}

/* ------------------------------------------------------------------ */
/* Report cards                                                        */
/* ------------------------------------------------------------------ */

function reportCardRow(card, child) {
  const term = card.term_name || 'Term';
  const year = card.academic_year_name || '';
  return `
    <tr>
      <td>${escapeHtml(term)}${year ? ` <span class="muted">${escapeHtml(year)}</span>` : ''}</td>
      <td>${escapeHtml(card.mean_grade || '—')}</td>
      <td class="num">${card.mean_points != null ? escapeHtml(String(card.mean_points)) : '—'}</td>
      <td class="num">${card.class_rank != null ? `#${escapeHtml(String(card.class_rank))}` : '—'}</td>
      <td>${statusBadge(card.status)}</td>
      <td class="actions-col">
        <button type="button" class="btn btn-sm btn-secondary" data-rc-pdf="${escapeHtml(card.id)}">PDF</button>
      </td>
    </tr>`;
}

function renderReports(container) {
  const child = selectedChild();
  container.innerHTML = `
    <div class="parent-portal">
      ${childSelectorHtml()}
      ${child ? `<p class="muted">Published report cards for <strong>${escapeHtml(childName(child))}</strong> · ${escapeHtml(child.admission_number)}</p>` : ''}
      <div id="reports-content"><p class="muted">Loading report cards…</p></div>
    </div>`;

  bindChildSelector(container);
  if (!child) {
    container.querySelector('#reports-content').innerHTML =
      '<p class="muted">No children are linked to this account yet.</p>';
    return;
  }
  loadReportsView(container, child.id);
}

async function loadReportsView(container, childId) {
  const el = container.querySelector('#reports-content');
  if (!el) return;
  try {
    const cards = await loadReportCards(childId);
    el.innerHTML = `
      <div class="academics-table-wrap">
        <table class="billing-table">
          <thead>
            <tr><th>Term</th><th>Mean Grade</th><th class="num">Mean Points</th><th class="num">Class Rank</th><th>Status</th><th></th></tr>
          </thead>
          <tbody>
            ${cards.length
              ? cards.map((c) => reportCardRow(c, selectedChild())).join('')
              : '<tr><td colspan="6" class="empty-cell">No published report cards yet.</td></tr>'}
          </tbody>
        </table>
      </div>
      <p class="muted table-note">Only published report cards are visible to parents.</p>`;

    el.querySelectorAll('[data-rc-pdf]').forEach((btn) =>
      btn.addEventListener('click', () =>
        downloadPdf(`/parents/me/report-cards/${btn.dataset.rcPdf}/pdf`, `report-card-${btn.dataset.rcPdf}.pdf`),
      ),
    );
  } catch (err) {
    el.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(errorMessage(err, 'Failed to load report cards.'))}</div>`;
  }
}

/* ------------------------------------------------------------------ */
/* Messages (notification logs)                                        */
/* ------------------------------------------------------------------ */

function messageRow(log) {
  const preview = String(log.message_body || '').slice(0, 90);
  return `
    <tr>
      <td>${fmtDateTime(log.sent_at || log.created_at)}</td>
      <td>${escapeHtml(String(log.event_type || '').replace(/_/g, ' '))}</td>
      <td>${escapeHtml(String(log.channel || '').toUpperCase())}</td>
      <td class="sms-preview" title="${escapeHtml(log.message_body || '')}">${escapeHtml(preview)}${String(log.message_body || '').length > 90 ? '…' : ''}</td>
      <td>${statusBadge(log.status)}</td>
    </tr>`;
}

function renderMessages(container) {
  container.innerHTML = `
    <div class="parent-portal">
      <p class="muted">SMS and notification messages sent to you or your linked children.</p>
      <div id="messages-content"><p class="muted">Loading messages…</p></div>
    </div>`;
  loadMessagesView(container);
}

async function loadMessagesView(container) {
  const el = container.querySelector('#messages-content');
  if (!el) return;
  try {
    const data = await loadMessages();
    const logs = data?.logs || [];
    el.innerHTML = `
      <div class="academics-table-wrap">
        <table class="billing-table">
          <thead>
            <tr><th>Time</th><th>Event</th><th>Channel</th><th>Message</th><th>Status</th></tr>
          </thead>
          <tbody>
            ${logs.length
              ? logs.map(messageRow).join('')
              : '<tr><td colspan="5" class="empty-cell">No messages yet.</td></tr>'}
          </tbody>
        </table>
        ${data?.total > logs.length ? `<p class="muted table-note">Showing ${logs.length} of ${data.total} messages.</p>` : ''}
      </div>`;
  } catch (err) {
    el.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(errorMessage(err, 'Failed to load messages.'))}</div>`;
  }
}

/* ------------------------------------------------------------------ */
/* Entry point                                                         */
/* ------------------------------------------------------------------ */

function navigateTo(sectionId) {
  const btn = document.querySelector(`.nav-item[data-section="${sectionId}"]`);
  if (btn) btn.click();
}

function renderCurrent() {
  if (!state.section) return;
  const container = document.getElementById('parent-root');
  if (!container) return;
  if (state.section === 'dashboard') renderDashboard(container);
  else if (state.section === 'fees') renderFees(container);
  else if (state.section === 'attendance') renderAttendance(container);
  else if (state.section === 'reports') renderReports(container);
  else if (state.section === 'communication') renderMessages(container);
}

export async function renderParentPortal(sectionId) {
  const pageBody = document.getElementById('page-body');
  if (!pageBody) return;

  state.section = sectionId;
  pageBody.innerHTML = '<div id="parent-root"><p class="muted">Loading your portal…</p></div>';

  try {
    await loadMe();
  } catch (err) {
    document.getElementById('parent-root').innerHTML = `
      <div class="alert alert-error" role="alert">
        ${escapeHtml(errorMessage(err, 'Unable to load your profile.'))}
      </div>`;
    return;
  }

  if (!state.me?.children?.length) {
    document.getElementById('parent-root').innerHTML = `
      <div class="placeholder">
        <h3>No linked children</h3>
        <p>Your account is not linked to any student records yet. Please contact the school office to link your children's profiles.</p>
      </div>`;
    return;
  }

  renderCurrent();
}
