/**
 * Main dashboard page - role-aware landing page for authenticated users.
 * Wrapped in AppShell with navigation filtered by role.
 */

'use client';

import { AppShell } from '@/components/AppShell';
import { useAuthStore } from '@/auth/session';

export default function DashboardPage() {
  const { user, role, tenantName } = useAuthStore();

  // Role-specific welcome messages and quick stats
  const roleMessages: Record<string, { title: string; description: string }> = {
    super_admin: {
      title: 'System Administration',
      description: 'Manage tenants, system settings, and global configuration.',
    },
    director: {
      title: 'School Director Dashboard',
      description: 'Oversee academic performance, staff management, and school operations.',
    },
    headteacher: {
      title: 'Headteacher Dashboard',
      description: 'Monitor academic progress, teacher performance, and student welfare.',
    },
    bursar: {
      title: 'Bursar Dashboard',
      description: 'Manage fee collection, billing, ledger entries, and financial reports.',
    },
    teacher: {
      title: 'Teacher Dashboard',
      description: 'Enter marks, manage assessments, view class lists, and generate report cards.',
    },
    parent: {
      title: 'Parent Portal',
      description: 'View your child\'s academic progress, fee balance, and report cards.',
    },
    student: {
      title: 'Student Portal',
      description: 'View your grades, timetable, fee balance, and download report cards.',
    },
  };

  const message = roleMessages[role || ''] || {
    title: 'Welcome',
    description: 'Access your school management tools.',
  };

  // Quick action cards based on role
  const getQuickActions = () => {
    const actions: Array<{ label: string; href: string; description: string; icon: React.ReactNode }> = [];

    if (role === 'teacher' || role === 'headteacher' || role === 'director' || role === 'super_admin') {
      actions.push(
        { label: 'Enter Marks', href: '/assessments', description: 'Record continuous assessment and exam marks', icon: (
          <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor"><path fillRule="evenodd" d="M6 2a2 2 0 00-2 2v12a2 2 0 002 2h8a2 2 0 002-2V7.414A2 2 0 0015.414 6H11a2 2 0 100 4h.586a1 1 0 00.707-.293l5.414-5.414A1 1 0 0018 4.586V4a2 2 0 00-2-2H6z" clipRule="evenodd" /></svg>
        )},
        { label: 'Report Cards', href: '/report-cards', description: 'Generate and publish student report cards', icon: (
          <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor"><path fillRule="evenodd" d="M4 4a2 2 0 012-2h4.586A2 2 0 0112 2.586L15.414 6A2 2 0 0116 6.414V16a2 2 0 01-2 2H6a2 2 0 01-2-2V4zm2 6a1 1 0 011-1h6a1 1 0 110 2H7a1 1 0 01-1-1zm1 3a1 1 0 100 2h6a1 1 0 100-2H7zm1 3a1 1 0 100 2h3a1 1 0 100-2h-3z" clipRule="evenodd" /></svg>
        )}
      );
    }

    if (role === 'bursar' || role === 'headteacher' || role === 'director' || role === 'super_admin') {
      actions.push(
        { label: 'Billing & Fees', href: '/billing', description: 'Manage fee structures, invoices, and payments', icon: (
          <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor"><path fillRule="evenodd" d="M4 4a2 2 0 00-2 2v1h16V6a2 2 0 00-2-2H4zm0 3h16v10a2 2 0 01-2 2H6a2 2 0 01-2-2V7z" clipRule="evenodd" /></svg>
        )},
        { label: 'Ledger', href: '/ledger', description: 'View and manage ledger entries', icon: (
          <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor"><path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-8-6a.75.75 0 01.75.75v4.5a.75.75 0 01-1.5 0v-4.5A.75.75 0 0110 4zm0 10.5a.75.75 0 01.75.75H16a.75.75 0 010 1.5h-5.25a.75.75 0 01-.75-.75v-1.5a.75.75 0 011.5 0v1.5z" clipRule="evenodd" /></svg>
        )}
      );
    }

    if (role === 'director' || role === 'super_admin') {
      actions.push(
        { label: 'Settings', href: '/settings', description: 'Configure school settings and academic structure', icon: (
          <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor"><path fillRule="evenodd" d="M11.49 3.17c-.38-1.56-2.6-1.56-2.98 0a1.532 1.532 0 01-2.286.948c-1.372-.836-2.942.734-2.106 2.106.54.886.061 2.042-.947 2.287-1.561.379-1.561 2.6 0 2.978a1.532 1.532 0 01.947 2.287c-.836 1.372.734 2.942 2.106 2.106a1.532 1.532 0 012.287.947c.379 1.561 2.6 1.561 2.978 0a1.533 1.533 0 012.287-.947c1.372.836 2.942-.734 2.106-2.106a1.533 1.533 0 01.947-2.287c1.561-.379 1.561-2.6 0-2.978a1.532 1.532 0 01-.947-2.287c.836-1.372-.734-2.942-2.106-2.106a1.532 1.532 0 01-2.287-.947zM10 13a3 3 0 100-6 3 3 0 000 6z" clipRule="evenodd" /></svg>
        )}
      );
    }

    if (role === 'super_admin') {
      actions.push(
        { label: 'Admin Panel', href: '/admin', description: 'System administration and tenant management', icon: (
          <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor"><path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm1-11a1 1 0 10-2 0v2H7a1 1 0 100 2h2v2a1 1 0 102 0v-2h2a1 1 0 100-2h-2V7z" clipRule="evenodd" /></svg>
        )}
      );
    }

    if (role === 'parent' || role === 'student') {
      actions.push(
        { label: 'My Report Cards', href: '/report-cards', description: 'View and download report cards', icon: (
          <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor"><path fillRule="evenodd" d="M4 4a2 2 0 012-2h4.586A2 2 0 0112 2.586L15.414 6A2 2 0 0116 6.414V16a2 2 0 01-2 2H6a2 2 0 01-2-2V4zm2 6a1 1 0 011-1h6a1 1 0 110 2H7a1 1 0 01-1-1zm1 3a1 1 0 100 2h6a1 1 0 100-2H7zm1 3a1 1 0 100 2h3a1 1 0 100-2h-3z" clipRule="evenodd" /></svg>
        )},
        { label: 'Fee Balance', href: '/billing', description: 'Check fee balance and payment history', icon: (
          <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor"><path fillRule="evenodd" d="M4 4a2 2 0 00-2 2v1h16V6a2 2 0 00-2-2H4zm0 3h16v10a2 2 0 01-2 2H6a2 2 0 01-2-2V7z" clipRule="evenodd" /></svg>
        )}
      );
    }

    return actions;
  };

  const quickActions = getQuickActions();

  return (
    <AppShell>
      <div className="space-y-8">
        {/* Welcome Header */}
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold text-gray-900">{message.title}</h1>
          <p className="mt-1 text-gray-600">{message.description}</p>
        </div>

        {/* Quick Stats Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <StatCard
            label="Tenant"
            value={tenantName || '—'}
            icon={(
              <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor" className="text-blue-600">
                <path d="M10.394 2.08a1 1 0 00-.788 0l-7 3a1 1 0 000 1.84L5.25 8.051a.999.999 0 01.356-.259l4-1.714a1 1 0 11.788 1.838L7.667 9.088l1.94.831a1 1 0 00.787 0l7-3a1 1 0 000-1.838l-7-3zM3.31 9.397L5 10.12v4.102a8.969 8.969 0 00-1.05-.174 1 1 0 01-.89-.89 11.115 11.115 0 01.25-3.762L3.31 9.397zM9.84 2.533a1 1 0 00-.759.524l-5.5 2.36a1 1 0 000 1.046l5.5 2.36a1 1 0 00.759-.524l1.834-.788 5.5-2.36a1 1 0 000-1.046l-5.5-2.36a1 1 0 00-.759-.524l-1.834.788zM12.5 10.567l1.833-.788a1 1 0 01.759.523l5.5 2.36a1 1 0 010 1.046l-5.5 2.36a1 1 0 01-.759.524L12.5 16.433V10.567z" />
              </svg>
            )}
          />
          <StatCard
            label="Your Role"
            value={user ? user.full_name.charAt(0).toUpperCase() + user.full_name.slice(1) : '—'}
            icon={(
              <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor" className="text-green-600">
                <path d="M9 6a3 3 0 11-6 0 3 3 0 016 0zM17 6a3 3 0 11-6 0 3 3 0 016 0zM12.93 17c.046-.327.07-.66.07-1a6.97 6.97 0 00-1.5-4.33A5 5 0 0119 16v1h-6.07zM6 11a5 5 0 015 5v1H1v-1a5 5 0 015-5z" />
              </svg>
            )}
          />
          <StatCard
            label="Role"
            value={user ? user.role.replace('_', ' ').replace(/\b\w/g, (l) => l.toUpperCase()) : '—'}
            icon={(
              <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor" className="text-purple-600">
                <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
              </svg>
            )}
          />
          <StatCard
            label="Status"
            value="Active"
            icon={(
              <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor" className="text-emerald-600">
                <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
              </svg>
            )}
          />
        </div>

        {/* Quick Actions */}
        {quickActions.length > 0 && (
          <div>
            <h2 className="text-lg font-semibold text-gray-900 mb-4">Quick Actions</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {quickActions.map((action) => (
                <ActionCard key={action.href} {...action} />
              ))}
            </div>
          </div>
        )}

        {/* Placeholder for upcoming features */}
        <div className="border-t border-gray-200 pt-8">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Coming Soon</h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-center">
            <div className="p-6 rounded-lg bg-gray-50 border border-gray-200">
              <div className="w-12 h-12 mx-auto mb-3 rounded-full bg-gray-200 flex items-center justify-center">
                <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor" className="text-gray-400">
                  <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm1-11a1 1 0 10-2 0v2H7a1 1 0 100 2h2v2a1 1 0 102 0v-2h2a1 1 0 100-2h-2V7z" clipRule="evenodd" />
                </svg>
              </div>
              <p className="text-gray-500 text-sm">Full Bursar Dashboard</p>
              <p className="text-gray-400 text-xs mt-1">Fee collection, invoicing, reconciliation</p>
            </div>
            <div className="p-6 rounded-lg bg-gray-50 border border-gray-200">
              <div className="w-12 h-12 mx-auto mb-3 rounded-full bg-gray-200 flex items-center justify-center">
                <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor" className="text-gray-400">
                  <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm1-11a1 1 0 10-2 0v2H7a1 1 0 100 2h2v2a1 1 0 102 0v-2h2a1 1 0 100-2h-2V7z" clipRule="evenodd" />
                </svg>
              </div>
              <p className="text-gray-500 text-sm">Teacher Mark Entry PWA</p>
              <p className="text-gray-400 text-xs mt-1">Offline-capable assessment entry</p>
            </div>
            <div className="p-6 rounded-lg bg-gray-50 border border-gray-200">
              <div className="w-12 h-12 mx-auto mb-3 rounded-full bg-gray-200 flex items-center justify-center">
                <svg width="24" height="24" viewBox="0 0 20 20" fill="currentColor" className="text-gray-400">
                  <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm1-11a1 1 0 10-2 0v2H7a1 1 0 100 2h2v2a1 1 0 102 0v-2h2a1 1 0 100-2h-2V7z" clipRule="evenodd" />
                </svg>
              </div>
              <p className="text-gray-500 text-sm">Director Analytics</p>
              <p className="text-gray-400 text-xs mt-1">Academic insights & performance trends</p>
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}

// Stat Card Component
function StatCard({ label, value, icon }: { label: string; value: string; icon: React.ReactNode }) {
  return (
    <div className="p-4 rounded-lg bg-white border border-gray-200">
      <div className="flex items-center gap-3">
        <div className="p-2 rounded-lg bg-gray-50">{icon}</div>
        <div>
          <p className="text-sm text-gray-500">{label}</p>
          <p className="font-semibold text-gray-900 truncate">{value}</p>
        </div>
      </div>
    </div>
  );
}

// Action Card Component
function ActionCard({
  label,
  href,
  description,
  icon,
}: {
  label: string;
  href: string;
  description: string;
  icon: React.ReactNode;
}) {
  return (
    <a
      href={href}
      className="p-4 rounded-lg bg-white border border-gray-200 hover:border-blue-300 hover:shadow-md transition-all duration-200"
    >
      <div className="flex items-start gap-3">
        <div className="p-2 rounded-lg bg-blue-50 text-blue-600 flex-shrink-0">{icon}</div>
        <div className="flex-1 min-w-0">
          <h3 className="font-medium text-gray-900">{label}</h3>
          <p className="text-sm text-gray-500 mt-0.5">{description}</p>
        </div>
        <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor" className="text-gray-400 flex-shrink-0 mt-0.5">
          <path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" />
        </svg>
      </div>
    </a>
  );
}