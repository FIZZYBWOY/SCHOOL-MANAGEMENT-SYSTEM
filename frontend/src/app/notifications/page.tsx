/**
 * Notifications page placeholder - accessible to bursar, headteacher, director, super_admin
 */

'use client';

import { AppShell, PagePlaceholder } from '@/components';

export default function NotificationsPage() {
  return (
    <AppShell>
      <PagePlaceholder
        title="Notifications"
        description="WhatsApp, SMS, and in-app notification management"
        icon={
          <svg width="32" height="32" viewBox="0 0 20 20" fill="currentColor" className="text-orange-600">
            <path fillRule="evenodd" d="M18 11.5a.75.75 0 01-.75.75h-1.87l-1.92 3.05a.75.75 0 11-1.2-.76l1.5-2.38H8.75l-1.5 2.38a.75.75 0 11-1.2-.76l1.92-3.05H2.75A.75.75 0 012 11.5v-1c0-.653.26-1.256.687-1.683l7.157-3.58a.75.75 0 011.126 0l7.157 3.58A3.75 3.75 0 0118 10.5v1zM8.25 15a.75.75 0 01-.75-.75v-1.5a2.25 2.25 0 114.5 0v1.5a.75.75 0 01-1.5 0v-1.5a.75.75 0 01-1.5 0v1.5a.75.75 0 01-.75.75z" clipRule="evenodd" />
          </svg>
        }
        features={[
          'Notification templates (fee reminders, report cards, announcements)',
          'Multi-channel delivery (WhatsApp, SMS, in-app, email)',
          'Idempotent dispatch with deduplication',
          'Automatic triggers (payment received, report card published)',
          'Bulk fee reminders for outstanding balances',
          'Delivery logs with status tracking',
          'Provider configuration (AfricasTalking, MTN, Airtel)',
        ]}
        apiEndpoints={[
          'GET /api/v1/notifications/templates',
          'POST /api/v1/notifications/templates',
          'POST /api/v1/notifications/send',
          'POST /api/v1/notifications/bulk-fee-reminders',
          'GET /api/v1/notifications/logs',
          'GET /api/v1/notifications/providers',
        ]}
      />
    </AppShell>
  );
}