/**
 * Super Admin — platform & tenant administration.
 *
 * Handles the 'tenants' section (Schools + Platform Users tabs) and a
 * lightweight 'dashboard' platform overview for role === 'super_admin'.
 * All endpoints live under /admin/* and require the super_admin role.
 */

import { api, ApiError } from './api.js';

const ADMIN_SECTIONS = ['dashboard', 'tenants'];

export function isSuperAdminSection(sectionId, role) {
  return role === 'super_admin' && ADMIN_SECTIONS.includes(sectionId);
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

function fmtDate(value) {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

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

function kpiCard(label, value, sub = '') {
  return `
    <div class="summary-card kpi-card">
      <span class="summary-label">${escapeHtml(label)}</span>
      <span class="summary-value">${escapeHtml(value)}</span>
      ${sub ? `<span class="kpi-sub">${escapeHtml(sub)}</span>` : ''}
    </div>`;
}

function statusBadge(active) {
  return active
    ? '<span class="badge-status active">active</span>'
    : '<span class="badge-status archived">inactive</span>';
}

/* ------------------------------------------------------------------ */
/* State                                                               */
/* ------------------------------------------------------------------ */

const state = {
  section: null,
  tab: 'schools',          // 'schools' | 'users'
  tenants: [],
  users: [],
  roles: [],
  loading: false,
  error: null,
  userFilters: { search: '', role: '', tenant_id: '', is_active: '' },
};

/* ------------------------------------------------------------------ */
/* Data loaders                                                        */
/* ------------------------------------------------------------------ */

async function loadTenants() {
  state.tenants = await api.get('/admin/tenants');
  return state.tenants;
}

async function loadUsers() {
  const params = new URLSearchParams();
  if (state.userFilters.search) params.set('search', state.userFilters.search);
  if (state.userFilters.role) params.set('role', state.userFilters.role);
  if (state.userFilters.tenant_id) params.set('tenant_id', state.userFilters.tenant_id);
  if (state.userFilters.is_active !== '') params.set('is_active', state.userFilters.is_active);
  params.set('limit', '200');
  const qs = params.toString();
  state.users = await api.get(`/admin/users${qs ? `?${qs}` : ''}`);
  return state.users;
}

async function loadRoles() {
  if (!state.roles.length) {
    state.roles = await api.get('/admin/roles');
  }
  return state.roles;
}

/* ------------------------------------------------------------------ */
/* Dashboard                                                           */
/* ------------------------------------------------------------------ */

async function renderDashboard(container) {
  container.innerHTML = `
    <div class="super-admin">
      <div id="admin-kpi-grid" class="billing-summary">
        <p class="muted">Loading platform metrics…</p>
      </div>
      <h3 class="section-heading">Quick Access</h3>
      <div class="quick-nav-grid">
        <button type="button" class="quick-nav-card" data-nav="tenants">
          <strong>Schools / Tenants</strong>
          <span class="muted">Onboard schools and manage users</span>
        </button>
      </div>
    </div>`;

  container.querySelector('[data-nav="tenants"]').addEventListener('click', () => {
    const btn = document.querySelector('.nav-item[data-section="tenants"]');
    if (btn) btn.click();
  });

  const grid = container.querySelector('#admin-kpi-grid');
  try {
    const [tenants, users] = await Promise.all([loadTenants(), loadUsers()]);
    const activeTenants = tenants.filter((t) => t.is_active).length;
    const activeUsers = users.filter((u) => u.is_active).length;
    grid.innerHTML = [
      kpiCard('Schools', tenants.length, `${activeTenants} active`),
      kpiCard('Platform Users', users.length, `${activeUsers} active`),
      kpiCard('Students', tenants.reduce((s, t) => s + (t.student_count || 0), 0)),
    ].join('');
  } catch (err) {
    grid.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(errorMessage(err, 'Failed to load platform metrics.'))}</div>`;
  }
}

/* ------------------------------------------------------------------ */
/* Tenants / Schools                                                   */
/* ------------------------------------------------------------------ */

function tenantRow(t) {
  return `
    <tr>
      <td><strong>${escapeHtml(t.name)}</strong><br><code class="muted">${escapeHtml(t.slug)}</code></td>
      <td class="num">${t.user_count ?? 0}</td>
      <td class="num">${t.student_count ?? 0}</td>
      <td>${fmtDate(t.created_at)}</td>
      <td>${statusBadge(t.is_active)}</td>
      <td class="actions-col">
        <button type="button" class="btn btn-sm btn-secondary" data-toggle-tenant="${escapeHtml(t.id)}" data-active="${t.is_active ? '1' : '0'}">
          ${t.is_active ? 'Deactivate' : 'Activate'}
        </button>
      </td>
    </tr>`;
}

function renderSchoolsTable(container) {
  const wrap = container.querySelector('#schools-table-wrap');
  if (!wrap) return;
  const rows = state.tenants;
  wrap.innerHTML = `
    <div class="academics-table-wrap">
      <table class="billing-table">
        <thead>
          <tr><th>School</th><th class="num">Users</th><th class="num">Students</th><th>Onboarded</th><th>Status</th><th></th></tr>
        </thead>
        <tbody>
          ${rows.length
            ? rows.map(tenantRow).join('')
            : '<tr><td colspan="6" class="empty-cell">No schools onboarded yet.</td></tr>'}
        </tbody>
      </table>
    </div>`;

  wrap.querySelectorAll('[data-toggle-tenant]').forEach((btn) =>
    btn.addEventListener('click', () => toggleTenant(btn.dataset.toggleTenant, btn.dataset.active !== '1')),
  );
}

async function toggleTenant(tenantId, activate) {
  try {
    await api.patch(`/admin/tenants/${tenantId}`, { is_active: activate });
    showToast(activate ? 'School activated.' : 'School deactivated.', 'success');
    await loadTenants();
    renderSchoolsTable(document.getElementById('admin-root'));
  } catch (err) {
    showToast(errorMessage(err, 'Failed to update school.'), 'error');
  }
}

function openOnboardModal() {
  const overlay = openModal(
    'Onboard New School',
    `
    <form id="onboard-form" class="billing-form">
      <div class="form-group">
        <label for="ob-name">School Name *</label>
        <input type="text" id="ob-name" required maxlength="255" placeholder="e.g. Kampala Academy">
      </div>
      <div class="form-group">
        <label for="ob-slug">Slug *</label>
        <input type="text" id="ob-slug" required maxlength="100" pattern="[a-z0-9\-]+" placeholder="e.g. kampala-academy">
        <small class="muted">Lowercase letters, numbers and hyphens only.</small>
      </div>
      <div class="form-group">
        <label for="ob-admin-email">Director Email (optional)</label>
        <input type="email" id="ob-admin-email" maxlength="255" placeholder="director@school.ac.ug">
      </div>
      <div class="form-group">
        <label for="ob-admin-name">Director Full Name (optional)</label>
        <input type="text" id="ob-admin-name" maxlength="255" placeholder=" defaults to school name">
      </div>
      <div class="form-group">
        <label for="ob-admin-pass">Director Password (required if email set, min 8 chars)</label>
        <input type="password" id="ob-admin-pass" minlength="8" maxlength="128" placeholder="••••••••">
      </div>
      <div id="ob-error" class="alert alert-error" role="alert" hidden></div>
      <div class="modal-actions">
        <button type="button" class="btn btn-secondary" id="ob-cancel">Cancel</button>
        <button type="submit" class="btn btn-primary" id="ob-submit">Onboard School</button>
      </div>
    </form>`,
  );

  overlay.querySelector('#ob-cancel').addEventListener('click', closeModal);
  overlay.querySelector('#ob-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const errorEl = overlay.querySelector('#ob-error');
    const submitBtn = overlay.querySelector('#ob-submit');
    errorEl.hidden = true;

    const payload = {
      name: overlay.querySelector('#ob-name').value.trim(),
      slug: overlay.querySelector('#ob-slug').value.trim(),
    };
    const adminEmail = overlay.querySelector('#ob-admin-email').value.trim();
    const adminPass = overlay.querySelector('#ob-admin-pass').value;
    const adminName = overlay.querySelector('#ob-admin-name').value.trim();
    if (adminEmail) {
      payload.admin_email = adminEmail;
      payload.admin_password = adminPass;
      if (adminName) payload.admin_full_name = adminName;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = 'Onboarding…';
    try {
      await api.post('/admin/tenants', payload);
      closeModal();
      showToast(`School "${payload.name}" onboarded.`, 'success');
      await loadTenants();
      renderSchoolsTable(document.getElementById('admin-root'));
    } catch (err) {
      errorEl.textContent = errorMessage(err, 'Failed to onboard school.');
      errorEl.hidden = false;
      submitBtn.disabled = false;
      submitBtn.textContent = 'Onboard School';
    }
  });
}

/* ------------------------------------------------------------------ */
/* Platform Users                                                      */
/* ------------------------------------------------------------------ */

function userRow(u) {
  return `
    <tr>
      <td><strong>${escapeHtml(u.full_name || '—')}</strong><br><code class="muted">${escapeHtml(u.email)}</code></td>
      <td>${escapeHtml(u.tenant_name || '—')}<br><span class="muted">${escapeHtml(u.role_name || '')}</span></td>
      <td>${statusBadge(u.is_active)}</td>
      <td>${fmtDate(u.created_at)}</td>
      <td class="actions-col">
        <button type="button" class="btn btn-sm btn-secondary" data-toggle-user="${escapeHtml(u.id)}" data-active="${u.is_active ? '1' : '0'}">
          ${u.is_active ? 'Deactivate' : 'Activate'}
        </button>
      </td>
    </tr>`;
}

function renderUsersTable(container) {
  const wrap = container.querySelector('#users-table-wrap');
  if (!wrap) return;
  const rows = state.users;
  wrap.innerHTML = `
    <div class="academics-table-wrap">
      <table class="billing-table">
        <thead>
          <tr><th>User</th><th>School / Role</th><th>Status</th><th>Created</th><th></th></tr>
        </thead>
        <tbody>
          ${rows.length
            ? rows.map(userRow).join('')
            : '<tr><td colspan="5" class="empty-cell">No users found.</td></tr>'}
        </tbody>
      </table>
    </div>`;

  wrap.querySelectorAll('[data-toggle-user]').forEach((btn) =>
    btn.addEventListener('click', () => toggleUser(btn.dataset.toggleUser, btn.dataset.active !== '1')),
  );
}

async function toggleUser(userId, activate) {
  try {
    await api.patch(`/admin/users/${userId}`, { is_active: activate });
    showToast(activate ? 'User activated.' : 'User deactivated.', 'success');
    await loadUsers();
    renderUsersTable(document.getElementById('admin-root'));
  } catch (err) {
    showToast(errorMessage(err, 'Failed to update user.'), 'error');
  }
}

function openCreateUserModal() {
  const tenants = state.tenants;
  const roles = state.roles.filter((r) => r.name !== 'super_admin');
  if (!tenants.length) {
    showToast('Onboard a school first before creating users.', 'error');
    return;
  }
  const overlay = openModal(
    'Create Platform User',
    `
    <form id="user-form" class="billing-form">
      <div class="form-group">
        <label for="uf-tenant">School *</label>
        <select id="uf-tenant" required>
          ${tenants.map((t) => `<option value="${escapeHtml(t.id)}">${escapeHtml(t.name)}</option>`).join('')}
        </select>
      </div>
      <div class="form-group">
        <label for="uf-role">Role *</label>
        <select id="uf-role" required>
          ${roles.map((r) => `<option value="${escapeHtml(r.name)}">${escapeHtml(r.name.replace(/_/g, ' '))}</option>`).join('')}
        </select>
      </div>
      <div class="form-group">
        <label for="uf-name">Full Name *</label>
        <input type="text" id="uf-name" required maxlength="255">
      </div>
      <div class="form-group">
        <label for="uf-email">Email *</label>
        <input type="email" id="uf-email" required maxlength="255">
      </div>
      <div class="form-group">
        <label for="uf-pass">Password * (min 8 chars)</label>
        <input type="password" id="uf-pass" required minlength="8" maxlength="128">
      </div>
      <div id="uf-error" class="alert alert-error" role="alert" hidden></div>
      <div class="modal-actions">
        <button type="button" class="btn btn-secondary" id="uf-cancel">Cancel</button>
        <button type="submit" class="btn btn-primary" id="uf-submit">Create User</button>
      </div>
    </form>`,
  );

  overlay.querySelector('#uf-cancel').addEventListener('click', closeModal);
  overlay.querySelector('#uf-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const errorEl = overlay.querySelector('#uf-error');
    const submitBtn = overlay.querySelector('#uf-submit');
    errorEl.hidden = true;

    const payload = {
      tenant_id: overlay.querySelector('#uf-tenant').value,
      role: overlay.querySelector('#uf-role').value,
      full_name: overlay.querySelector('#uf-name').value.trim(),
      email: overlay.querySelector('#uf-email').value.trim(),
      password: overlay.querySelector('#uf-pass').value,
    };

    submitBtn.disabled = true;
    submitBtn.textContent = 'Creating…';
    try {
      await api.post('/admin/users', payload);
      closeModal();
      showToast(`User ${payload.email} created.`, 'success');
      await loadUsers();
      renderUsersTable(document.getElementById('admin-root'));
    } catch (err) {
      errorEl.textContent = errorMessage(err, 'Failed to create user.');
      errorEl.hidden = false;
      submitBtn.disabled = false;
      submitBtn.textContent = 'Create User';
    }
  });
}

/* ------------------------------------------------------------------ */
/* Tenants view (tabbed)                                               */
/* ------------------------------------------------------------------ */

function tenantsShellHtml() {
  return `
    <div class="super-admin">
      <div class="academics-tabs sms-tabs">
        <button type="button" class="academics-tab ${state.tab === 'schools' ? 'active' : ''}" data-tab="schools">Schools</button>
        <button type="button" class="academics-tab ${state.tab === 'users' ? 'active' : ''}" data-tab="users">Platform Users</button>
      </div>

      <div id="tab-schools" ${state.tab === 'schools' ? '' : 'hidden'}>
        <div class="academics-filters">
          <button type="button" class="btn btn-primary" id="onboard-btn">+ Onboard School</button>
          <button type="button" class="btn btn-secondary" id="schools-refresh">Refresh</button>
        </div>
        <div id="schools-table-wrap"><p class="muted">Loading schools…</p></div>
      </div>

      <div id="tab-users" ${state.tab === 'users' ? '' : 'hidden'}>
        <div class="academics-filters">
          <input type="search" id="uf-search" class="academics-select" placeholder="Search name or email…" value="${escapeHtml(state.userFilters.search)}">
          <select id="uf-role-filter" class="academics-select">
            <option value="">All roles</option>
            ${state.roles.map((r) => `<option value="${escapeHtml(r.name)}" ${state.userFilters.role === r.name ? 'selected' : ''}>${escapeHtml(r.name.replace(/_/g, ' '))}</option>`).join('')}
          </select>
          <select id="uf-tenant-filter" class="academics-select">
            <option value="">All schools</option>
            ${state.tenants.map((t) => `<option value="${escapeHtml(t.id)}" ${state.userFilters.tenant_id === t.id ? 'selected' : ''}>${escapeHtml(t.name)}</option>`).join('')}
          </select>
          <select id="uf-active-filter" class="academics-select">
            <option value="">Any status</option>
            <option value="true" ${state.userFilters.is_active === 'true' ? 'selected' : ''}>Active</option>
            <option value="false" ${state.userFilters.is_active === 'false' ? 'selected' : ''}>Inactive</option>
          </select>
          <button type="button" class="btn btn-primary" id="create-user-btn">+ Create User</button>
        </div>
        <div id="users-table-wrap"><p class="muted">Loading users…</p></div>
      </div>
    </div>`;
}

function bindTenantsView(container) {
  container.querySelectorAll('.sms-tabs .academics-tab').forEach((tab) =>
    tab.addEventListener('click', () => {
      state.tab = tab.dataset.tab;
      container.querySelectorAll('.sms-tabs .academics-tab').forEach((t) =>
        t.classList.toggle('active', t.dataset.tab === state.tab),
      );
      container.querySelector('#tab-schools').hidden = state.tab !== 'schools';
      container.querySelector('#tab-users').hidden = state.tab !== 'users';
      if (state.tab === 'users') refreshUsersTab(container);
    }),
  );

  container.querySelector('#onboard-btn').addEventListener('click', openOnboardModal);
  container.querySelector('#schools-refresh').addEventListener('click', async () => {
    await loadTenants();
    renderSchoolsTable(container);
  });
  container.querySelector('#create-user-btn').addEventListener('click', openCreateUserModal);

  const search = container.querySelector('#uf-search');
  let debounce;
  search.addEventListener('input', () => {
    clearTimeout(debounce);
    debounce = setTimeout(() => {
      state.userFilters.search = search.value.trim();
      refreshUsersTab(container);
    }, 350);
  });
  ['#uf-role-filter', '#uf-tenant-filter', '#uf-active-filter'].forEach((sel) => {
    container.querySelector(sel).addEventListener('change', (e) => {
      const key = { '#uf-role-filter': 'role', '#uf-tenant-filter': 'tenant_id', '#uf-active-filter': 'is_active' }[sel];
      state.userFilters[key] = e.target.value;
      refreshUsersTab(container);
    });
  });
}

async function refreshUsersTab(container) {
  const wrap = container.querySelector('#users-table-wrap');
  if (wrap) wrap.innerHTML = '<p class="muted">Loading users…</p>';
  try {
    await loadUsers();
    renderUsersTable(container);
  } catch (err) {
    if (wrap) wrap.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(errorMessage(err, 'Failed to load users.'))}</div>`;
  }
}

async function renderTenants(container) {
  container.innerHTML = tenantsShellHtml();
  bindTenantsView(container);

  try {
    await Promise.all([loadTenants(), loadRoles()]);
  } catch (err) {
    container.innerHTML = `<div class="alert alert-error" role="alert">${escapeHtml(errorMessage(err, 'Failed to load admin data.'))}</div>`;
    return;
  }

  renderSchoolsTable(container);
  if (state.tab === 'users') refreshUsersTab(container);
}

/* ------------------------------------------------------------------ */
/* Entry point                                                         */
/* ------------------------------------------------------------------ */

export async function renderSuperAdmin(sectionId) {
  const pageBody = document.getElementById('page-body');
  if (!pageBody) return;

  state.section = sectionId;
  pageBody.innerHTML = '<div id="admin-root"><p class="muted">Loading…</p></div>';
  const root = document.getElementById('admin-root');

  if (sectionId === 'tenants') {
    await renderTenants(root);
  } else {
    await renderDashboard(root);
  }
}
