import { create } from 'zustand';

import { authApi } from '@/api/endpoints';
import type { User } from '@/types';
import { useTenantContextStore } from '@/stores/tenantContext';

/**
 * Authentication state — memory only, by design.
 *
 * The access token lives exclusively in this (non-persisted) store; the
 * refresh token lives exclusively in an HttpOnly cookie the browser attaches
 * to /api/auth requests. Nothing auth-related is ever written to
 * localStorage/sessionStorage/IndexedDB. Reloading the page starts in
 * `restoring` and attempts a cookie-based refresh to re-establish the session.
 */
type AuthStatus = 'restoring' | 'authenticated' | 'anonymous';

interface AuthState {
  accessToken: string | null;
  user: User | null;
  status: AuthStatus;
  login: (email: string, password: string) => Promise<void>;
  /** Boot-time session restoration through the refresh cookie. */
  restore: () => Promise<void>;
  /** Rotate the refresh cookie and return a fresh access token (or null). */
  refresh: () => Promise<string | null>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<User>;
  /** Drop to anonymous without a server call (e.g. after refresh failure). */
  clearSession: () => void;
}

// One-time cleanup: earlier versions persisted tokens under this key.
localStorage.removeItem('bosla-auth');

export const useAuthStore = create<AuthState>()((set, get) => ({
  accessToken: null,
  user: null,
  status: 'restoring',

  login: async (email, password) => {
    const { tokens, user } = await authApi.login(email, password);
    useTenantContextStore.getState().ensureDefault(user);
    set({ accessToken: tokens.access_token, user, status: 'authenticated' });
  },

  restore: async () => {
    try {
      const data = await authApi.refresh();
      useTenantContextStore.getState().ensureDefault(data.user);
      set({ accessToken: data.access_token, user: data.user, status: 'authenticated' });
    } catch {
      set({ accessToken: null, user: null, status: 'anonymous' });
    }
  },

  refresh: async () => {
    try {
      const data = await authApi.refresh();
      useTenantContextStore.getState().ensureDefault(data.user);
      set({ accessToken: data.access_token, user: data.user, status: 'authenticated' });
      return data.access_token;
    } catch {
      get().clearSession();
      return null;
    }
  },

  refreshUser: async () => {
    const user = await authApi.me();
    useTenantContextStore.getState().ensureDefault(user);
    set({ user });
    return user;
  },

  logout: async () => {
    try {
      await authApi.logout();
    } catch {
      /* the server session may already be gone — still drop local state */
    }
    get().clearSession();
  },

  clearSession: () => {
    const userId = get().user?.id;
    if (userId) useTenantContextStore.getState().clearUser(userId);
    set({ accessToken: null, user: null, status: 'anonymous' });
  },
}));
