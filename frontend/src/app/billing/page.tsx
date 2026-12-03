/**
 * Billing page placeholder - accessible to bursar, headteacher, director, super_admin, parent
 */

'use client';

import { AppShell, PagePlaceholder } from '@/components';

export default function BillingPage() {
  return (
    <AppShell>
      <PagePlaceholder
        title="Billing & Fees"
        description="Fee structures, invoicing, and payment management"
        icon={
          <svg width="32" height="32" viewBox="0 0 20 20" fill="currentColor" className="text-emerald-600">
            <path fillRule="evenodd" d="M4 4a2 2 0 00-2 2v1h16V6a2 2 0 00-2-2H4zm0 3h16v10a2 2 0 01-2 2H6a2 2 0 01-2-2V7z" clipRule="evenodd" />
          </svg>
        }
        features={[
          'Fee structure configuration (boarding/day, level-based)',
          'Automatic invoice generation per term',
          'Payment recording (cash, mobile money, bank)',
          'Bursary/discount management',
          'Payment receipt PDF generation',
          'Fee balance tracking per student',
          'Bulk fee reminders (WhatsApp/SMS)',
        ]}
        apiEndpoints={[
          'GET /api/v1/fee-structures',
          'POST /api/v1/fee-structures',
          'GET /api/v1/invoices',
          'POST /api/v1/invoices/generate',
          'POST /api/v1/ledger/payment',
          'POST /api/v1/ledger/bursary',
          'GET /api/v1/ledger/student/{studentId}/balance',
          'GET /api/v1/ledger/entries/{entryId}/pdf',
        ]}
      />
    </AppShell>
  );
}