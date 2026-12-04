/**
 * Session and authentication state management.
 *
 * Persists access token, refresh token, and user profile in localStorage.
 * Session keys:
 *   sms_access_token, sms_refresh_token, sms_user
 */

import { api, clearTokens, setTokens, storageGet, storageRemove, storageSet } from './api.js';

const USER_KEY = 'sms_user';

export const SESSION_KEYS = [USER_KEY]; // token keys are cleared via clearTokens()

export function getStoredUser() {
  try {
    const raw = storageGet(USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function getSession() {
  const user = getStoredUser();
  const accessToken = storageGet('sms_access_token');
  const refreshToken = storageGet('sms_refresh_token');
  if (!user || (!accessToken && !refreshToken)) return null;
  return { user, accessToken, refreshToken };
}

export function isAuthenticated() {
  return getSession() !== null;
}

export function saveSession(loginResponse) {
  setTokens(loginResponse.access_token, loginResponse.refresh_token);
  if (loginResponse.user) {
    storageSet(USER_KEY, JSON.stringify(loginResponse.user));
  }
}

export function clearSession() {
  clearTokens();
  storageRemove(USER_KEY);
}

/**
 * Log in with email + password.
 * @returns {Promise<object>} The user profile from the login response.
 */
export async function login(email, password) {
  const data = await api.post(
    '/auth/login',
    { email, password },
    { auth: false },
  );
  saveSession(data);
  return data.user;
}

/**
 * Fetch the current user profile from the backend and refresh local state.
 */
export async function fetchCurrentUser() {
  const user = await api.get('/auth/me');
  storageSet(USER_KEY, JSON.stringify(user));
  return user;
}

export function logout() {
  clearSession();
}

export function getRole() {
  const session = getSession();
  return session ? session.user.role : null;
}
