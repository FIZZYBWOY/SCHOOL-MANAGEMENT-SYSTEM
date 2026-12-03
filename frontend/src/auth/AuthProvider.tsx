/**
 * React context provider for auth initialization.
 * Initializes the auth store on app mount and provides easy access to auth actions.
 */

'use client';

import { useEffect, createContext, useContext, ReactNode } from 'react';
import { useAuthStore, initializeAuth } from './session';
import { api } from '@/api/client';

interface AuthContextValue {
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/**
 * Provider component that initializes auth on mount
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const { setUser, clearSession, initialize } = useAuthStore();

  // Initialize auth on mount
  useEffect(() => {
    initialize();
  }, [initialize]);

  /** Login action */
  const login = async (email: string, password: string) => {
    const response = await api.login({ email, password });
    setUser(response.user);
  };

  /** Logout action */
  const logout = () => {
    clearSession();
    // Tokens are cleared by clearSession which calls api client's clearTokens
  };

  /** Refresh user info from /me endpoint */
  const refreshUser = async () => {
    try {
      const user = await api.getMe();
      setUser(user);
    } catch {
      clearSession();
    }
  };

  return (
    <AuthContext.Provider value={{ login, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
}

/** Hook to access auth actions */
export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}