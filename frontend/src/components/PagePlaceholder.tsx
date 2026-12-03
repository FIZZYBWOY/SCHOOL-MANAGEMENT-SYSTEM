/**
 * Reusable placeholder page component for upcoming features.
 * Displays feature overview, API endpoints, and implementation status.
 */

import Link from 'next/link';

interface PagePlaceholderProps {
  title: string;
  description: string;
  icon: React.ReactNode;
  features: string[];
  apiEndpoints: string[];
}

export function PagePlaceholder({
  title,
  description,
  icon,
  features,
  apiEndpoints,
}: PagePlaceholderProps) {
  return (
    <div className="space-y-8 max-w-5xl">
      {/* Header */}
      <div>
        <div className="flex items-center gap-4 mb-4">
          <div className="p-3 rounded-xl bg-gray-100">{icon}</div>
          <div>
            <h1 className="text-2xl sm:text-3xl font-bold text-gray-900">{title}</h1>
            <p className="text-gray-600 mt-1">{description}</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span className="badge badge-warning">Placeholder</span>
          <span className="text-sm text-gray-500">Implementation pending — Phase 2B+</span>
        </div>
      </div>

      {/* Features Grid */}
      <div>
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Planned Features</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {features.map((feature, index) => (
            <div key={index} className="p-4 rounded-lg bg-white border border-gray-200 hover:border-blue-200 transition-colors">
              <div className="flex items-start gap-3">
                <div className="p-2 rounded-lg bg-green-50 text-green-600 flex-shrink-0 mt-0.5">
                  <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
                    <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
                  </svg>
                </div>
                <p className="text-sm text-gray-700">{feature}</p>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* API Endpoints */}
      <div>
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Backend API Endpoints</h2>
        <div className="bg-gray-900 rounded-lg p-4 overflow-x-auto">
          <pre className="text-gray-100 text-sm font-mono leading-relaxed">
            {apiEndpoints.map((endpoint, index) => (
              <div key={index} style={{ whiteSpace: 'pre-wrap' }}>
                {endpoint}
              </div>
            ))}
          </pre>
        </div>
      </div>

      {/* Quick Navigation */}
      <div className="border-t border-gray-200 pt-6">
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Quick Navigation</h2>
        <div className="flex flex-wrap gap-3">
          <Link
            href="/dashboard"
            className="btn btn-primary"
          >
            ← Back to Dashboard
          </Link>
          <Link
            href="/api/docs"
            className="btn btn-secondary"
            target="_blank"
            rel="noopener noreferrer"
          >
            View API Docs
          </Link>
        </div>
      </div>

      {/* Implementation Notes */}
      <details className="mt-8 border border-gray-200 rounded-lg bg-gray-50">
        <summary className="p-4 cursor-pointer font-medium text-gray-900">
          Implementation Notes
        </summary>
        <div className="px-4 pb-4 text-sm text-gray-600 space-y-2">
          <p>This page is a placeholder for the <strong>{title}</strong> module. The backend API endpoints are already implemented and tested.</p>
          <p>Frontend implementation will include:</p>
          <ul className="list-disc list-inside space-y-1 ml-4">
            <li>Data tables with sorting, filtering, and pagination</li>
            <li>Create/edit modal forms with validation</li>
            <li>Bulk operations (import, export, delete)</li>
            <li>Real-time updates via WebSocket/SSE where applicable</li>
            <li>Role-based UI adaptations (read-only for lower roles)</li>
            <li>Offline-capable forms for teacher mark entry (PWA)</li>
            <li>PDF export integration for report cards and receipts</li>
          </ul>
        </div>
      </details>
    </div>
  );
}