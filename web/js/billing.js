/**
 * Bursar Billing & Receipts view.
 *
 * Renders inside #page-body for the bursar money sections (fees, invoices,
 * ledger, payments). Loads tenant invoices with computed balances, student
 * admission numbers/names, records manual payments via POST /ledger/payment
 * (reference_id acts as the idempotency key), and downloads payment receipt
 * PDFs via authenticated blob fetches.
 */

import { api, apiBlob, ApiError } from './api.js';

const BILLING_ROLES = ['super_admin', 'director', 'headteacher', 'bursar'];
const BILLING_SECTIONS = new Set(['fees', 'invoices', 'ledger', 'payments']);

export function isBillingSection(sectionId, role) {
  return BILLING_SECTIONS.has(sectionId) && BILLING_ROLES.includes(role);
}

const formatUGX = new Intl.NumberFormat('en-UG', {
  style: 'currency',
  currency: 'UGX',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

function money(value) {
  const n = Number(value ?? 0);
  return Number.isFinite(n) ? formatUGX.format(n) : 'UGX 0.00';
}

function fmtDate(value) {
  if (!value) return '—';
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleDateString('en-GB');
}

function escapeHtml(str) {
  return String(str ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[c]));
}

function statusBadge(status) {
  const s = String(status || 'unknown').toLowerCase();
  const cls = ['paid', 'partial', 'pending', 'overdue', 'void', 'cancelled'].includes(s)
    ? s
    : 'unknown';
  return `<span class="badge-status ${cls}">${escapeHtml(status)}</span>`;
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

/* ------------------------------------------------------------------ */
/* Modal helper                                                        */
/* ------------------------------------------------------------------ */

function openModal(title, bodyHtml) {
  closeModal();
  const overlay = document.createElement('div');
  overlay.className = 'modal-overlay';
  overlay.innerHTML = `
    <div class="modal" role="dialog" aria-modal="true" aria-label="${escapeHtml(title)}">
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

/* ------------------------------------------------------------------ */
/* View state                                                          */
/* ------------------------------------------------------------------ */

let state = {
  invoices: [],      // InvoiceWithBalance rows enriched with student info
  studentsById: new Map(),
  query: '',
  loading: false,
};

async function loadStudents() {
  const data = await api.get('/students?limit=100');
  const list = data.students || data || [];
  state.studentsById = new Map(list.map((s) => [s.id, s]));
}

async function loadInvoices() {
  const list = await api.get('/invoices?limit=100');
  const rows = Array.isArray(list) ? list : [];
  // The list endpoint omits balances — fetch each invoice detail in parallel.
  const details = await Promise.all(
    rows.map((inv) =>
      api.get(`/invoices/${inv.id}`).catch(() => ({
        ...inv,
        paid_amount: 0,
        balance: inv.total_amount ?? 0,
      })),
    ),
  );
  state.invoices = details;
}

async function refresh() {
  state.loading = true;
  renderShell();
  try {
    await Promise.all([loadStudents(), loadInvoices()]);
  } catch (err) {
    state.invoices = [];
    state.loadError = errorMessage(err, 'Failed to load invoices.');
  } finally {
    state.loading = false;
    renderShell();
  }
}

function filteredInvoices() {
  const q = state.query.trim().toLowerCase();
  if (!q) return state.invoices;
  return state.invoices.filter((inv) => {
    const st = state.studentsById.get(inv.student_id);
    const hay = [
      inv.invoice_number,
      st?.admission_number,
      st?.first_name,
      st?.last_name,
      st?.class_name,
    ]
      .filter(Boolean)
      .join(' ')
      .toLowerCase();
    return hay.includes(q);
  });
}

/* ------------------------------------------------------------------ */
/* Rendering                                                           */
/* ------------------------------------------------------------------ */

function renderShell() {
  const root = document.getElementById('billing-root');
  if (!root) return;

  const rows = filteredInvoices();
  const totals = rows.reduce(
    (acc, inv) => {
      acc.billed += Number(inv.total_amount ?? 0);
      acc.paid += Number(inv.paid_amount ?? 0);
      acc.balance += Number(inv.balance ?? 0);
      return acc;
    },
    { billed: 0, paid: 0, balance: 0 },
  );

  root.innerHTML = `
    <div class="billing">
      <div class="billing-toolbar">
        <div class="billing-search">
          <input
            type="search"
            id="billing-search-input"
            placeholder="Search by admission no (e.g. STU2026001) or invoice no (e.g. INV-000001)"
            aria-label="Search invoices"
            value="${escapeHtml(state.query)}"
          >
        </div>
        <button type="button" id="billing-refresh" class="btn btn-secondary btn-sm" ${state.loading ? 'disabled' : ''}>
          ${state.loading ? 'Loading…' : 'Refresh'}
        </button>
      </div>

      <div class="billing-summary">
        <div class="summary-card"><span class="summary-label">Total Billed</span><span class="summary-value">${money(totals.billed)}</span></div>
        <div class="summary-card"><span class="summary-label">Collected</span><span class="summary-value">${money(totals.paid)}</span></div>
        <div class="summary-card"><span class="summary-label">Outstanding</span><span class="summary-value">${money(totals.balance)}</span></div>
        <div class="summary-card"><span class="summary-label">Invoices</span><span class="summary-value">${rows.length}</span></div>
      </div>

      ${state.loadError ? `<div class="alert alert-error" role="alert">${escapeHtml(state.loadError)}</div>` : ''}

      <div class="billing-table-wrap">
        <table class="billing-table">
          <thead>
            <tr>
              <th>Invoice</th>
              <th>Student</th>
              <th>Class</th>
              <th class="num">Total</th>
              <th class="num">Paid</th>
              <th class="num">Balance</th>
              <th>Status</th>
              <th>Due Date</th>
              <th class="actions-col">Actions</th>
            </tr>
          </thead>
          <tbody>
            ${rows.length ? rows.map(invoiceRow).join('') : `
              <tr><td colspan="9" class="empty-cell">${state.loading ? 'Loading invoices…' : 'No invoices found.'}</td></tr>`}
          </tbody>
        </table>
      </div>
    </div>`;

  const searchInput = document.getElementById('billing-search-input');
  if (searchInput) {
    searchInput.addEventListener('input', (e) => {
      state.query = e.target.value;
      renderTableBody();
    });
  }
  const refreshBtn = document.getElementById('billing-refresh');
  if (refreshBtn) refreshBtn.addEventListener('click', refresh);

  root.querySelectorAll('[data-action="pay"]').forEach((btn) =>
    btn.addEventListener('click', () => openPaymentModal(btn.dataset.invoiceId)),
  );
  root.querySelectorAll('[data-action="receipts"]').forEach((btn) =>
    btn.addEventListener('click', () => openReceiptsModal(btn.dataset.invoiceId)),
  );
}

function renderTableBody() {
  const tbody = document.querySelector('.billing-table tbody');
  if (!tbody) return;
  const rows = filteredInvoices();
  tbody.innerHTML = rows.length
    ? rows.map(invoiceRow).join('')
    : '<tr><td colspan="9" class="empty-cell">No invoices found.</td></tr>';
  document.querySelectorAll('[data-action="pay"]').forEach((btn) =>
    btn.addEventListener('click', () => openPaymentModal(btn.dataset.invoiceId)),
  );
  document.querySelectorAll('[data-action="receipts"]').forEach((btn) =>
    btn.addEventListener('click', () => openReceiptsModal(btn.dataset.invoiceId)),
  );
}

function invoiceRow(inv) {
  const st = state.studentsById.get(inv.student_id);
  const studentName = st
    ? `${st.first_name} ${st.last_name}`.trim()
    : `Student ${String(inv.student_id).slice(0, 8)}`;
  const admission = st?.admission_number || '—';
  const cls = st?.class_name || '—';
  const balance = Number(inv.balance ?? 0);
  return `
    <tr data-invoice-id="${escapeHtml(inv.id)}">
      <td><code>${escapeHtml(inv.invoice_number || inv.id)}</code></td>
      <td>
        <div class="student-cell">
          <span class="student-name">${escapeHtml(studentName)}</span>
          <span class="student-adm">${escapeHtml(admission)}</span>
        </div>
      </td>
      <td>${escapeHtml(cls)}</td>
      <td class="num">${money(inv.total_amount)}</td>
      <td class="num">${money(inv.paid_amount)}</td>
      <td class="num ${balance > 0 ? 'amount-due' : 'amount-clear'}">${money(inv.balance)}</td>
      <td>${statusBadge(inv.status)}</td>
      <td>${fmtDate(inv.due_date)}</td>
      <td class="actions-col">
        <button type="button" class="btn btn-primary btn-sm" data-action="pay" data-invoice-id="${escapeHtml(inv.id)}">Record Payment</button>
        <button type="button" class="btn btn-secondary btn-sm" data-action="receipts" data-invoice-id="${escapeHtml(inv.id)}">Receipts</button>
      </td>
    </tr>`;
}

/* ------------------------------------------------------------------ */
/* Payment recording                                                   */
/* ------------------------------------------------------------------ */

function openPaymentModal(invoiceId) {
  const inv = state.invoices.find((i) => i.id === invoiceId);
  if (!inv) return;
  const st = state.studentsById.get(inv.student_id);
  const balance = Number(inv.balance ?? 0);

  const overlay = openModal('Record Payment', `
    <form id="payment-form" class="billing-form">
      <dl class="invoice-summary">
        <div><dt>Invoice</dt><dd><code>${escapeHtml(inv.invoice_number || inv.id)}</code></dd></div>
        <div><dt>Student</dt><dd>${escapeHtml(st ? `${st.first_name} ${st.last_name}` : inv.student_id)}</dd></div>
        <div><dt>Admission No.</dt><dd>${escapeHtml(st?.admission_number || '—')}</dd></div>
        <div><dt>Balance Due</dt><dd class="amount-due">${money(inv.balance)}</dd></div>
      </dl>

      <div class="form-group">
        <label for="pay-amount">Amount (UGX)</label>
        <input type="number" id="pay-amount" min="0.01" step="0.01" required
               value="${balance > 0 ? balance.toFixed(2) : ''}" placeholder="0.00">
      </div>

      <div class="form-group">
        <label for="pay-reference">Reference / Idempotency Key</label>
        <input type="text" id="pay-reference" required maxlength="100"
               value="${escapeHtml(generateReference())}" placeholder="e.g. PAY-20261203-AB12">
        <span class="hint">Unique per payment — prevents duplicate entries on retry.</span>
      </div>

      <div class="form-group">
        <label for="pay-channel">Payment Channel</label>
        <select id="pay-channel">
          <option value="Cash">Cash</option>
          <option value="Bank Transfer">Bank Transfer</option>
          <option value="Mobile Money">Mobile Money</option>
          <option value="Card">Card</option>
          <option value="Other">Other</option>
        </select>
      </div>

      <div class="form-group">
        <label for="pay-description">Notes (optional)</label>
        <input type="text" id="pay-description" maxlength="500" placeholder="e.g. Term 1 fees">
      </div>

      <div id="payment-error" class="alert alert-error" role="alert" hidden></div>

      <div class="modal-actions">
        <button type="button" class="btn btn-secondary" id="pay-cancel">Cancel</button>
        <button type="submit" class="btn btn-primary" id="pay-submit">Record Payment</button>
      </div>
    </form>`);

  overlay.querySelector('#pay-cancel').addEventListener('click', closeModal);

  overlay.querySelector('#payment-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const errorEl = overlay.querySelector('#payment-error');
    const submitBtn = overlay.querySelector('#pay-submit');
    errorEl.hidden = true;

    const amount = Number(overlay.querySelector('#pay-amount').value);
    const reference = overlay.querySelector('#pay-reference').value.trim();
    const channel = overlay.querySelector('#pay-channel').value;
    const notes = overlay.querySelector('#pay-description').value.trim();

    if (!Number.isFinite(amount) || amount <= 0) {
      errorEl.textContent = 'Enter a valid amount greater than zero.';
      errorEl.hidden = false;
      return;
    }
    if (!reference) {
      errorEl.textContent = 'A reference / idempotency key is required.';
      errorEl.hidden = false;
      return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = 'Recording…';
    try {
      await api.post('/ledger/payment', {
        student_id: inv.student_id,
        invoice_id: inv.id,
        entry_type: 'credit',
        amount,
        source: 'payment',
        reference_id: reference,
        description: [channel, notes].filter(Boolean).join(' — ') || 'Payment received',
      });
      closeModal();
      showToast(`Payment of ${money(amount)} recorded.`, 'success');
      await refresh();
    } catch (err) {
      errorEl.textContent = errorMessage(err, 'Failed to record payment.');
      errorEl.hidden = false;
      submitBtn.disabled = false;
      submitBtn.textContent = 'Record Payment';
    }
  });
}

function generateReference() {
  const d = new Date();
  const stamp = `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, '0')}${String(d.getDate()).padStart(2, '0')}`;
  const rand = Math.random().toString(36).slice(2, 6).toUpperCase();
  return `PAY-${stamp}-${rand}`;
}

/* ------------------------------------------------------------------ */
/* Receipts                                                            */
/* ------------------------------------------------------------------ */

async function openReceiptsModal(invoiceId) {
  const inv = state.invoices.find((i) => i.id === invoiceId);
  const st = inv ? state.studentsById.get(inv.student_id) : null;

  const overlay = openModal('Payment Receipts', `
    <div class="receipt-list" id="receipt-list">
      <p class="muted">Loading receipts…</p>
    </div>`);

  const listEl = overlay.querySelector('#receipt-list');
  try {
    const entries = await api.get(`/ledger/invoice/${invoiceId}`);
    const payments = (Array.isArray(entries) ? entries : []).filter(
      (e) => e.source === 'payment',
    );

    if (!payments.length) {
      listEl.innerHTML = '<p class="muted">No payments recorded against this invoice yet.</p>';
      return;
    }

    listEl.innerHTML = `
      <p class="muted receipt-context">
        ${escapeHtml(inv?.invoice_number || 'Invoice')} —
        ${escapeHtml(st ? `${st.first_name} ${st.last_name} (${st.admission_number})` : '')}
      </p>
      <ul class="receipt-items">
        ${payments
          .map(
            (p) => `
          <li class="receipt-item">
            <div class="receipt-info">
              <span class="receipt-amount">${money(p.amount)}</span>
              <span class="receipt-meta">
                ${escapeHtml(p.reference_id)} · ${fmtDate(p.created_at)}
                ${p.description ? ` · ${escapeHtml(p.description)}` : ''}
              </span>
            </div>
            <button type="button" class="btn btn-secondary btn-sm" data-entry-id="${escapeHtml(p.id)}">PDF</button>
          </li>`,
          )
          .join('')}
      </ul>`;

    listEl.querySelectorAll('[data-entry-id]').forEach((btn) =>
      btn.addEventListener('click', async () => {
        btn.disabled = true;
        btn.textContent = '…';
        try {
          await downloadReceipt(btn.dataset.entryId);
        } catch (err) {
          showToast(errorMessage(err, 'Failed to download receipt.'), 'error');
        } finally {
          btn.disabled = false;
          btn.textContent = 'PDF';
        }
      }),
    );
  } catch (err) {
    listEl.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(errorMessage(err, 'Failed to load receipts.'))}</div>`;
  }
}

async function downloadReceipt(entryId) {
  const blob = await apiBlob(`/ledger/entries/${entryId}/pdf`);
  const url = URL.createObjectURL(blob);
  const win = window.open(url, '_blank');
  // Revoke after the new tab has had time to load the blob.
  setTimeout(() => URL.revokeObjectURL(url), 60000);
  if (!win) {
    // Popup blocked — offer a direct download instead.
    const a = document.createElement('a');
    a.href = url;
    a.download = `receipt-${entryId}.pdf`;
    a.click();
  }
}

/* ------------------------------------------------------------------ */
/* Entry point                                                         */
/* ------------------------------------------------------------------ */

export function renderBilling() {
  const pageBody = document.getElementById('page-body');
  if (!pageBody) return;
  state.query = '';
  pageBody.innerHTML = '<div id="billing-root"><p class="muted">Loading billing…</p></div>';
  renderShell();
  refresh();
}
