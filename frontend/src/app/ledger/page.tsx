/**
 * Ledger page placeholder - accessible to bursar, headteacher, director, super_admin
 */

'use client';

import { AppShell, PagePlaceholder } from '@/components';

export default function LedgerPage() {
  return (
    <AppShell>
      <PagePlaceholder
        title="Ledger Entries"
        description="Double-entry ledger for all financial transactions"
        icon={
          <svg width="32" height="32" viewBox="0 0 20 20" fill="currentColor" className="text-amber-600">
            <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-8-6a.75.75 0 01.75.75v4.5a.75.75 0 01-1.5 0v-4.5A.75.75 0 0110 4zm0 10.5a.75.75 0 01.75.75H16a.75.75 0 010 1.5h-5.25a.75.75 0 01-.75-.75v-1.5a.75.75 0 011.5 0v1.5z" clipRule="evenodd" />
          </svg>
        }
        features={[
          'Immutable double-entry ledger (debit/credit)',
          'Entry types: invoice, payment, bursary, adjustment, reversal',
          'Idempotency via reference_id',
          'Student balance computation (debits - credits)',
          'Audit trail on all mutations',
          'Payment receipt PDF download',
          'Cross-tenant isolation enforced',
        ]}
        apiEndpoints={[
          'GET /api/v1/ledger/student/{studentId}',
          'GET /api/v1/ledger/invoice/{invoiceId}',
          'POST /api/v1/ledger/payment',
          'POST /api/v1/ledger/bursary',
          'POST /api/v1/ledger/adjustment',
          'POST /api/v1/ledger/reversal',
          'GET /api/v1/ledger/student/{studentId}/balance',
          'GET /api/v1/ledger/entries/{entryId}/pdf',
        ]}
      />
    </AppShell>
  );
}