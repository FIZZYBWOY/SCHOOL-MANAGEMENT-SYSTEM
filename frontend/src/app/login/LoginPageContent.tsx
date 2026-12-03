/**
 * Login page content - separated to allow Suspense boundary for useSearchParams.
 */

'use client';

import { useState, useEffect } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { useAuthStore } from '@/auth/session';
import { useAuth } from '@/auth/AuthProvider';
import type { ApiError } from '@/types';

// Demo accounts seeded in the backend
const DEMO_ACCOUNTS = [
  { email: 'director@kinaawa.ac.ug', role: 'Director', label: 'Director' },
  { email: 'bursar@kinaawa.ac.ug', role: 'Bursar', label: 'Bursar' },
  { email: 'headteacher@kinaawa.ac.ug', role: 'Headteacher', label: 'Headteacher' },
  { email: 'teacher@kinaawa.ac.ug', role: 'Teacher', label: 'Teacher' },
] as const;

export function LoginPageContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { user, initialize } = useAuthStore();
  const { login } = useAuth();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [showDemoAccounts, setShowDemoAccounts] = useState(false);

  // Redirect if already authenticated
  useEffect(() => {
    if (user) {
      router.push('/dashboard');
    }
  }, [user, router]);

  // Initialize auth on mount
  useEffect(() => {
    initialize();
  }, [initialize]);

  // Handle demo account quick-fill
  const fillDemoAccount = (demoEmail: string) => {
    setEmail(demoEmail);
    setPassword('password123');
    setError(null);
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      await login(email, password);
      // Get redirect target from query param or default to dashboard
      const redirectTo = searchParams.get('redirect') || '/dashboard';
      router.push(redirectTo);
      router.refresh();
    } catch (err: unknown) {
      const apiError = err as ApiError;
      // Display field-level errors if present
      if (apiError.errors && Object.keys(apiError.errors).length > 0) {
        const fieldErrors = Object.entries(apiError.errors)
          .map(([field, messages]) => `${field}: ${messages.join(', ')}`)
          .join('; ');
        setError(`${apiError.detail} (${fieldErrors})`);
      } else {
        setError(apiError.detail || 'Login failed. Please check your credentials.');
      }
    } finally {
      setLoading(false);
    }
  };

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
        {/* Header */}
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
          <p style={{ color: '#64748b', fontSize: '0.9375rem' }}>
            Sign in to access your dashboard
          </p>
        </div>

        {/* Error Display */}
        {error && (
          <div
            className="alert alert-error"
            style={{
              marginBottom: '1.5rem',
              display: 'flex',
              alignItems: 'flex-start',
              gap: '0.5rem',
            }}
            role="alert"
          >
            <svg
              width="20"
              height="20"
              viewBox="0 0 20 20"
              fill="currentColor"
              style={{ flexShrink: 0, marginTop: '0.125rem' }}
            >
              <path
                fillRule="evenodd"
                d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z"
                clipRule="evenodd"
              />
            </svg>
            <span style={{ fontSize: '0.875rem' }}>{error}</span>
          </div>
        )}

        {/* Login Form */}
        <form onSubmit={handleLogin}>
          <div className="form-group">
            <label className="form-label" htmlFor="email">
              Email Address
            </label>
            <input
              type="email"
              id="email"
              className="form-input"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@school.ug"
              required
              autoComplete="email"
              autoFocus
              disabled={loading}
            />
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="password">Password</label>
            <input
              type="password"
              id="password"
              className="form-input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              required
              autoComplete="current-password"
              disabled={loading}
            />
          </div>

          <button
            type="submit"
            className="btn btn-primary"
            disabled={loading}
            style={{ width: '100%', padding: '0.75rem 1rem', fontSize: '1rem' }}
          >
            {loading ? (
              <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.5rem' }}>
                <svg
                  className="animate-spin"
                  width="20"
                  height="20"
                  viewBox="0 0 24 24"
                  fill="none"
                  xmlns="http://www.w3.org/2000/svg"
                >
                  <circle
                    cx="12"
                    cy="12"
                    r="10"
                    stroke="currentColor"
                    strokeWidth="3"
                    strokeOpacity="0.25"
                  />
                  <path
                    fill="currentColor"
                    d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                  />
                </svg>
                Signing in...
              </span>
            ) : (
              'Sign In'
            )}
          </button>
        </form>

        {/* Demo Accounts Quick Fill */}
        <details
          style={{ marginTop: '1.5rem' }}
          open={showDemoAccounts}
          onToggle={() => setShowDemoAccounts(!showDemoAccounts)}
        >
          <summary
            style={{
              cursor: 'pointer',
              color: '#64748b',
              fontSize: '0.875rem',
              padding: '0.5rem 0',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '0.375rem',
            }}
          >
            <span>Demo Accounts (click to fill)</span>
            <svg
              width="16"
              height="16"
              viewBox="0 0 20 20"
              fill="currentColor"
              style={{
                transition: 'transform 0.2s',
                transform: showDemoAccounts ? 'rotate(180deg)' : 'rotate(0deg)',
              }}
            >
              <path
                fillRule="evenodd"
                d="M5.23 7.21a.75.75 0 011.06.02L10 11.168l3.71-3.938a.75.75 0 111.08 1.04l-4.25 4.5a.75.75 0 01-1.08 0l-4.25-4.5a.75.75 0 01.02-1.06z"
                clipRule="evenodd"
              />
            </svg>
          </summary>
          {showDemoAccounts && (
            <div style={{ marginTop: '0.75rem', display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  type="button"
                  key={account.email}
                  onClick={() => fillDemoAccount(account.email)}
                  disabled={loading}
                  className="btn btn-secondary"
                  style={{
                    justifyContent: 'space-between',
                    padding: '0.625rem 0.875rem',
                    fontSize: '0.875rem',
                  }}
                >
                  <span>{account.label}</span>
                  <span
                    style={{
                      fontSize: '0.75rem',
                      color: '#94a3b8',
                      fontFamily: 'monospace',
                    }}
                  >
                    {account.email}
                  </span>
                </button>
              ))}
              <p style={{ fontSize: '0.75rem', color: '#94a3b8', textAlign: 'center', marginTop: '0.25rem' }}>
                Default password: <code>password123</code>
              </p>
            </div>
          )}
        </details>

        {/* Footer */}
        <div style={{ marginTop: '2rem', textAlign: 'center', fontSize: '0.8125rem', color: '#94a3b8' }}>
          <p>SMS Platform v1.0.0</p>
        </div>
      </div>
    </div>
  );
}