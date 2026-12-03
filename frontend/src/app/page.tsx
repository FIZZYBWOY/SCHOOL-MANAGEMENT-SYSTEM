/**
 * Main landing page - shows auth status and login form.
 * This is a minimal page to verify the frontend builds and auth works.
 */

'use client';

import { useEffect, useState } from 'react';
import { useAuthStore } from '@/auth/session';
import { useAuth } from '@/auth/AuthProvider';
import { api } from '@/api/client';

export default function HomePage() {
  const { user, role, tenantName, isOnline, initialize, checkHealth } = useAuthStore();
  const { login, logout, refreshUser } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [healthLoading, setHealthLoading] = useState(false);

  // Initialize on mount
  useEffect(() => {
    initialize();
  }, [initialize]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await login(email, password);
      setEmail('');
      setPassword('');
    } catch (err: unknown) {
      const apiError = err as { detail?: string };
      setError(apiError.detail || 'Login failed');
    } finally {
      setLoading(false);
    }
  };

  const handleHealthCheck = async () => {
    setHealthLoading(true);
    try {
      await checkHealth();
    } finally {
      setHealthLoading(false);
    }
  };

  return (
    <div className="container" style={{ paddingTop: '3rem', maxWidth: '600px' }}>
      <h1 style={{ marginBottom: '0.5rem', fontSize: '2rem' }}>SMS Platform</h1>
      <p style={{ color: '#6b7280', marginBottom: '2rem' }}>
        School Management System - Frontend Demo
      </p>

      {/* Connection Status */}
      <div className="card" style={{ marginBottom: '1.5rem' }}>
        <h2 style={{ fontSize: '1.1rem', marginBottom: '1rem' }}>Backend Connection</h2>
        <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', flexWrap: 'wrap' }}>
          <span className={`badge ${isOnline ? 'badge-success' : 'badge-danger'}`}>
            {isOnline ? 'Online' : 'Offline'}
          </span>
          <button
            className="btn btn-secondary"
            onClick={handleHealthCheck}
            disabled={healthLoading}
            style={{ padding: '0.375rem 0.75rem', fontSize: '0.875rem' }}
          >
            {healthLoading ? 'Checking...' : 'Check Health'}
          </button>
        </div>
      </div>

      {/* Auth Status */}
      <div className="card" style={{ marginBottom: '1.5rem' }}>
        <h2 style={{ fontSize: '1.1rem', marginBottom: '1rem' }}>Authentication Status</h2>
        {user ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
            <div><strong>User:</strong> {user.full_name} ({user.email})</div>
            <div><strong>Role:</strong> <span className="badge badge-primary">{role}</span></div>
            <div><strong>Tenant:</strong> {tenantName} ({user.tenant_id})</div>
            <div><strong>User ID:</strong> {user.id}</div>
            <button className="btn btn-danger" onClick={logout} style={{ width: 'fit-content', marginTop: '0.5rem' }}>
              Logout
            </button>
          </div>
        ) : (
          <div style={{ color: '#6b7280' }}>Not authenticated</div>
        )}
      </div>

      {/* Login Form */}
      {!user && (
        <div className="card">
          <h2 style={{ fontSize: '1.1rem', marginBottom: '1rem' }}>Login</h2>
          <form onSubmit={handleLogin}>
            {error && <div className="alert alert-error">{error}</div>}
            <div className="form-group">
              <label className="form-label" htmlFor="email">Email</label>
              <input
                type="email"
                id="email"
                className="form-input"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="director@test.com"
                required
                autoComplete="email"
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
                placeholder="password123"
                required
                autoComplete="current-password"
              />
            </div>
            <button type="submit" className="btn btn-primary" disabled={loading} style={{ width: '100%' }}>
              {loading ? 'Logging in...' : 'Login'}
            </button>
          </form>
        </div>
      )}

      {/* API Base URL Info */}
      <details style={{ marginTop: '2rem', color: '#6b7280', fontSize: '0.875rem' }}>
        <summary>Debug Info</summary>
        <pre style={{ marginTop: '0.5rem', padding: '0.5rem', background: '#f3f4f6', borderRadius: '0.25rem', overflow: 'auto' }}>
          API Base URL: {process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8000/api/v1 (default)'}
        </pre>
      </details>
    </div>
  );
}