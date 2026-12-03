/**
 * Assessments page placeholder - accessible to teacher, headteacher, director, super_admin
 */

'use client';

import { AppShell, PagePlaceholder } from '@/components';

export default function AssessmentsPage() {
  return (
    <AppShell>
      <PagePlaceholder
        title="Assessments & Marks"
        description="Continuous assessment, exam management, and mark entry"
        icon={
          <svg width="32" height="32" viewBox="0 0 20 20" fill="currentColor" className="text-purple-600">
            <path fillRule="evenodd" d="M6 2a2 2 0 00-2 2v12a2 2 0 002 2h8a2 2 0 002-2V7.414A2 2 0 0015.414 6H11a2 2 0 100 4h.586a1 1 0 00.707-.293l5.414-5.414A1 1 0 0018 4.586V4a2 2 0 00-2-2H6z" clipRule="evenodd" />
          </svg>
        }
        features={[
          'Assessment type configuration (CAT, Exam, Project, etc.)',
          'Assessment scheduling per class/subject/term',
          'Mark entry with auto-grading',
          'Batch mark entry for offline sync',
          'Weighted scoring (continuous vs exam)',
          'Grade calculation per grading scheme',
        ]}
        apiEndpoints={[
          'GET /api/v1/assessment-types',
          'POST /api/v1/assessment-types',
          'GET /api/v1/assessments',
          'POST /api/v1/assessments',
          'POST /api/v1/marks',
          'POST /api/v1/marks/batch',
          'GET /api/v1/marks/student/{studentId}',
        ]}
      />
    </AppShell>
  );
}