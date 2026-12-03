/**
 * Shared API client for the SMS frontend.
 *
 * Features:
 * - Reads base URL from NEXT_PUBLIC_API_BASE_URL (defaults to http://localhost:8000/api/v1)
 * - Automatically attaches Authorization: Bearer <access_token> when logged in
 * - Handles 401/expired tokens cleanly (triggers refresh, clears session on failure)
 * - Normalizes API error responses to a consistent ApiError shape
 */

import type { LoginRequest, LoginResponse, RefreshTokenRequest, TokenResponse, ApiError } from '@/types';

/** Base API URL from environment, with fallback */
const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8000/api/v1';

/** In-memory token storage (also synced with localStorage for persistence) */
let accessToken: string | null = null;
let refreshToken: string | null = null;

/** Callbacks for auth state changes */
let onAuthChange: ((isAuthenticated: boolean) => void) | null = null;
let onTokenRefresh: ((newAccessToken: string) => void) | null = null;

/**
 * Initialize tokens from localStorage (call once on app startup)
 */
export function initTokensFromStorage(): void {
  if (typeof window !== 'undefined') {
    accessToken = localStorage.getItem('sms_access_token');
    refreshToken = localStorage.getItem('sms_refresh_token');
  }
}

/**
 * Persist tokens to localStorage
 */
function persistTokens(): void {
  if (typeof window !== 'undefined') {
    if (accessToken) {
      localStorage.setItem('sms_access_token', accessToken);
    } else {
      localStorage.removeItem('sms_access_token');
    }
    if (refreshToken) {
      localStorage.setItem('sms_refresh_token', refreshToken);
    } else {
      localStorage.removeItem('sms_refresh_token');
    }
  }
}

/**
 * Clear all tokens and notify listeners
 */
export function clearTokens(): void {
  accessToken = null;
  refreshToken = null;
  persistTokens();
  onAuthChange?.(false);
}

/**
 * Set tokens after successful login/refresh
 */
function setTokens(newAccessToken: string, newRefreshToken: string): void {
  accessToken = newAccessToken;
  refreshToken = newRefreshToken;
  persistTokens();
  onAuthChange?.(true);
}

/**
 * Register a callback for auth state changes
 */
export function subscribeToAuthChanges(callback: (isAuthenticated: boolean) => void): () => void {
  onAuthChange = callback;
  return () => {
    onAuthChange = null;
  };
}

/**
 * Register a callback for successful token refresh
 */
export function subscribeToTokenRefresh(callback: (newAccessToken: string) => void): () => void {
  onTokenRefresh = callback;
  return () => {
    onTokenRefresh = null;
  };
}

/** Get current access token (for use in other modules) */
export function getAccessToken(): string | null {
  return accessToken;
}

/** Get current refresh token */
export function getRefreshToken(): string | null {
  return refreshToken;
}

/** Check if user is currently authenticated (has access token) */
export function isAuthenticated(): boolean {
  return !!accessToken;
}

/**
 * Normalize any response error to a consistent ApiError shape
 */
async function normalizeError(response: Response): Promise<ApiError> {
  let detail = `HTTP ${response.status}: ${response.statusText}`;
  let errors: Record<string, string[]> | undefined;

  try {
    const data = await response.json();
    if (typeof data.detail === 'string') {
      detail = data.detail;
    } else if (Array.isArray(data.detail)) {
      // FastAPI validation errors
      detail = 'Validation error';
      errors = {};
      for (const err of data.detail) {
        const field = err.loc?.join('.') || 'unknown';
        if (!errors[field]) errors[field] = [];
        errors[field].push(err.msg);
      }
    } else if (data.detail) {
      detail = String(data.detail);
    }
  } catch {
    // Non-JSON response, use status text
  }

  return { status: response.status, detail, errors };
}

/**
 * Core fetch wrapper with auth header, error normalization, and token refresh
 */
async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  isRetry = false
): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set('Content-Type', 'application/json');

  if (accessToken) {
    headers.set('Authorization', `Bearer ${accessToken}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  // Handle 401 - try token refresh once
  if (response.status === 401 && !isRetry && refreshToken) {
    const refreshed = await tryRefreshToken();
    if (refreshed) {
      // Retry original request with new token
      return apiFetch<T>(path, options, true);
    }
    // Refresh failed - clear tokens and throw
    clearTokens();
    throw { status: 401, detail: 'Session expired. Please log in again.' } as ApiError;
  }

  if (!response.ok) {
    throw await normalizeError(response);
  }

  // 204 No Content
  if (response.status === 204) {
    return undefined as T;
  }

  return response.json();
}

/**
 * Attempt to refresh the access token using the refresh token
 */
async function tryRefreshToken(): Promise<boolean> {
  if (!refreshToken) return false;

  try {
    const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });

    if (!response.ok) {
      return false;
    }

    const data: TokenResponse = await response.json();
    setTokens(data.access_token, data.refresh_token);
    onTokenRefresh?.(data.access_token);
    return true;
  } catch {
    return false;
  }
}

/**
 * Public API methods
 */

export const api = {
  /** POST /auth/login */
  async login(credentials: LoginRequest): Promise<LoginResponse> {
    const response = await fetch(`${API_BASE_URL}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(credentials),
    });

    if (!response.ok) {
      throw await normalizeError(response);
    }

    const data: LoginResponse = await response.json();
    setTokens(data.access_token, data.refresh_token);
    return data;
  },

  /** POST /auth/refresh */
  async refresh(): Promise<TokenResponse> {
    if (!refreshToken) {
      throw { status: 401, detail: 'No refresh token available' } as ApiError;
    }

    const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });

    if (!response.ok) {
      clearTokens();
      throw await normalizeError(response);
    }

    const data: TokenResponse = await response.json();
    setTokens(data.access_token, data.refresh_token);
    onTokenRefresh?.(data.access_token);
    return data;
  },

  /** GET /auth/me */
  async getMe(): Promise<import('@/types').UserMeResponse> {
    return apiFetch('/auth/me');
  },

  /** GET /health */
  async healthCheck(): Promise<import('@/types').HealthResponse> {
    return apiFetch('/health');
  },

  /** Generic GET */
  get<T>(path: string): Promise<T> {
    return apiFetch<T>(path, { method: 'GET' });
  },

  /** Generic POST */
  post<T>(path: string, body: unknown): Promise<T> {
    return apiFetch<T>(path, { method: 'POST', body: JSON.stringify(body) });
  },

  /** Generic PATCH */
  patch<T>(path: string, body: unknown): Promise<T> {
    return apiFetch<T>(path, { method: 'PATCH', body: JSON.stringify(body) });
  },

  /** Generic DELETE */
  delete<T>(path: string): Promise<T> {
    return apiFetch<T>(path, { method: 'DELETE' });
  },
};

/** Export base URL for reference */
export { API_BASE_URL };