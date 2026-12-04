/**
 * Students, Guardians & Attendance module.
 *
 * Rendered inside #page-body for:
 *   - 'students'  -> searchable student directory + detail modal
 *                   (admit student / link guardian for headteacher+)
 *   - 'attendance'-> daily class attendance register with bulk save
 *   - 'classes'   -> class overview cards
 *
 * Conventions mirror billing.js / academics.js: api.js for requests,
 * escapeHtml for all dynamic text, toast + modal helpers.
 */

import { api, ApiError } from './api.js';
import { getRole } from './auth.js';
import { enqueueSyncMutation, isOfflineFailure } from './director_sms.js';

const DIRECTORY_ROLES = ['super_admin', 'director', 'headteacher', 'teacher'];
const MANAGE_ROLES = ['super_admin', 'director', 'headteacher'];
const DIRECTORY_SECTIONS = new Set(['students', 'classes', 'attendance']);

export function isStudentsSection(sectionId, role) {
  return DIRECTORY_SECTIONS.has(sectionId) && DIRECTORY_ROLES.includes(role);
}

function canManage() {
  return MANAGE_ROLES.includes(getRole());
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

function fmtDate(value) {
  if (!value) return '—';
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleDateString('en-GB');
}

function fmtMoney(value) {
  const n = Number(value ?? 0);
  return Number.isFinite(n)
    ? `UGX ${n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
    : 'UGX 0.00';
}

function statusBadge(status) {
  const s = String(status || 'unknown').toLowerCase();
  const cls = ['active', 'graduated', 'transferred', 'suspended', 'present', 'absent', 'late', 'excused']
    .includes(s)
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

function studentName(s) {
  if (!s) return '—';
  return [s.first_name, s.other_names, s.last_name].filter(Boolean).join(' ');
}

/* ------------------------------------------------------------------ */
/* Shared metadata                                                     */
/* ------------------------------------------------------------------ */

const metaCache = { classes: null, terms: null, loaded: false };

async function loadMeta() {
  if (metaCache.loaded) return;
  const [classesRes, termsRes, yearsRes] = await Promise.allSettled([
    api.get('/classes?limit=100'),
    api.get('/terms?limit=100'),
    api.get('/academic-years?limit=100'),
  ]);

  const classes = new Map();
  if (classesRes.status === 'fulfilled') {
    for (const c of classesRes.value || []) {
      classes.set(c.id, {
        id: c.id,
        name: c.stream && !`${c.name}`.includes(c.stream)
          ? `${c.name} ${c.stream}`
          : c.name,
        raw: c,
      });
    }
  }

  const years = new Map();
  if (yearsRes.status === 'fulfilled') {
    for (const y of yearsRes.value || []) years.set(y.id, y.name);
  }

  const terms = [];
  if (termsRes.status === 'fulfilled') {
    for (const t of termsRes.value || []) {
      const yearName = years.get(t.academic_year_id);
      terms.push({
        id: t.id,
        name: yearName ? `${t.name} (${yearName})` : t.name,
        academic_year_id: t.academic_year_id,
      });
    }
  }

  metaCache.classes = classes;
  metaCache.terms = terms;
  metaCache.loaded = true;
}

function sortedClasses() {
  return [...(metaCache.classes?.values() || [])].sort((a, b) => a.name.localeCompare(b.name));
}

function termName(termId) {
  return (metaCache.terms || []).find((t) => t.id === termId)?.name || null;
}

/* ------------------------------------------------------------------ */
/* Students directory                                                  */
/* ------------------------------------------------------------------ */

const dirState = {
  search: '',
  classId: '',
  status: '',
  students: [],
  total: 0,
  loading: false,
  loadError: '',
};

function directoryShellHtml() {
  const classes = sortedClasses();
  return `
    <div class="students-directory">
      <div class="academics-toolbar">
        <div class="academics-filters">
          <div class="filter-field filter-search">
            <label for="stu-search">Search</label>
            <input type="search" id="stu-search" class="academics-select" placeholder="Name or admission no. (e.g. STU2026001)" value="${escapeHtml(dirState.search)}">
          </div>
          <div class="filter-field">
            <label for="stu-class">Class</label>
            <select id="stu-class" class="academics-select">
              <option value="">All classes</option>
              ${classes.map((c) => `<option value="${escapeHtml(c.id)}" ${c.id === dirState.classId ? 'selected' : ''}>${escapeHtml(c.name)}</option>`).join('')}
            </select>
          </div>
          <div class="filter-field">
            <label for="stu-status">Status</label>
            <select id="stu-status" class="academics-select">
              <option value="">All statuses</option>
              ${['active', 'graduated', 'transferred', 'suspended'].map((s) => `<option value="${s}" ${s === dirState.status ? 'selected' : ''}>${s[0].toUpperCase() + s.slice(1)}</option>`).join('')}
            </select>
          </div>
        </div>
        <div class="academics-actions">
          ${canManage() ? '<button type="button" id="stu-admit" class="btn btn-primary">Admit Student</button>' : ''}
          <button type="button" id="stu-refresh" class="btn btn-secondary btn-sm">Refresh</button>
        </div>
      </div>

      ${dirState.loadError ? `<div class="alert alert-error" role="alert">${escapeHtml(dirState.loadError)}</div>` : ''}
      <div id="stu-table-wrap"></div>
    </div>`;
}

function studentRow(s) {
  const cls = metaCache.classes.get(s.class_id);
  return `
    <tr>
      <td><code>${escapeHtml(s.admission_number)}</code></td>
      <td>
        <div class="student-cell">
          <span class="student-name">${escapeHtml(studentName(s))}</span>
          ${s.other_names ? `<span class="student-adm">${escapeHtml(s.other_names)}</span>` : ''}
        </div>
      </td>
      <td>${escapeHtml(cls?.name || s.class_name || '—')}</td>
      <td>${escapeHtml(s.gender || '—')}</td>
      <td>${statusBadge(s.status)}</td>
      <td class="actions-col">
        <button type="button" class="btn btn-secondary btn-sm" data-action="view" data-student-id="${escapeHtml(s.id)}">View</button>
      </td>
    </tr>`;
}

function renderDirectoryTable() {
  const wrap = document.getElementById('stu-table-wrap');
  if (!wrap) return;
  const rows = dirState.students;
  wrap.innerHTML = `
    <div class="academics-table-wrap">
      <table class="billing-table">
        <thead>
          <tr>
            <th>Admission No.</th>
            <th>Student</th>
            <th>Class</th>
            <th>Gender</th>
            <th>Status</th>
            <th class="actions-col">Actions</th>
          </tr>
        </thead>
        <tbody>
          ${rows.length
            ? rows.map(studentRow).join('')
            : `<tr><td colspan="6" class="empty-cell">${dirState.loading ? 'Loading students…' : 'No students match the selected filters.'}</td></tr>`}
        </tbody>
      </table>
      ${dirState.total > rows.length ? `<p class="muted table-note">Showing ${rows.length} of ${dirState.total} students — refine filters to narrow results.</p>` : ''}
    </div>`;

  wrap.querySelectorAll('[data-action="view"]').forEach((btn) =>
    btn.addEventListener('click', () => {
      const s = dirState.students.find((x) => x.id === btn.dataset.studentId);
      if (s) openStudentModal(s);
    }),
  );
}

async function loadDirectory() {
  dirState.loading = true;
  dirState.loadError = '';
  renderDirectoryTable();
  const params = new URLSearchParams({ limit: '100' });
  if (dirState.search.trim()) params.set('search', dirState.search.trim());
  if (dirState.classId) params.set('class_id', dirState.classId);
  if (dirState.status) params.set('status', dirState.status);
  try {
    const data = await api.get(`/students?${params.toString()}`);
    dirState.students = data.students || [];
    dirState.total = data.total ?? dirState.students.length;
  } catch (err) {
    dirState.loadError = errorMessage(err, 'Failed to load students.');
    dirState.students = [];
    dirState.total = 0;
  } finally {
    dirState.loading = false;
    renderDirectoryTable();
  }
}

function renderDirectory(container) {
  container.innerHTML = directoryShellHtml();

  const searchInput = container.querySelector('#stu-search');
  const classSel = container.querySelector('#stu-class');
  const statusSel = container.querySelector('#stu-status');
  const refreshBtn = container.querySelector('#stu-refresh');
  const admitBtn = container.querySelector('#stu-admit');

  let searchTimer = null;
  searchInput.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      dirState.search = searchInput.value;
      loadDirectory();
    }, 350);
  });
  classSel.addEventListener('change', () => {
    dirState.classId = classSel.value;
    loadDirectory();
  });
  statusSel.addEventListener('change', () => {
    dirState.status = statusSel.value;
    loadDirectory();
  });
  refreshBtn.addEventListener('click', loadDirectory);
  if (admitBtn) admitBtn.addEventListener('click', openAdmitModal);

  renderDirectoryTable();
  loadDirectory();
}

/* ------------------------------------------------------------------ */
/* Student detail modal                                                 */
/* ------------------------------------------------------------------ */

async function openStudentModal(student) {
  const cls = metaCache.classes.get(student.class_id);
  const overlay = openModal(studentName(student), `
    <div class="student-detail" id="student-detail-body">
      <dl class="invoice-summary student-summary">
        <div><dt>Admission No.</dt><dd><code>${escapeHtml(student.admission_number)}</code></dd></div>
        <div><dt>Class</dt><dd>${escapeHtml(cls?.name || student.class_name || '—')}</dd></div>
        <div><dt>Gender</dt><dd>${escapeHtml(student.gender || '—')}</dd></div>
        <div><dt>Date of Birth</dt><dd>${fmtDate(student.date_of_birth)}</dd></div>
        <div><dt>Boarding</dt><dd>${escapeHtml(student.boarding_status || '—')}</dd></div>
        <div><dt>Status</dt><dd>${statusBadge(student.status)}</dd></div>
      </dl>
      <div class="detail-section">
        <h4>Guardians</h4>
        <div id="sd-guardians"><p class="muted">Loading…</p></div>
      </div>
      <div class="detail-section">
        <h4>Fees</h4>
        <div id="sd-fees"><p class="muted">Loading…</p></div>
      </div>
      <div class="detail-section">
        <h4>Academics</h4>
        <div id="sd-academics"><p class="muted">Loading…</p></div>
      </div>
    </div>`, true);

  const body = overlay.querySelector('#student-detail-body');

  // Guardians
  const guardiansEl = body.querySelector('#sd-guardians');
  try {
    const links = await api.get(`/guardians/student/${student.id}`);
    if (!links.length) {
      guardiansEl.innerHTML = '<p class="muted">No guardians linked yet.</p>';
    } else {
      guardiansEl.innerHTML = `
        <ul class="guardian-list">
          ${links
            .map((l) => {
              const g = l.guardian;
              return `
              <li class="guardian-item">
                <div class="guardian-info">
                  <span class="student-name">${escapeHtml(g?.full_name || 'Guardian')}</span>
                  <span class="student-adm">
                    ${escapeHtml(g?.phone_number || '—')} · ${escapeHtml(g?.relationship_type || '—')}
                    ${g?.email ? ` · ${escapeHtml(g.email)}` : ''}
                  </span>
                </div>
                <div class="guardian-tags">
                  ${l.is_primary_contact ? '<span class="badge-status generated">primary</span>' : ''}
                  ${canManage() ? `<button type="button" class="btn btn-secondary btn-sm" data-unlink="${escapeHtml(l.guardian_id)}">Unlink</button>` : ''}
                </div>
              </li>`;
            })
            .join('')}
        </ul>`;
      guardiansEl.querySelectorAll('[data-unlink]').forEach((btn) =>
        btn.addEventListener('click', async () => {
          btn.disabled = true;
          try {
            await api.delete(`/guardians/link/${student.id}/${btn.dataset.unlink}`);
            showToast('Guardian unlinked.', 'success');
            openStudentModal(student); // refresh modal content
          } catch (err) {
            showToast(errorMessage(err, 'Failed to unlink guardian.'), 'error');
            btn.disabled = false;
          }
        }),
      );
    }
  } catch (err) {
    guardiansEl.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(errorMessage(err, 'Failed to load guardians.'))}</div>`;
  }

  if (canManage()) {
    const linkBtn = document.createElement('button');
    linkBtn.type = 'button';
    linkBtn.className = 'btn btn-secondary btn-sm';
    linkBtn.textContent = '+ Link Guardian';
    linkBtn.addEventListener('click', () => openLinkGuardianModal(student));
    guardiansEl.after(linkBtn);
  }

  // Fees quick summary
  const feesEl = body.querySelector('#sd-fees');
  try {
    const invoices = await api.get(`/invoices?student_id=${student.id}&limit=20`);
    const list = Array.isArray(invoices) ? invoices : [];
    if (!list.length) {
      feesEl.innerHTML = '<p class="muted">No invoices.</p>';
    } else {
      const details = await Promise.all(
        list.map((inv) =>
          api.get(`/invoices/${inv.id}`).catch(() => ({
            ...inv,
            paid_amount: 0,
            balance: inv.total_amount ?? 0,
          })),
        ),
      );
      const totals = details.reduce(
        (acc, inv) => {
          acc.billed += Number(inv.total_amount ?? 0);
          acc.paid += Number(inv.paid_amount ?? 0);
          acc.balance += Number(inv.balance ?? 0);
          return acc;
        },
        { billed: 0, paid: 0, balance: 0 },
      );
      feesEl.innerHTML = `
        <div class="billing-summary compact-summary">
          <div class="summary-card"><span class="summary-label">Billed</span><span class="summary-value">${fmtMoney(totals.billed)}</span></div>
          <div class="summary-card"><span class="summary-label">Paid</span><span class="summary-value">${fmtMoney(totals.paid)}</span></div>
          <div class="summary-card"><span class="summary-label">Balance</span><span class="summary-value ${totals.balance > 0 ? 'amount-due' : 'amount-clear'}">${fmtMoney(totals.balance)}</span></div>
        </div>
        <ul class="receipt-items">
          ${details
            .slice(0, 5)
            .map(
              (inv) => `
            <li class="receipt-item">
              <div class="receipt-info">
                <span class="receipt-amount">${fmtMoney(inv.total_amount)}</span>
                <span class="receipt-meta">
                  ${escapeHtml(inv.invoice_number || inv.id)} · due ${fmtDate(inv.due_date)} · ${escapeHtml(inv.status)}
                </span>
              </div>
              <span class="badge-status ${inv.status === 'paid' ? 'paid' : 'pending'}">${escapeHtml(inv.status)}</span>
            </li>`,
            )
            .join('')}
        </ul>`;
    }
  } catch (err) {
    feesEl.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(errorMessage(err, 'Failed to load fee summary.'))}</div>`;
  }

  // Academics quick summary (latest report cards)
  const acadEl = body.querySelector('#sd-academics');
  try {
    const data = await api.get(`/report-cards?student_id=${student.id}&limit=10`);
    const cards = (data.report_cards || []).sort((a, b) =>
      String(b.generated_at || b.created_at).localeCompare(String(a.generated_at || a.created_at)),
    );
    if (!cards.length) {
      acadEl.innerHTML = '<p class="muted">No report cards yet.</p>';
    } else {
      acadEl.innerHTML = `
        <ul class="receipt-items">
          ${cards
            .slice(0, 5)
            .map((rc) => {
              const tName = termName(rc.term_id);
              return `
              <li class="receipt-item">
                <div class="receipt-info">
                  <span class="receipt-amount">
                    ${rc.mean_grade ? escapeHtml(rc.mean_grade) : '—'}
                    ${rc.mean_points != null ? `<span class="receipt-meta">· ${Number(rc.mean_points).toFixed(2)} pts</span>` : ''}
                  </span>
                  <span class="receipt-meta">
                    ${escapeHtml(tName || 'Term')} · rank ${rc.class_rank ?? '—'} · ${fmtDate(rc.generated_at || rc.created_at)}
                  </span>
                </div>
                ${statusBadge(rc.status)}
              </li>`;
            })
            .join('')}
        </ul>`;
    }
  } catch (err) {
    acadEl.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(errorMessage(err, 'Failed to load academic summary.'))}</div>`;
  }
}

/* ------------------------------------------------------------------ */
/* Admit student                                                       */
/* ------------------------------------------------------------------ */

function openAdmitModal() {
  const classes = sortedClasses();
  const overlay = openModal('Admit Student', `
    <form id="admit-form" class="billing-form">
      <div class="form-row">
        <div class="form-group">
          <label for="adm-number">Admission Number *</label>
          <input type="text" id="adm-number" required maxlength="50" placeholder="e.g. STU2026009">
        </div>
        <div class="form-group">
          <label for="adm-class">Class</label>
          <select id="adm-class">
            <option value="">— Unassigned —</option>
            ${classes.map((c) => `<option value="${escapeHtml(c.id)}">${escapeHtml(c.name)}</option>`).join('')}
          </select>
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label for="adm-first">First Name *</label>
          <input type="text" id="adm-first" required maxlength="100">
        </div>
        <div class="form-group">
          <label for="adm-middle">Other Names</label>
          <input type="text" id="adm-middle" maxlength="200">
        </div>
        <div class="form-group">
          <label for="adm-last">Last Name *</label>
          <input type="text" id="adm-last" required maxlength="100">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label for="adm-gender">Gender *</label>
          <select id="adm-gender" required>
            <option value="male">Male</option>
            <option value="female">Female</option>
            <option value="other">Other</option>
          </select>
        </div>
        <div class="form-group">
          <label for="adm-dob">Date of Birth *</label>
          <input type="date" id="adm-dob" required>
        </div>
        <div class="form-group">
          <label for="adm-boarding">Boarding Status *</label>
          <select id="adm-boarding" required>
            <option value="day">Day</option>
            <option value="boarding">Boarding</option>
          </select>
        </div>
      </div>
      <div id="admit-error" class="alert alert-error" role="alert" hidden></div>
      <div class="modal-actions">
        <button type="button" class="btn btn-secondary" id="adm-cancel">Cancel</button>
        <button type="submit" class="btn btn-primary" id="adm-submit">Admit Student</button>
      </div>
    </form>`);

  overlay.querySelector('#adm-cancel').addEventListener('click', closeModal);

  overlay.querySelector('#admit-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const errorEl = overlay.querySelector('#admit-error');
    const submitBtn = overlay.querySelector('#adm-submit');
    errorEl.hidden = true;

    const payload = {
      admission_number: overlay.querySelector('#adm-number').value.trim(),
      first_name: overlay.querySelector('#adm-first').value.trim(),
      last_name: overlay.querySelector('#adm-last').value.trim(),
      other_names: overlay.querySelector('#adm-middle').value.trim() || null,
      gender: overlay.querySelector('#adm-gender').value,
      date_of_birth: overlay.querySelector('#adm-dob').value,
      boarding_status: overlay.querySelector('#adm-boarding').value,
      class_id: overlay.querySelector('#adm-class').value || null,
      status: 'active',
    };

    if (!payload.admission_number || !payload.first_name || !payload.last_name || !payload.date_of_birth) {
      errorEl.textContent = 'Please fill in all required fields.';
      errorEl.hidden = false;
      return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = 'Admitting…';
    try {
      await api.post('/students', payload);
      closeModal();
      showToast(`Student ${payload.admission_number} admitted.`, 'success');
      loadDirectory();
    } catch (err) {
      errorEl.textContent = errorMessage(err, 'Failed to admit student.');
      errorEl.hidden = false;
      submitBtn.disabled = false;
      submitBtn.textContent = 'Admit Student';
    }
  });
}

/* ------------------------------------------------------------------ */
/* Link guardian                                                       */
/* ------------------------------------------------------------------ */

async function openLinkGuardianModal(student) {
  let guardians = [];
  try {
    guardians = await api.get('/guardians?limit=100');
  } catch (err) {
    showToast(errorMessage(err, 'Failed to load guardians.'), 'error');
    return;
  }

  const overlay = openModal(`Link Guardian — ${studentName(student)}`, `
    <form id="link-form" class="billing-form">
      <div class="form-group">
        <label for="lg-mode">Guardian</label>
        <select id="lg-mode">
          <option value="existing">Select existing guardian</option>
          <option value="new">Create new guardian</option>
        </select>
      </div>

      <div id="lg-existing">
        <div class="form-group">
          <label for="lg-guardian">Guardian *</label>
          <select id="lg-guardian" ${guardians.length ? '' : 'disabled'}>
            ${guardians.length
              ? guardians.map((g) => `<option value="${escapeHtml(g.id)}">${escapeHtml(g.full_name)} — ${escapeHtml(g.phone_number)} (${escapeHtml(g.relationship_type)})</option>`).join('')
              : '<option value="">No guardians found — create a new one</option>'}
          </select>
        </div>
      </div>

      <div id="lg-new" hidden>
        <div class="form-row">
          <div class="form-group">
            <label for="lg-fullname">Full Name *</label>
            <input type="text" id="lg-fullname" maxlength="255">
          </div>
          <div class="form-group">
            <label for="lg-phone">Phone Number *</label>
            <input type="tel" id="lg-phone" maxlength="30" placeholder="e.g. +2567XXXXXXXX">
          </div>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label for="lg-relation">Relationship *</label>
            <input type="text" id="lg-relation" maxlength="100" placeholder="e.g. Mother, Father, Uncle">
          </div>
          <div class="form-group">
            <label for="lg-email">Email</label>
            <input type="email" id="lg-email" maxlength="255">
          </div>
        </div>
      </div>

      <div class="form-group checkbox-group">
        <label>
          <input type="checkbox" id="lg-primary">
          Primary contact for this student
        </label>
      </div>

      <div id="link-error" class="alert alert-error" role="alert" hidden></div>
      <div class="modal-actions">
        <button type="button" class="btn btn-secondary" id="lg-cancel">Cancel</button>
        <button type="submit" class="btn btn-primary" id="lg-submit">Link Guardian</button>
      </div>
    </form>`);

  const modeSel = overlay.querySelector('#lg-mode');
  const existingEl = overlay.querySelector('#lg-existing');
  const newEl = overlay.querySelector('#lg-new');
  modeSel.addEventListener('change', () => {
    const isNew = modeSel.value === 'new';
    existingEl.hidden = isNew;
    newEl.hidden = !isNew;
  });
  overlay.querySelector('#lg-cancel').addEventListener('click', closeModal);

  overlay.querySelector('#link-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const errorEl = overlay.querySelector('#link-error');
    const submitBtn = overlay.querySelector('#lg-submit');
    errorEl.hidden = true;

    const isPrimary = overlay.querySelector('#lg-primary').checked;
    let guardianId = null;

    submitBtn.disabled = true;
    submitBtn.textContent = 'Linking…';
    try {
      if (modeSel.value === 'new') {
        const fullName = overlay.querySelector('#lg-fullname').value.trim();
        const phone = overlay.querySelector('#lg-phone').value.trim();
        const relation = overlay.querySelector('#lg-relation').value.trim();
        const email = overlay.querySelector('#lg-email').value.trim();
        if (!fullName || !phone || !relation) {
          errorEl.textContent = 'Full name, phone number and relationship are required.';
          errorEl.hidden = false;
          submitBtn.disabled = false;
          submitBtn.textContent = 'Link Guardian';
          return;
        }
        const created = await api.post('/guardians', {
          full_name: fullName,
          phone_number: phone,
          relationship_type: relation,
          email: email || null,
        });
        guardianId = created.id;
      } else {
        guardianId = overlay.querySelector('#lg-guardian').value;
        if (!guardianId) {
          errorEl.textContent = 'Select a guardian or switch to "Create new guardian".';
          errorEl.hidden = false;
          submitBtn.disabled = false;
          submitBtn.textContent = 'Link Guardian';
          return;
        }
      }

      await api.post('/guardians/link', {
        student_id: student.id,
        guardian_id: guardianId,
        is_primary_contact: isPrimary,
      });
      closeModal();
      showToast('Guardian linked.', 'success');
      openStudentModal(student);
    } catch (err) {
      errorEl.textContent = errorMessage(err, 'Failed to link guardian.');
      errorEl.hidden = false;
      submitBtn.disabled = false;
      submitBtn.textContent = 'Link Guardian';
    }
  });
}

/* ------------------------------------------------------------------ */
/* Attendance register                                                 */
/* ------------------------------------------------------------------ */

const ATT_STATUSES = ['present', 'absent', 'late', 'excused'];

const attState = {
  classId: '',
  date: (() => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  })(),
  students: [],
  records: new Map(), // student_id -> { id, status }
  loading: false,
  saving: false,
  loadError: '',
};

function attendanceShellHtml() {
  const classes = sortedClasses();
  return `
    <div class="students-directory">
      <div class="academics-toolbar">
        <div class="academics-filters">
          <div class="filter-field">
            <label for="att-class">Class</label>
            <select id="att-class" class="academics-select">
              <option value="">Select a class…</option>
              ${classes.map((c) => `<option value="${escapeHtml(c.id)}" ${c.id === attState.classId ? 'selected' : ''}>${escapeHtml(c.name)}</option>`).join('')}
            </select>
          </div>
          <div class="filter-field">
            <label for="att-date">Date</label>
            <input type="date" id="att-date" class="academics-select" value="${escapeHtml(attState.date)}">
          </div>
        </div>
        <div class="academics-actions">
          <button type="button" id="att-all-present" class="btn btn-secondary btn-sm">Mark all present</button>
          <button type="button" id="att-save" class="btn btn-primary" disabled>Save Attendance</button>
        </div>
      </div>

      <div id="att-summary" class="att-summary"></div>
      ${attState.loadError ? `<div class="alert alert-error" role="alert">${escapeHtml(attState.loadError)}</div>` : ''}
      <div id="att-table-wrap"></div>
    </div>`;
}

function attendanceDateRange(dateStr) {
  return {
    from: `${dateStr}T00:00:00Z`,
    to: `${dateStr}T23:59:59.999Z`,
    canonical: `${dateStr}T00:00:00Z`,
  };
}

function renderAttendanceTable() {
  const wrap = document.getElementById('att-table-wrap');
  const summaryEl = document.getElementById('att-summary');
  if (!wrap || !summaryEl) return;

  if (!attState.students.length) {
    wrap.innerHTML = `
      <div class="academics-table-wrap">
        <table class="billing-table"><tbody>
          <tr><td class="empty-cell">${attState.loading ? 'Loading register…' : attState.classId ? 'No active students in this class.' : 'Select a class and date to load the register.'}</td></tr>
        </tbody></table>
      </div>`;
    summaryEl.innerHTML = '';
    return;
  }

  wrap.innerHTML = `
    <div class="academics-table-wrap">
      <table class="billing-table">
        <thead>
          <tr>
            <th>Admission No.</th>
            <th>Student</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          ${attState.students
            .map((s) => {
              const rec = attState.records.get(s.id);
              const current = rec?.status || 'present';
              return `
              <tr>
                <td><code>${escapeHtml(s.admission_number)}</code></td>
                <td><span class="student-name">${escapeHtml(studentName(s))}</span></td>
                <td>
                  <select class="academics-select att-status" data-student-id="${escapeHtml(s.id)}">
                    ${ATT_STATUSES.map((st) => `<option value="${st}" ${st === current ? 'selected' : ''}>${st[0].toUpperCase() + st.slice(1)}</option>`).join('')}
                  </select>
                </td>
              </tr>`;
            })
            .join('')}
        </tbody>
      </table>
    </div>`;

  // Live summary + dirty tracking
  wrap.querySelectorAll('.att-status').forEach((sel) => {
    sel.addEventListener('change', updateAttSummary);
  });
  updateAttSummary();
}

function updateAttSummary() {
  const summaryEl = document.getElementById('att-summary');
  const saveBtn = document.getElementById('att-save');
  if (!summaryEl || !saveBtn) return;

  const counts = { present: 0, absent: 0, late: 0, excused: 0 };
  document.querySelectorAll('#att-table-wrap .att-status').forEach((sel) => {
    counts[sel.value] = (counts[sel.value] || 0) + 1;
  });
  summaryEl.innerHTML = `
    <div class="att-chips">
      ${ATT_STATUSES.map((st) => `<span class="att-chip att-${st}">${st[0].toUpperCase() + st.slice(1)}: ${counts[st] || 0}</span>`).join('')}
      <span class="att-chip att-total">Total: ${attState.students.length}</span>
    </div>`;
  saveBtn.disabled = !attState.students.length || attState.loading || attState.saving;
}

async function loadAttendance() {
  attState.students = [];
  attState.records = new Map();
  attState.loadError = '';
  renderAttendanceTable();

  if (!attState.classId) {
    renderAttendanceTable();
    return;
  }

  attState.loading = true;
  renderAttendanceTable();
  const saveBtn = document.getElementById('att-save');
  if (saveBtn) saveBtn.disabled = true;

  const { from, to } = attendanceDateRange(attState.date);
  try {
    const [studentsData, attData] = await Promise.all([
      api.get(`/students?class_id=${attState.classId}&limit=100&status=active`),
      api.get(`/sync/attendance?class_id=${attState.classId}&date_from=${encodeURIComponent(from)}&date_to=${encodeURIComponent(to)}&limit=1000`),
    ]);
    const rows = studentsData.students || studentsData || [];
    attState.students = Array.isArray(rows) ? rows : [];
    attState.records = new Map(
      (attData.attendance || []).map((r) => [r.student_id, { id: r.id, status: r.status }]),
    );
  } catch (err) {
    attState.loadError = errorMessage(err, 'Failed to load the attendance register.');
    attState.students = [];
  } finally {
    attState.loading = false;
    renderAttendanceTable();
  }
}

async function saveAttendance() {
  if (attState.saving || !attState.classId || !attState.students.length) return;
  const saveBtn = document.getElementById('att-save');
  const { canonical } = attendanceDateRange(attState.date);

  const attendances = attState.students.map((s) => {
    const sel = document.querySelector(`.att-status[data-student-id="${s.id}"]`);
    return {
      student_id: s.id,
      class_id: attState.classId,
      date: canonical,
      status: sel ? sel.value : 'present',
      client_mutation_id: crypto.randomUUID(),
    };
  });

  attState.saving = true;
  if (saveBtn) {
    saveBtn.disabled = true;
    saveBtn.textContent = 'Saving…';
  }
  try {
    const created = await api.post('/sync/attendance/bulk', { attendances });
    showToast(`Saved attendance for ${Array.isArray(created) ? created.length : attendances.length} student(s).`, 'success');
    // Refresh records so re-saves update rather than duplicate.
    await loadAttendance();
  } catch (err) {
    if (isOfflineFailure(err)) {
      // Offline / network down: queue each record for /sync/push later.
      for (const a of attendances) {
        enqueueSyncMutation({
          entity_type: 'attendance',
          operation: 'create',
          payload: {
            student_id: a.student_id,
            class_id: a.class_id,
            date: a.date,
            status: a.status,
          },
        });
      }
      showToast(
        `Offline — attendance for ${attendances.length} student(s) saved to the sync queue and will upload when you're back online.`,
        'info',
      );
    } else {
      showToast(errorMessage(err, 'Failed to save attendance.'), 'error');
    }
  } finally {
    attState.saving = false;
    if (saveBtn) {
      saveBtn.disabled = false;
      saveBtn.textContent = 'Save Attendance';
    }
    updateAttSummary();
  }
}

function renderAttendance(container) {
  container.innerHTML = attendanceShellHtml();

  const classSel = container.querySelector('#att-class');
  const dateInput = container.querySelector('#att-date');
  const saveBtn = container.querySelector('#att-save');
  const allPresentBtn = container.querySelector('#att-all-present');

  classSel.addEventListener('change', () => {
    attState.classId = classSel.value;
    loadAttendance();
  });
  dateInput.addEventListener('change', () => {
    attState.date = dateInput.value || attState.date;
    loadAttendance();
  });
  saveBtn.addEventListener('click', saveAttendance);
  allPresentBtn.addEventListener('click', () => {
    document.querySelectorAll('#att-table-wrap .att-status').forEach((sel) => {
      sel.value = 'present';
    });
    updateAttSummary();
  });

  // Default to the first class if none chosen yet.
  if (!attState.classId && sortedClasses().length) {
    attState.classId = sortedClasses()[0].id;
    classSel.value = attState.classId;
  }

  renderAttendanceTable();
  loadAttendance();
}

/* ------------------------------------------------------------------ */
/* Classes overview                                                    */
/* ------------------------------------------------------------------ */

async function renderClassesView(container) {
  container.innerHTML = '<div class="students-directory"><p class="muted">Loading classes…</p></div>';
  const root = container.querySelector('.students-directory');
  try {
    const classes = sortedClasses();
    const counts = await Promise.all(
      classes.map((c) =>
        api
          .get(`/students?class_id=${c.id}&limit=1`)
          .then((d) => d.total ?? 0)
          .catch(() => null),
      ),
    );
    root.innerHTML = `
      <div class="class-grid">
        ${classes
          .map((c, i) => {
            const r = c.raw || {};
            return `
            <div class="class-card">
              <div class="class-card-head">
                <h3>${escapeHtml(c.name)}</h3>
                ${r.stream ? `<span class="badge-status generated">${escapeHtml(r.stream)}</span>` : ''}
              </div>
              <p class="muted">${escapeHtml(r.level_category || '—')}</p>
              <p class="class-count"><strong>${counts[i] ?? '—'}</strong> student(s)</p>
            </div>`;
          })
          .join('') || '<p class="muted">No classes found.</p>'}
      </div>`;
  } catch (err) {
    root.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(errorMessage(err, 'Failed to load classes.'))}</div>`;
  }
}

/* ------------------------------------------------------------------ */
/* Entry point                                                         */
/* ------------------------------------------------------------------ */

export async function renderStudents(sectionId) {
  const pageBody = document.getElementById('page-body');
  if (!pageBody) return;

  pageBody.innerHTML = '<div id="students-root"><p class="muted">Loading…</p></div>';
  const root = document.getElementById('students-root');

  try {
    await loadMeta();
  } catch (err) {
    root.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(errorMessage(err, 'Failed to load academic data.'))}</div>`;
    return;
  }

  if (sectionId === 'students') renderDirectory(root);
  else if (sectionId === 'attendance') renderAttendance(root);
  else if (sectionId === 'classes') renderClassesView(root);
}
