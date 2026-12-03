/**
 * Lightweight auth/session store using Zustand.
 *
 * Holds:
 * - Token state (access/refresh tokens managed by api client)
 * - Current user/role info
 * - Backend connection/health check helper
 */

import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import type { UserMeResponse, UserRole, HealthResponse } from '@/types';
import { api, initTokensFromStorage, subscribeToAuthChanges, subscribeToTokenRefresh, isAuthenticated } from '@/api/client';

/** Auth store state shape */
interface AuthState {
  // User info
  user: UserMeResponse | null;
  role: UserRole | null;
  tenantId: string | null;
  tenantName: string | null;

  // Connection state
  isOnline: boolean;
  lastHealthCheck: number | null;
  healthStatus: HealthResponse | null;

  // Actions
  setUser: (user: UserMeResponse | null) => void;
  clearSession: () => void;
  checkHealth: () => Promise<boolean>;
  initialize: () => Promise<void>;
  hasRole: (...roles: UserRole[]) => boolean;
  isAtLeast: (minimumRole: UserRole) => boolean;
}

/** Role hierarchy for permission checks (higher = more permissions) */
const ROLE_HIERARCHY: Record<UserRole, number> = {
  super_admin: 7,
  director: 6,
  headteacher: 5,
  bursar: 4,
  teacher: 3,
  parent: 2,
  student: 1,
};

/**
 * Create the auth store with persistence for user info only
 * (tokens are managed separately in the api client)
 */
export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      // Initial state
      user: null,
      role: null,
      tenantId: null,
      tenantName: null,
      isOnline: false,
      lastHealthCheck: null,
      healthStatus: null,

      /** Set user info from login or /me response */
      setUser: (user) => {
        if (user) {
          set({
            user,
            role: user.role,
            tenantId: user.tenant_id,
            tenantName: user.tenant_name,
          });
        } else {
          set({ user: null, role: null, tenantId: null, tenantName: null });
        }
      },

      /** Clear all session data */
      clearSession: () => {
        set({
          user: null,
          role: null,
          tenantId: null,
          tenantName: null,
          isOnline: false,
          lastHealthCheck: null,
          healthStatus: null,
        });
      },

      /** Check backend connectivity and health */
      checkHealth: async () => {
        try {
          const health = await api.healthCheck();
          const online = health.status === 'healthy' || health.status === 'degraded';
          set({
            isOnline: online,
            lastHealthCheck: Date.now(),
            healthStatus: health,
          });
          return online;
        } catch {
          set({
            isOnline: false,
            lastHealthCheck: Date.now(),
            healthStatus: null,
          });
          return false;
        }
      },

      /** Initialize auth state on app load */
      initialize: async () => {
        // Initialize tokens from localStorage
        initTokensFromStorage();

        // If we have a token, try to get current user
        if (isAuthenticated()) {
          try {
            const user = await api.getMe();
            get().setUser(user);
          } catch {
            // Token invalid or expired - api client will have cleared it
            get().clearSession();
          }
        }

        // Subscribe to auth changes from api client
        subscribeToAuthChanges((authenticated) => {
          if (!authenticated) {
            get().clearSession();
          }
        });

        // Subscribe to token refresh
        subscribeToTokenRefresh(() => {
          // Token refreshed, user stays the same
        });

        // Initial health check
        await get().checkHealth();
      },

      /** Check if user has any of the specified roles */
      hasRole: (...roles) => {
        const { role } = get();
        return role ? roles.includes(role) : false;
      },

      /** Check if user's role is at least the minimum required */
      isAtLeast: (minimumRole) => {
        const { role } = get();
        if (!role) return false;
        return ROLE_HIERARCHY[role] >= ROLE_HIERARCHY[minimumRole];
      },
    }),
    {
      name: 'sms-auth-storage',
      storage: createJSONStorage(() => localStorage),
      // Only persist user info, not connection state
      partialize: (state) => ({
        user: state.user,
        role: state.role,
        tenantId: state.tenantId,
        tenantName: state.tenantName,
      }),
    }
  )
);

/** Selector hooks for common use cases */
export const useUser = () => useAuthStore((state) => state.user);
export const useRole = () => useAuthStore((state) => state.role);
export const useTenant = () => useAuthStore((state) => ({ id: state.tenantId, name: state.tenantName }));
export const useIsOnline = () => useAuthStore((state) => state.isOnline);
export const useHasRole = (...roles: UserRole[]) => useAuthStore((state) => state.hasRole(...roles));
export const useIsAtLeast = (role: UserRole) => useAuthStore((state) => state.isAtLeast(role));

/** Initialize auth on app startup (call from layout or _app) */
export async function initializeAuth(): Promise<void> {
  await useAuthStore.getState().initialize();
}