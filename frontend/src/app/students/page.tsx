/**
 * Students page placeholder - accessible to teacher, headteacher, director, super_admin, bursar
 */

'use client';

import { AppShell, PagePlaceholder } from '@/components';

export default function StudentsPage() {
  return (
    <AppShell>
      <PagePlaceholder
        title="Students"
        description="Student enrollment, management, and academic records"
        icon={
          <svg width="32" height="32" viewBox="0 0 20 20" fill="currentColor" className="text-blue-600">
            <path d="M9 6a3 3 0 11-6 0 3 3 0 016 0zM17 6a3 3 0 11-6 0 3 3 0 016 0zM12.93 17c.046-.327.07-.66.07-1a6.97 6.97 0 00-1.5-4.33A5 5 0 0119 16v1h-6.07zM6 11a5 5 0 015 5v1H1v-1a5 5 0 015-5z" />
          </svg>
        }
        features={[
          'Student enrollment and admission',
          'Guardian linking and contact management',
          'Academic history and promotion tracking',
          'Bulk CSV import with validation',
          'Class/stream assignment',
          'Attendance records',
        ]}
        apiEndpoints={[
          'GET /api/v1/students',
          'POST /api/v1/students',
          'GET /api/v1/students/{id}',
          'PATCH /api/v1/students/{id}',
          'POST /api/v1/students/import',
        ]}
      />
    </AppShell>
  );
}