/**
 * Role-aware application shell for authenticated users.
 * Features:
 * - School/tenant badge, logged-in user name/email, role badge, logout button
 * - Navigation items filtered by role with placeholder routes
 * - Responsive sidebar with mobile drawer
 */

'use client';

import { useState, ReactNode } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useAuthStore } from '@/auth/session';
import { useAuth } from '@/auth/AuthProvider';
import type { UserRole } from '@/types';

// Navigation item definition
interface NavItem {
  label: string;
  href: string;
  icon: ReactNode;
  roles?: UserRole[]; // If undefined, visible to all authenticated roles
  badge?: string; // Optional badge text (e.g., "New", "Beta")
}

// Role-based navigation configuration
const NAV_ITEMS: NavItem[] = [
  // Dashboard - visible to all authenticated users
  {
    label: 'Dashboard',
    href: '/dashboard',
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
        <path d="M10.707 2.293a1 1 0 00-1.414 0l-7 7a1 1 0 001.414 1.414L4 10.414V17a1 1 0 001 1h2a1 1 0 001-1v-2a1 1 0 011-1h2a1 1 0 011 1v2a1 1 0 001 1h2a1 1 0 001-1v-6.586l.293.293a1 1 0 001.414-1.414l-7-7z" />
      </svg>
    ),
  },
  // Students - teacher, headteacher, director, super_admin, bursar
  {
    label: 'Students',
    href: '/students',
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
        <path d="M9 6a3 3 0 11-6 0 3 3 0 016 0zM17 6a3 3 0 11-6 0 3 3 0 016 0zM12.93 17c.046-.327.07-.66.07-1a6.97 6.97 0 00-1.5-4.33A5 5 0 0119 16v1h-6.07zM6 11a5 5 0 015 5v1H1v-1a5 5 0 015-5z" />
      </svg>
    ),
    roles: ['teacher', 'headteacher', 'director', 'super_admin', 'bursar'],
  },
  // Classes/Streams - teacher, headteacher, director, super_admin
  {
    label: 'Classes',
    href: '/classes',
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
        <path d="M10.394 2.08a1 1 0 00-.788 0l-7 3a1 1 0 000 1.84L5.25 8.051a.999.999 0 01.356-.259l4-1.714a1 1 0 11.788 1.838L7.667 9.088l1.94.831a1 1 0 00.787 0l7-3a1 1 0 000-1.838l-7-3zM3.31 9.397L5 10.12v4.102a8.969 8.969 0 00-1.05-.174 1 1 0 01-.89-.89 11.115 11.115 0 01.25-3.762L3.31 9.397zM9.84 2.533a1 1 0 00-.759.524l-5.5 2.36a1 1 0 000 1.046l5.5 2.36a1 1 0 00.759-.524l1.834-.788 5.5-2.36a1 1 0 000-1.046l-5.5-2.36a1 1 0 00-.759-.524l-1.834.788zM12.5 10.567l1.833-.788a1 1 0 01.759.523l5.5 2.36a1 1 0 010 1.046l-5.5 2.36a1 1 0 01-.759.524L12.5 16.433V10.567z" />
      </svg>
    ),
    roles: ['teacher', 'headteacher', 'director', 'super_admin'],
  },
  // Assessments & Marks - teacher, headteacher, director, super_admin
  {
    label: 'Assessments',
    href: '/assessments',
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
        <path fillRule="evenodd" d="M6 2a2 2 0 00-2 2v12a2 2 0 002 2h8a2 2 0 002-2V7.414A2 2 0 0015.414 6H11a2 2 0 100 4h.586a1 1 0 00.707-.293l5.414-5.414A1 1 0 0018 4.586V4a2 2 0 00-2-2H6z" clipRule="evenodd" />
      </svg>
    ),
    roles: ['teacher', 'headteacher', 'director', 'super_admin'],
  },
  // Report Cards - teacher, headteacher, director, super_admin, parent, student
  {
    label: 'Report Cards',
    href: '/report-cards',
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
        <path fillRule="evenodd" d="M4 4a2 2 0 012-2h4.586A2 2 0 0112 2.586L15.414 6A2 2 0 0116 6.414V16a2 2 0 01-2 2H6a2 2 0 01-2-2V4zm2 6a1 1 0 011-1h6a1 1 0 110 2H7a1 1 0 01-1-1zm1 3a1 1 0 100 2h6a1 1 0 100-2H7zm1 3a1 1 0 100 2h3a1 1 0 100-2h-3z" clipRule="evenodd" />
      </svg>
    ),
    roles: ['teacher', 'headteacher', 'director', 'super_admin', 'parent', 'student'],
  },
  // Fees & Billing - bursar, headteacher, director, super_admin, parent
  {
    label: 'Billing',
    href: '/billing',
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
        <path fillRule="evenodd" d="M4 4a2 2 0 00-2 2v1h16V6a2 2 0 00-2-2H4zm0 3h16v10a2 2 0 01-2 2H6a2 2 0 01-2-2V7z" clipRule="evenodd" />
      </svg>
    ),
    roles: ['bursar', 'headteacher', 'director', 'super_admin', 'parent'],
    badge: 'Bursar',
  },
  // Ledger - bursar, headteacher, director, super_admin
  {
    label: 'Ledger',
    href: '/ledger',
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
        <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-8-6a.75.75 0 01.75.75v4.5a.75.75 0 01-1.5 0v-4.5A.75.75 0 0110 4zm0 10.5a.75.75 0 01.75.75H16a.75.75 0 010 1.5h-5.25a.75.75 0 01-.75-.75v-1.5a.75.75 0 011.5 0v1.5z" clipRule="evenodd" />
      </svg>
    ),
    roles: ['bursar', 'headteacher', 'director', 'super_admin'],
  },
  // Notifications - bursar, headteacher, director, super_admin
  {
    label: 'Notifications',
    href: '/notifications',
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
        <path fillRule="evenodd" d="M18 11.5a.75.75 0 01-.75.75h-1.87l-1.92 3.05a.75.75 0 11-1.2-.76l1.5-2.38H8.75l-1.5 2.38a.75.75 0 11-1.2-.76l1.92-3.05H2.75A.75.75 0 012 11.5v-1c0-.653.26-1.256.687-1.683l7.157-3.58a.75.75 0 011.126 0l7.157 3.58A3.75 3.75 0 0118 10.5v1zM8.25 15a.75.75 0 01-.75-.75v-1.5a2.25 2.25 0 114.5 0v1.5a.75.75 0 01-1.5 0v-1.5a.75.75 0 01-1.5 0v1.5a.75.75 0 01-.75.75z" clipRule="evenodd" />
      </svg>
    ),
    roles: ['bursar', 'headteacher', 'director', 'super_admin'],
  },
  // Settings - director, super_admin, headteacher
  {
    label: 'Settings',
    href: '/settings',
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
        <path fillRule="evenodd" d="M11.49 3.17c-.38-1.56-2.6-1.56-2.98 0a1.532 1.532 0 01-2.286.948c-1.372-.836-2.942.734-2.106 2.106.54.886.061 2.042-.947 2.287-1.561.379-1.561 2.6 0 2.978a1.532 1.532 0 01.947 2.287c-.836 1.372.734 2.942 2.106 2.106a1.532 1.532 0 012.287.947c.379 1.561 2.6 1.561 2.978 0a1.533 1.533 0 012.287-.947c1.372.836 2.942-.734 2.106-2.106a1.533 1.533 0 01.947-2.287c1.561-.379 1.561-2.6 0-2.978a1.532 1.532 0 01-.947-2.287c.836-1.372-.734-2.942-2.106-2.106a1.532 1.532 0 01-2.287-.947zM10 13a3 3 0 100-6 3 3 0 000 6z" clipRule="evenodd" />
      </svg>
    ),
    roles: ['director', 'super_admin', 'headteacher'],
  },
  // Admin - super_admin only
  {
    label: 'Admin',
    href: '/admin',
    icon: (
      <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
        <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm1-11a1 1 0 10-2 0v2H7a1 1 0 100 2h2v2a1 1 0 102 0v-2h2a1 1 0 100-2h-2V7z" clipRule="evenodd" />
      </svg>
    ),
    roles: ['super_admin'],
    badge: 'Admin',
  },
];

// Role display labels
const ROLE_LABELS: Record<UserRole, string> = {
  super_admin: 'Super Admin',
  director: 'Director',
  headteacher: 'Headteacher',
  bursar: 'Bursar',
  teacher: 'Teacher',
  parent: 'Parent',
  student: 'Student',
};

// Role badge styles
const ROLE_BADGE_STYLES: Record<UserRole, string> = {
  super_admin: 'badge-danger',
  director: 'badge-primary',
  headteacher: 'badge-warning',
  bursar: 'badge-success',
  teacher: 'badge-primary',
  parent: 'badge-gray',
  student: 'badge-gray',
};

interface AppShellProps {
  children: ReactNode;
}

/**
 * Check if a nav item should be visible for the current user's role
 */
function isNavItemVisible(item: NavItem, userRole: UserRole | null): boolean {
  if (!userRole) return false;
  if (!item.roles) return true;
  return item.roles.includes(userRole);
}

export function AppShell({ children }: AppShellProps) {
  const { user, role, tenantName } = useAuthStore();
  const { logout } = useAuth();
  const pathname = usePathname();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  // Filter navigation items by role
  const visibleNavItems = NAV_ITEMS.filter((item) => isNavItemVisible(item, role));

  // Handle logout
  const handleLogout = () => {
    logout();
    setSidebarOpen(false);
  };

  if (!user) {
    return null; // Should not render if not authenticated (handled by route guard)
  }

  return (
    <div style={{ minHeight: '100vh', display: 'flex', background: '#f8fafc' }}>
      {/* Mobile sidebar overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 w-64 bg-white border-r border-gray-200 transform transition-transform duration-200 ease-in-out lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
        style={{ boxShadow: '0 4px 6px -1px rgba(0, 0, 0, 0.1)' }}
        aria-label="Main navigation"
      >
        <div className="flex flex-col h-full">
          {/* Header */}
          <div className="flex items-center justify-between h-16 px-4 border-b border-gray-200">
            <div className="flex items-center gap-2">
              <div
                className="flex items-center justify-center w-8 h-8 rounded-lg bg-blue-600 text-white font-bold text-sm"
              >
                SMS
              </div>
              <span className="font-semibold text-gray-900 truncate">{tenantName || 'SMS Platform'}</span>
            </div>
            <button
              onClick={() => setSidebarOpen(false)}
              className="lg:hidden p-2 rounded-lg text-gray-500 hover:bg-gray-100 hover:text-gray-700"
              aria-label="Close sidebar"
            >
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M18 6L6 18M6 6l12 12" />
              </svg>
            </button>
          </div>

          {/* User Info */}
          <div className="px-4 py-3 border-b border-gray-100">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-full bg-blue-100 flex items-center justify-center">
                <span className="text-blue-700 font-semibold text-lg">
                  {user.full_name.charAt(0).toUpperCase()}
                </span>
              </div>
              <div className="flex-1 min-w-0">
                <p className="font-medium text-gray-900 truncate">{user.full_name}</p>
                <p className="text-sm text-gray-500 truncate">{user.email}</p>
              </div>
            </div>
            <div className="mt-2 flex items-center gap-2">
              <span className={`badge ${ROLE_BADGE_STYLES[role as UserRole] || 'badge-gray'}`}>
                {ROLE_LABELS[role as UserRole] || role}
              </span>
            </div>
          </div>

          {/* Navigation */}
          <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto" aria-label="Main navigation">
            {visibleNavItems.map((item) => {
              const isActive = pathname === item.href || pathname.startsWith(item.href + '/');
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                    isActive
                      ? 'bg-blue-50 text-blue-700'
                      : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900'
                  }`}
                  aria-current={isActive ? 'page' : undefined}
                  onClick={() => setSidebarOpen(false)}
                >
                  <span className={`flex-shrink-0 ${isActive ? 'text-blue-600' : 'text-gray-400'}`}>
                    {item.icon}
                  </span>
                  <span className="truncate">{item.label}</span>
                  {item.badge && (
                    <span className="ml-auto text-xs px-2 py-0.5 rounded-full bg-gray-100 text-gray-600">
                      {item.badge}
                    </span>
                  )}
                </Link>
              );
            })}
          </nav>

          {/* Footer / Logout */}
          <div className="p-3 border-t border-gray-100">
            <button
              onClick={handleLogout}
              className="flex items-center gap-3 w-full px-3 py-2.5 rounded-lg text-sm font-medium text-gray-600 hover:bg-gray-100 hover:text-gray-900 transition-colors"
            >
              <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor" className="text-gray-400">
                <path fillRule="evenodd" d="M3 3a1 1 0 00-1 1v12a1 1 0 102 0V4a1 1 0 00-1-1zm10.293 9.293a1 1 0 001.414 1.414l3-3a1 1 0 000-1.414l-3-3a1 1 0 10-1.414 1.414L14.586 9H7a1 1 0 100 2h7.586l-1.293 1.293z" clipRule="evenodd" />
              </svg>
              Sign Out
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0 lg:ml-0">
        {/* Top Bar */}
        <header className="sticky top-0 z-30 bg-white border-b border-gray-200">
          <div className="flex items-center justify-between h-16 px-4 sm:px-6 lg:px-8">
            <div className="flex items-center gap-4">
              <button
                onClick={() => setSidebarOpen(true)}
                className="lg:hidden p-2 rounded-lg text-gray-500 hover:bg-gray-100 hover:text-gray-700"
                aria-label="Open sidebar"
              >
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M3 12h18M3 6h18M3 18h18" />
                </svg>
              </button>
              <h1 className="text-xl font-semibold text-gray-900 hidden sm:block">
                {tenantName || 'SMS Platform'}
              </h1>
            </div>

            <div className="flex items-center gap-4">
              {/* Quick user info in top bar (desktop) */}
              <div className="hidden md:flex items-center gap-3 px-3 py-1.5 rounded-lg bg-gray-50">
                <span className={`badge ${ROLE_BADGE_STYLES[role as UserRole] || 'badge-gray'}`}>
                  {ROLE_LABELS[role as UserRole] || role}
                </span>
                <span className="text-sm text-gray-600">{user.full_name}</span>
              </div>
              <button
                onClick={handleLogout}
                className="p-2 rounded-lg text-gray-500 hover:bg-gray-100 hover:text-gray-700"
                aria-label="Sign out"
              >
                <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M3 3a1 1 0 00-1 1v12a1 1 0 102 0V4a1 1 0 00-1-1zm10.293 9.293a1 1 0 001.414 1.414l3-3a1 1 0 000-1.414l-3-3a1 1 0 10-1.414 1.414L14.586 9H7a1 1 0 100 2h7.586l-1.293 1.293z" clipRule="evenodd" />
                </svg>
              </button>
            </div>
          </div>
        </header>

        {/* Page Content */}
        <main className="flex-1 p-4 sm:p-6 lg:p-8">
          {children}
        </main>
      </div>
    </div>
  );
}