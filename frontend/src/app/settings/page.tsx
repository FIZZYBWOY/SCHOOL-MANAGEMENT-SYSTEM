/**
 * Settings page placeholder - accessible to director, super_admin, headteacher
 */

'use client';

import { AppShell, PagePlaceholder } from '@/components';

export default function SettingsPage() {
  return (
    <AppShell>
      <PagePlaceholder
        title="Settings"
        description="School configuration, grading schemes, and academic structure"
        icon={
          <svg width="32" height="32" viewBox="0 0 20 20" fill="currentColor" className="text-gray-600">
            <path fillRule="evenodd" d="M11.49 3.17c-.38-1.56-2.6-1.56-2.98 0a1.532 1.532 0 01-2.286.948c-1.372-.836-2.942.734-2.106 2.106.54.886.061 2.042-.947 2.287-1.561.379-1.561 2.6 0 2.978a1.532 1.532 0 01.947 2.287c-.836 1.372.734 2.942 2.106 2.106a1.532 1.532 0 012.287.947c.379 1.561 2.6 1.561 2.978 0a1.533 1.533 0 012.287-.947c1.372.836 2.942-.734 2.106-2.106a1.533 1.533 0 01.947-2.287c1.561-.379 1.561-2.6 0-2.978a1.532 1.532 0 01-.947-2.287c.836-1.372-.734-2.942-2.106-2.106a1.532 1.532 0 01-2.287-.947zM10 13a3 3 0 100-6 3 3 0 000 6z" clipRule="evenodd" />
          </svg>
        }
        features={[
          'School profile and branding',
          'Grading scheme configuration (UNEB CBC, O-Level, A-Level, custom)',
          'Subject management with level categories',
          'Assessment type and weight configuration',
          'Academic year and term management',
          'User role and permission management',
          'Notification provider setup',
        ]}
        apiEndpoints={[
          'GET /api/v1/grading-schemes',
          'POST /api/v1/grading-schemes',
          'GET /api/v1/subjects',
          'POST /api/v1/subjects',
          'GET /api/v1/assessment-types',
          'POST /api/v1/assessment-types',
          'GET /api/v1/academic-years',
          'POST /api/v1/academic-years',
          'GET /api/v1/terms',
          'POST /api/v1/terms',
        ]}
      />
    </AppShell>
  );
}