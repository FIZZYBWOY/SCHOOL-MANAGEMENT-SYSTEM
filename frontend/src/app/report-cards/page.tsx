/**
 * Report Cards page placeholder - accessible to teacher, headteacher, director, super_admin, parent, student
 */

'use client';

import { AppShell, PagePlaceholder } from '@/components';

export default function ReportCardsPage() {
  return (
    <AppShell>
      <PagePlaceholder
        title="Report Cards"
        description="Generate, publish, and verify QR-coded report cards"
        icon={
          <svg width="32" height="32" viewBox="0 0 20 20" fill="currentColor" className="text-indigo-600">
            <path fillRule="evenodd" d="M4 4a2 2 0 012-2h4.586A2 2 0 0112 2.586L15.414 6A2 2 0 0116 6.414V16a2 2 0 01-2 2H6a2 2 0 01-2-2V4zm2 6a1 1 0 011-1h6a1 1 0 110 2H7a1 1 0 01-1-1zm1 3a1 1 0 100 2h6a1 1 0 100-2H7zm1 3a1 1 0 100 2h3a1 1 0 100-2h-3z" clipRule="evenodd" />
          </svg>
        }
        features={[
          'Bulk report card generation per class/term',
          'Automatic ranking (class & stream)',
          'Mean grade/points calculation',
          'Teacher & headteacher comments',
          'QR code verification tokens',
          'PDF export with school branding',
          'Public verification endpoint',
        ]}
        apiEndpoints={[
          'POST /api/v1/report-cards/generate',
          'POST /api/v1/report-cards/publish',
          'GET /api/v1/report-cards',
          'GET /api/v1/report-cards/{id}',
          'GET /api/v1/report-cards/{id}/pdf',
          'GET /api/v1/report-cards/verify/{token}',
        ]}
      />
    </AppShell>
  );
}