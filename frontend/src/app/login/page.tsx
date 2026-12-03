/**
 * Login page with Suspense boundary for useSearchParams.
 */

import { Suspense } from 'react';
import { LoginPageContent } from './LoginPageContent';

export default function LoginPage() {
  return (
    <Suspense fallback={<LoginSkeleton />}>
      <LoginPageContent />
    </Suspense>
  );
}

function LoginSkeleton() {
  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '2rem',
        background: 'linear-gradient(135deg, #f8fafc 0%, #e2e8f0 100%)',
      }}
    >
      <div className="card" style={{ width: '100%', maxWidth: '420px' }}>
        <div style={{ textAlign: 'center', marginBottom: '2rem' }}>
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              width: '64px',
              height: '64px',
              borderRadius: '16px',
              background: 'linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%)',
              marginBottom: '1rem',
              color: 'white',
              fontSize: '1.5rem',
              fontWeight: 700,
            }}
          >
            SMS
          </div>
          <h1 style={{ fontSize: '1.75rem', fontWeight: 700, color: '#1e293b', marginBottom: '0.25rem' }}>
            School Management System
          </h1>
        </div>
        <div className="animate-pulse space-y-4">
          <div style={{ height: '1rem', background: '#e2e8f0', borderRadius: '0.25rem', width: '60%', margin: '0 auto' }} />
          <div style={{ height: '1rem', background: '#e2e8f0', borderRadius: '0.25rem', width: '80%', margin: '0 auto' }} />
          <div style={{ height: '2.5rem', background: '#e2e8f0', borderRadius: '0.375rem', marginTop: '1rem' }} />
        </div>
      </div>
    </div>
  );
}