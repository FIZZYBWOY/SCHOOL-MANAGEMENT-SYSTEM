/**
 * Admin page placeholder - accessible to super_admin only
 */

'use client';

import { AppShell, PagePlaceholder } from '@/components';

export default function AdminPage() {
  return (
    <AppShell>
      <PagePlaceholder
        title="System Administration"
        description="Multi-tenant management, system health, and global settings"
        icon={
          <svg width="32" height="32" viewBox="0 0 20 20" fill="currentColor" className="text-red-600">
            <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm1-11a1 1 0 10-2 0v2H7a1 1 0 100 2h2v2a1 1 0 102 0v-2h2a1 1 0 100-2h-2V7z" clipRule="evenodd" />
          </svg>
        }
        features={[
          'Tenant (school) creation and management',
          'Global system configuration',
          'Cross-tenant analytics and reporting',
          'System health monitoring',
          'Audit log aggregation',
          'Database migration management',
          'Backup and restore operations',
        ]}
        apiEndpoints={[
          'GET /api/v1/admin/tenants',
          'POST /api/v1/admin/tenants',
          'GET /api/v1/admin/health',
          'GET /api/v1/admin/audit-logs',
          'GET /api/v1/admin/stats',
        ]}
      />
    </AppShell>
  );
}