import { create } from 'zustand';
import { persist } from 'zustand/middleware';

import { authApi } from '@/api/endpoints';
import type { User } from '@/types';

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: User | null;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<void>;
  refresh: () => Promise<string | null>;
  logout: () => void;
  loadMe: () => Promise<void>;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      accessToken: null,
      refreshToken: null,
      user: null,
      isAuthenticated: false,

      login: async (email, password) => {
        const { tokens, user } = await authApi.login(email, password);
        set({
          accessToken: tokens.access_token,
          refreshToken: tokens.refresh_token,
          user,
          isAuthenticated: true,
        });
      },

      refresh: async () => {
        const token = get().refreshToken;
        if (!token) return null;
        try {
          const data = await authApi.refresh(token);
          set({ accessToken: data.access_token, refreshToken: data.refresh_token });
          return data.access_token;
        } catch {
          set({ accessToken: null, refreshToken: null, user: null, isAuthenticated: false });
          return null;
        }
      },

      logout: () => set({ accessToken: null, refreshToken: null, user: null, isAuthenticated: false }),

      loadMe: async () => {
        try {
          const user = await authApi.me();
          set({ user, isAuthenticated: true });
        } catch {
          /* token invalid — interceptor handles logout */
        }
      },
    }),
    { name: 'namaa-auth' },
  ),
);
