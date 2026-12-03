/**
 * Classes page placeholder - accessible to teacher, headteacher, director, super_admin
 */

'use client';

import { AppShell, PagePlaceholder } from '@/components';

export default function ClassesPage() {
  return (
    <AppShell>
      <PagePlaceholder
        title="Classes & Streams"
        description="Manage classes, streams, and class-teacher assignments"
        icon={
          <svg width="32" height="32" viewBox="0 0 20 20" fill="currentColor" className="text-green-600">
            <path d="M10.394 2.08a1 1 0 00-.788 0l-7 3a1 1 0 000 1.84L5.25 8.051a.999.999 0 01.356-.259l4-1.714a1 1 0 11.788 1.838L7.667 9.088l1.94.831a1 1 0 00.787 0l7-3a1 1 0 000-1.838l-7-3zM3.31 9.397L5 10.12v4.102a8.969 8.969 0 00-1.05-.174 1 1 0 01-.89-.89 11.115 11.115 0 01.25-3.762L3.31 9.397zM9.84 2.533a1 1 0 00-.759.524l-5.5 2.36a1 1 0 000 1.046l5.5 2.36a1 1 0 00.759-.524l1.834-.788 5.5-2.36a1 1 0 000-1.046l-5.5-2.36a1 1 0 00-.759-.524l-1.834.788zM12.5 10.567l1.833-.788a1 1 0 01.759.523l5.5 2.36a1 1 0 010 1.046l-5.5 2.36a1 1 0 01-.759.524L12.5 16.433V10.567z" />
          </svg>
        }
        features={[
          'Class and stream creation (O-Level, A-Level, CBC)',
          'Class teacher assignment',
          'Student promotion and stream transfers',
          'Academic year and term management',
          'Level category configuration',
        ]}
        apiEndpoints={[
          'GET /api/v1/classes',
          'POST /api/v1/classes',
          'GET /api/v1/classes/{id}',
          'PATCH /api/v1/classes/{id}',
          'GET /api/v1/academic-years',
          'GET /api/v1/terms',
        ]}
      />
    </AppShell>
  );
}