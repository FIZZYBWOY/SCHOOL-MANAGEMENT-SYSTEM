/**
 * Shared API client for the SMS backend.
 *
 * - Base URL is configurable via `window.API_BASE_URL` (e.g. set before
 *   loading scripts) or localStorage key `sms_api_base_url`.
 * - Attaches `Authorization: Bearer <access_token>` when a token is stored.
 * - On a 401 response it attempts a single token refresh via
 *   POST /auth/refresh, then retries the original request once. If refresh
 *   fails, all session state is cleared.
 */

const TOKEN_KEY = 'sms_access_token';
const REFRESH_KEY = 'sms_refresh_token';

// localStorage can throw (SecurityError) when site data is blocked.
export function storageGet(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function storageSet(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* storage unavailable */
  }
}

export function storageRemove(key) {
  try {
    localStorage.removeItem(key);
  } catch {
    /* storage unavailable */
  }
}

export function getApiBaseUrl() {
  return (
    window.API_BASE_URL ||
    storageGet('sms_api_base_url') ||
    'http://localhost:8000/api/v1'
  );
}

export function setApiBaseUrl(url) {
  storageSet('sms_api_base_url', url);
}

export function getAccessToken() {
  return storageGet(TOKEN_KEY);
}

export function getRefreshToken() {
  return storageGet(REFRESH_KEY);
}

export function setTokens(accessToken, refreshToken) {
  storageSet(TOKEN_KEY, accessToken);
  storageSet(REFRESH_KEY, refreshToken);
}

export function clearTokens() {
  storageRemove(TOKEN_KEY);
  storageRemove(REFRESH_KEY);
}

export class ApiError extends Error {
  constructor(message, status, data) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

/**
 * Normalize a FastAPI error body into a human-readable message.
 * FastAPI returns { detail: string | [{msg, loc...}] }.
 */
export function normalizeError(data, fallback = 'Request failed') {
  if (!data) return fallback;
  if (typeof data === 'string') return data;
  if (typeof data.detail === 'string') return data.detail;
  if (Array.isArray(data.detail) && data.detail.length) {
    return data.detail
      .map((d) => {
        const loc = Array.isArray(d.loc) ? d.loc.filter((p) => p !== 'body').join('.') : '';
        return loc ? `${loc}: ${d.msg}` : d.msg;
      })
      .join('; ');
  }
  if (data.message) return data.message;
  if (data.error) return data.error;
  return fallback;
}

async function parseBody(response) {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return { detail: text };
  }
}

let refreshPromise = null;

async function refreshAccessToken() {
  const refreshToken = getRefreshToken();
  if (!refreshToken) return null;

  // Deduplicate concurrent refresh attempts.
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const response = await fetch(`${getApiBaseUrl()}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!response.ok) return null;
      const data = await parseBody(response);
      if (!data || !data.access_token) return null;
      setTokens(data.access_token, data.refresh_token || refreshToken);
      return data.access_token;
    })().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

/**
 * Perform an API request.
 *
 * @param {string} path  Path relative to the API base (e.g. '/auth/login').
 * @param {object} [options]
 * @param {string} [options.method]
 * @param {object} [options.body]   JSON-serialized when present.
 * @param {boolean} [options.auth=true]  Attach bearer token; set false for public endpoints.
 * @param {boolean} [options.retry=true]  Allow one refresh-and-retry on 401.
 * @returns {Promise<any>} Parsed JSON body, or null for empty responses.
 * @throws {ApiError}
 */
export async function apiRequest(path, options = {}) {
  const {
    method = 'GET',
    body,
    auth = true,
    retry = true,
    headers = {},
  } = options;

  const url = `${getApiBaseUrl()}${path.startsWith('/') ? path : `/${path}`}`;

  const requestHeaders = { ...headers };
  if (body !== undefined) {
    requestHeaders['Content-Type'] = 'application/json';
  }
  if (auth) {
    const token = getAccessToken();
    if (token) {
      requestHeaders.Authorization = `Bearer ${token}`;
    }
  }

  let response;
  try {
    response = await fetch(url, {
      method,
      headers: requestHeaders,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    throw new ApiError(
      'Cannot reach the API server. Check that the backend is running.',
      0,
      null,
    );
  }

  // Single refresh-and-retry on 401.
  if (response.status === 401 && auth && retry) {
    const newToken = await refreshAccessToken();
    if (newToken) {
      return apiRequest(path, { ...options, retry: false });
    }
    clearTokens();
  }

  const data = await parseBody(response);

  if (!response.ok) {
    throw new ApiError(
      normalizeError(data, `Request failed with status ${response.status}`),
      response.status,
      data,
    );
  }

  return data;
}

/**
 * Authenticated fetch for binary downloads (e.g. PDF receipts).
 * Returns a Blob on success; throws ApiError on failure. The bearer token
 * is sent via the Authorization header — never in the query string.
 *
 * @param {string} path  Path relative to the API base (e.g. '/ledger/entries/<id>/pdf').
 * @returns {Promise<Blob>}
 */
export async function apiBlob(path) {
  const url = `${getApiBaseUrl()}${path.startsWith('/') ? path : `/${path}`}`;

  const doFetch = async () => {
    const headers = {};
    const token = getAccessToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    return fetch(url, { headers });
  };

  let response;
  try {
    response = await doFetch();
    if (response.status === 401) {
      const newToken = await refreshAccessToken();
      if (newToken) response = await doFetch();
    }
  } catch (err) {
    throw new ApiError(
      'Cannot reach the API server. Check that the backend is running.',
      0,
      null,
    );
  }

  if (!response.ok) {
    const data = await parseBody(response);
    throw new ApiError(
      normalizeError(data, `Request failed with status ${response.status}`),
      response.status,
      data,
    );
  }

  return response.blob();
}

export const api = {
  get: (path, options = {}) => apiRequest(path, { ...options, method: 'GET' }),
  post: (path, body, options = {}) =>
    apiRequest(path, { ...options, method: 'POST', body }),
  put: (path, body, options = {}) =>
    apiRequest(path, { ...options, method: 'PUT', body }),
  patch: (path, body, options = {}) =>
    apiRequest(path, { ...options, method: 'PATCH', body }),
  delete: (path, options = {}) =>
    apiRequest(path, { ...options, method: 'DELETE' }),
};
