/**
 * Application bootstrap: session restore, login/logout wiring,
 * health status check, and role-filtered navigation.
 */

import { api, ApiError } from './api.js';
import { isAcademicsSection, renderAcademics } from './academics.js';
import { isBillingSection, renderBilling } from './billing.js';
import { initGlobalSyncBadge, isDirectorSmsSection, renderDirectorSms } from './director_sms.js';
import { isParentPortalSection, renderParentPortal } from './parent_portal.js';
import { isStudentsSection, renderStudents } from './students.js';
import { isSuperAdminSection, renderSuperAdmin } from './super_admin.js';
import {
  getSession,
  isAuthenticated,
  login,
  logout,
  fetchCurrentUser,
} from './auth.js';

/* ------------------------------------------------------------------ */
/* Navigation model                                                    */
/* ------------------------------------------------------------------ */

const ICONS = {
  dashboard:
    '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>',
  students:
    '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
  academics:
    '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M22 10L12 5 2 10l10 5 10-5z"/><path d="M6 12v5c0 1.66 2.69 3 6 3s6-1.34 6-3v-5"/></svg>',
  fees:
    '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20"/></svg>',
  finance:
    '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><line x1="12" y1="1" x2="12" y2="23"/><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>',
  attendance:
    '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/><path d="M9 16l2 2 4-4"/></svg>',
  marks:
    '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/></svg>',
  reports:
    '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M16 13H8M16 17H8M10 9H8"/></svg>',
  staff:
    '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
  communication:
    '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>',
  settings:
    '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
};

const NAV = {
  super_admin: [
    {
      title: 'Overview',
      items: [
        { id: 'dashboard', label: 'Dashboard', icon: 'dashboard' },
        { id: 'tenants', label: 'Tenants / Schools', icon: 'staff' },
        { id: 'reports', label: 'Platform Reports', icon: 'reports' },
      ],
    },
    {
      title: 'System',
      items: [
        { id: 'audit', label: 'Audit Logs', icon: 'reports' },
        { id: 'settings', label: 'Settings', icon: 'settings' },
      ],
    },
  ],
  director: [
    {
      title: 'Overview',
      items: [
        { id: 'dashboard', label: 'Dashboard', icon: 'dashboard' },
        { id: 'reports', label: 'Reports & Analytics', icon: 'reports' },
      ],
    },
    {
      title: 'Academics',
      items: [
        { id: 'students', label: 'Students', icon: 'students' },
        { id: 'classes', label: 'Classes', icon: 'academics' },
        { id: 'academics', label: 'Academics', icon: 'academics' },
        { id: 'staff', label: 'Staff', icon: 'staff' },
      ],
    },
    {
      title: 'Operations',
      items: [
        { id: 'fees', label: 'Fees Overview', icon: 'fees' },
        { id: 'communication', label: 'Communication', icon: 'communication' },
        { id: 'settings', label: 'Settings', icon: 'settings' },
      ],
    },
  ],
  headteacher: [
    {
      title: 'Overview',
      items: [
        { id: 'dashboard', label: 'Dashboard', icon: 'dashboard' },
        { id: 'reports', label: 'Reports', icon: 'reports' },
      ],
    },
    {
      title: 'Academics',
      items: [
        { id: 'students', label: 'Students', icon: 'students' },
        { id: 'classes', label: 'Classes', icon: 'academics' },
        { id: 'academics', label: 'Academics', icon: 'academics' },
        { id: 'attendance', label: 'Attendance', icon: 'attendance' },
      ],
    },
    {
      title: 'Operations',
      items: [
        { id: 'communication', label: 'Communication', icon: 'communication' },
        { id: 'staff', label: 'Staff', icon: 'staff' },
        { id: 'settings', label: 'Settings', icon: 'settings' },
      ],
    },
  ],
  bursar: [
    {
      title: 'Overview',
      items: [
        { id: 'dashboard', label: 'Dashboard', icon: 'dashboard' },
        { id: 'finance', label: 'Finance Summary', icon: 'finance' },
      ],
    },
    {
      title: 'Bursary',
      items: [
        { id: 'fees', label: 'Fee Structures', icon: 'fees' },
        { id: 'invoices', label: 'Invoices', icon: 'reports' },
        { id: 'ledger', label: 'Ledger', icon: 'finance' },
        { id: 'payments', label: 'Payments', icon: 'fees' },
      ],
    },
    {
      title: 'System',
      items: [{ id: 'settings', label: 'Settings', icon: 'settings' }],
    },
  ],
  teacher: [
    {
      title: 'Overview',
      items: [
        { id: 'dashboard', label: 'Dashboard', icon: 'dashboard' },
        { id: 'attendance', label: 'Attendance', icon: 'attendance' },
        { id: 'marks', label: 'Marks Entry', icon: 'marks' },
      ],
    },
    {
      title: 'Academics',
      items: [
        { id: 'students', label: 'My Classes', icon: 'students' },
        { id: 'classes', label: 'Classes', icon: 'academics' },
        { id: 'reports', label: 'Report Cards', icon: 'reports' },
      ],
    },
  ],
  parent: [
    {
      title: 'Overview',
      items: [
        { id: 'dashboard', label: 'Dashboard', icon: 'dashboard' },
        { id: 'fees', label: 'Fees & Payments', icon: 'fees' },
        { id: 'attendance', label: 'Attendance', icon: 'attendance' },
        { id: 'reports', label: 'Report Cards', icon: 'reports' },
        { id: 'communication', label: 'Messages', icon: 'communication' },
      ],
    },
  ],
  student: [
    {
      title: 'Overview',
      items: [
        { id: 'dashboard', label: 'Dashboard', icon: 'dashboard' },
        { id: 'academics', label: 'Academics', icon: 'academics' },
        { id: 'fees', label: 'Fees', icon: 'fees' },
        { id: 'reports', label: 'Report Cards', icon: 'reports' },
      ],
    },
  ],
};

const SECTION_DESCRIPTIONS = {
  dashboard: 'Welcome back. Your role dashboard will appear here.',
  fees: 'Fee structures, invoices, and balances — coming soon.',
  finance: 'Ledger summaries and collections — coming soon.',
  invoices: 'Student invoices and payment status — coming soon.',
  ledger: 'Double-entry ledger explorer — coming soon.',
  payments: 'Mobile money and bank payment reconciliation — coming soon.',
  students: 'Student directory, guardians, and admissions.',
  classes: 'Class overview and enrolment.',
  academics: 'Marks entry, assessments, and UNEB report cards.',
  attendance: 'Daily class attendance register — mark present, absent, late, or excused.',
  marks: 'Enter assessment marks for your classes — scores are validated against each assessment maximum.',
  reports: 'Academic reports and analytics — coming soon.',
  staff: 'Staff directory and assignments — coming soon.',
  communication: 'WhatsApp/SMS messaging to parents — coming soon.',
  tenants: 'School tenant management — coming soon.',
  audit: 'Immutable audit trail viewer — coming soon.',
  settings: 'School and account settings — coming soon.',
};

const FALLBACK_NAV = NAV.teacher;

/* ------------------------------------------------------------------ */
/* DOM helpers                                                         */
/* ------------------------------------------------------------------ */

const $ = (id) => document.getElementById(id);

function showScreen(name) {
  $('login-screen').hidden = name !== 'login';
  $('app-shell').hidden = name !== 'app';
}

function showError(message) {
  const el = $('login-error');
  el.textContent = message;
  el.hidden = !message;
}

function showToast(message, type = 'info') {
  const container = $('toast-container');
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

function initials(name = '') {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0].toUpperCase())
    .join('') || 'U';
}

function formatRole(role) {
  return (role || 'user').replace(/_/g, ' ');
}

/* ------------------------------------------------------------------ */
/* Health status                                                       */
/* ------------------------------------------------------------------ */

const HEALTH_POLL_MS = 30000;

function setHealthBadge(status) {
  let badge = $('api-status-badge');
  if (!badge) {
    badge = document.createElement('div');
    badge.id = 'api-status-badge';
    badge.className = 'api-status';
    const topbarRight = document.querySelector('.topbar-right');
    if (topbarRight) topbarRight.prepend(badge);
  }
  const labels = {
    healthy: 'API Healthy',
    degraded: 'API Degraded',
    unhealthy: 'API Unhealthy',
    offline: 'API Offline',
  };
  badge.className = `api-status ${status}`;
  badge.innerHTML = `<span class="status-dot"></span><span>${labels[status] || status}</span>`;
}

async function checkHealth() {
  try {
    const data = await api.get('/health', { auth: false, retry: false });
    const status = ['healthy', 'degraded', 'unhealthy'].includes(data.status)
      ? data.status
      : 'unhealthy';
    setHealthBadge(status);
  } catch {
    setHealthBadge('offline');
  }
}

function startHealthPolling() {
  checkHealth();
  setInterval(checkHealth, HEALTH_POLL_MS);
}

/* ------------------------------------------------------------------ */
/* Navigation rendering                                                */
/* ------------------------------------------------------------------ */

let currentSection = 'dashboard';

function renderNavigation(role) {
  const nav = $('sidebar-nav');
  const sections = NAV[role] || FALLBACK_NAV;
  nav.innerHTML = '';

  for (const section of sections) {
    const sectionEl = document.createElement('div');
    sectionEl.className = 'nav-section';

    const title = document.createElement('div');
    title.className = 'nav-section-title';
    title.textContent = section.title;
    sectionEl.appendChild(title);

    for (const item of section.items) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'nav-item';
      btn.dataset.section = item.id;
      btn.setAttribute('aria-current', item.id === currentSection ? 'page' : 'false');
      btn.innerHTML = `${ICONS[item.icon] || ICONS.dashboard}<span>${item.label}</span>`;
      if (item.id === currentSection) btn.classList.add('active');
      btn.addEventListener('click', () => selectSection(item.id, item.label));
      sectionEl.appendChild(btn);
    }
    nav.appendChild(sectionEl);
  }
}

function selectSection(sectionId, label) {
  currentSection = sectionId;

  document.querySelectorAll('.nav-item').forEach((el) => {
    const active = el.dataset.section === sectionId;
    el.classList.toggle('active', active);
    el.setAttribute('aria-current', active ? 'page' : 'false');
  });

  $('topbar-title').textContent = label;
  $('page-title').textContent = label;
  $('page-description').textContent =
    SECTION_DESCRIPTIONS[sectionId] || 'This section is coming soon.';

  const role = getSession()?.user?.role;
  if (isBillingSection(sectionId, role)) {
    renderBilling();
    closeSidebar();
    return;
  }
  if (isAcademicsSection(sectionId, role)) {
    renderAcademics(sectionId);
    closeSidebar();
    return;
  }
  if (isStudentsSection(sectionId, role)) {
    renderStudents(sectionId);
    closeSidebar();
    return;
  }
  if (isDirectorSmsSection(sectionId, role)) {
    renderDirectorSms(sectionId);
    closeSidebar();
    return;
  }
  if (isParentPortalSection(sectionId, role)) {
    renderParentPortal(sectionId);
    closeSidebar();
    return;
  }
  if (isSuperAdminSection(sectionId, role)) {
    renderSuperAdmin(sectionId);
    closeSidebar();
    return;
  }

  $('page-body').innerHTML = `
    <div class="placeholder">
      <div class="placeholder-icon">${ICONS[sectionId] || ICONS.dashboard}</div>
      <h3>${escapeHtml(label)}</h3>
      <p>${escapeHtml(
        SECTION_DESCRIPTIONS[sectionId] ||
          'This section is planned for an upcoming release.',
      )}</p>
      <span class="badge-role">${escapeHtml(formatRole(role))}</span>
    </div>`;

  closeSidebar();
}

function escapeHtml(str) {
  return String(str).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[c]));
}

/* ------------------------------------------------------------------ */
/* App shell                                                           */
/* ------------------------------------------------------------------ */

function populateUserInfo(user) {
  const name = user.full_name || user.email || 'User';
  const roleLabel = formatRole(user.role);
  const avatarText = initials(name);

  $('tenant-name').textContent = user.tenant_name || 'School';
  $('tenant-badge').title = user.tenant_name || '';

  $('user-name').textContent = name;
  $('user-role').textContent = roleLabel;
  $('user-avatar').textContent = avatarText;

  $('user-menu-name').textContent = name;
  $('user-menu-avatar').textContent = avatarText;
  $('dropdown-name').textContent = name;
  $('dropdown-role').textContent = roleLabel;
}

function enterApp(user) {
  populateUserInfo(user);
  renderNavigation(user.role);
  showScreen('app');
  startHealthPolling();
  initGlobalSyncBadge();

  const firstItem = (NAV[user.role] || FALLBACK_NAV)[0]?.items[0];
  if (firstItem) {
    selectSection(firstItem.id, firstItem.label);
  }
}

function exitToLogin(message) {
  logout();
  showScreen('login');
  showError(message || '');
}

/* ------------------------------------------------------------------ */
/* Sidebar / menu interactions                                         */
/* ------------------------------------------------------------------ */

function openSidebar() {
  $('sidebar').classList.add('open');
  $('sidebar-overlay').classList.add('visible');
  $('sidebar-toggle').setAttribute('aria-expanded', 'true');
  $('sidebar-close').setAttribute('aria-expanded', 'true');
}

function closeSidebar() {
  $('sidebar').classList.remove('open');
  $('sidebar-overlay').classList.remove('visible');
  $('sidebar-toggle').setAttribute('aria-expanded', 'false');
  $('sidebar-close').setAttribute('aria-expanded', 'false');
}

function toggleUserMenu() {
  const dropdown = $('user-menu-dropdown');
  const open = dropdown.classList.toggle('open');
  $('user-menu-toggle').setAttribute('aria-expanded', String(open));
  dropdown.setAttribute('aria-hidden', String(!open));
}

/* ------------------------------------------------------------------ */
/* Wiring                                                              */
/* ------------------------------------------------------------------ */

function wireLoginForm() {
  const form = $('login-form');
  const emailInput = $('email');
  const passwordInput = $('password');
  const loginBtn = $('login-btn');

  // Demo account quick-fill.
  document.querySelectorAll('.demo-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      emailInput.value = btn.dataset.email || '';
      passwordInput.value = btn.dataset.password || '';
      showError('');
      passwordInput.focus();
    });
  });

  // Password visibility toggle.
  $('toggle-password').addEventListener('click', () => {
    const show = passwordInput.type === 'password';
    passwordInput.type = show ? 'text' : 'password';
    const btn = $('toggle-password');
    btn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
    btn.setAttribute('aria-pressed', String(show));
    btn.querySelector('.icon-eye').style.display = show ? 'none' : '';
    btn.querySelector('.icon-eye-off').style.display = show ? '' : 'none';
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    showError('');

    const email = emailInput.value.trim();
    const password = passwordInput.value;

    if (!email || !password) {
      showError('Please enter your email and password.');
      return;
    }

    loginBtn.disabled = true;
    loginBtn.querySelector('.btn-text').hidden = true;
    loginBtn.querySelector('.btn-loading').hidden = false;

    try {
      const user = await login(email, password);
      enterApp(user);
      showToast(`Welcome, ${user.full_name || user.email}`, 'success');
    } catch (err) {
      console.error('Login failed:', err);
      const message =
        err instanceof ApiError
          ? err.status === 401
            ? 'Invalid email or password.'
            : err.message
          : err?.message || 'Login failed. Please try again.';
      showError(message);
    } finally {
      loginBtn.disabled = false;
      loginBtn.querySelector('.btn-text').hidden = false;
      loginBtn.querySelector('.btn-loading').hidden = true;
    }
  });
}

function wireAppShell() {
  $('sidebar-toggle').addEventListener('click', () => {
    if ($('sidebar').classList.contains('open')) closeSidebar();
    else openSidebar();
  });
  $('sidebar-close').addEventListener('click', closeSidebar);
  $('sidebar-overlay').addEventListener('click', closeSidebar);

  $('logout-btn').addEventListener('click', () => {
    logout();
    showScreen('login');
    showToast('You have been signed out.', 'info');
  });
  $('dropdown-logout').addEventListener('click', () => {
    $('user-menu-dropdown').classList.remove('open');
    $('logout-btn').click();
  });

  $('user-menu-toggle').addEventListener('click', (event) => {
    event.stopPropagation();
    toggleUserMenu();
  });
  document.addEventListener('click', (event) => {
    if (!event.target.closest('.user-menu')) {
      $('user-menu-dropdown').classList.remove('open');
      $('user-menu-toggle').setAttribute('aria-expanded', 'false');
      $('user-menu-dropdown').setAttribute('aria-hidden', 'true');
    }
  });
}

/* ------------------------------------------------------------------ */
/* Boot                                                                */
/* ------------------------------------------------------------------ */

async function init() {
  wireLoginForm();
  wireAppShell();

  if (!isAuthenticated()) {
    showScreen('login');
    return;
  }

  try {
    // Refresh the profile so role/tenant data is current.
    const user = await fetchCurrentUser();
    enterApp(user);
  } catch (err) {
    // Access token expired and refresh failed -> api.js already cleared tokens.
    exitToLogin(
      err instanceof ApiError && err.status === 401
        ? 'Your session has expired. Please sign in again.'
        : '',
    );
  }
}

document.addEventListener('DOMContentLoaded', init);
