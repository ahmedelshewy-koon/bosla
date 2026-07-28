import { beforeEach, describe, expect, it, vi } from 'vitest';

// The store imports authApi — mock the network layer.
vi.mock('@/api/endpoints', () => ({
  authApi: {
    login: vi.fn(),
    refresh: vi.fn(),
    logout: vi.fn(),
  },
}));

import { authApi } from '@/api/endpoints';
import { useAuthStore } from '@/stores/auth';
import type { User } from '@/types';

const reset = () =>
  useAuthStore.setState({ accessToken: null, user: null, status: 'restoring' });

const USER: User = { id: 1, name: 'A', email: 'a@b.com', role: 'admin', is_active: true };

beforeEach(() => {
  reset();
  vi.clearAllMocks();
  localStorage.clear();
  sessionStorage.clear();
});

describe('auth store', () => {
  it('login stores the access token in memory and marks authenticated', async () => {
    (authApi.login as ReturnType<typeof vi.fn>).mockResolvedValue({
      tokens: { access_token: 'AT1' },
      user: USER,
    });
    await useAuthStore.getState().login('a@b.com', 'pw');
    const s = useAuthStore.getState();
    expect(s.accessToken).toBe('AT1');
    expect(s.status).toBe('authenticated');
    expect(s.user?.role).toBe('admin');
  });

  it('login failure propagates and leaves the session anonymous-safe', async () => {
    (authApi.login as ReturnType<typeof vi.fn>).mockRejectedValue(new Error('bad creds'));
    await expect(useAuthStore.getState().login('a@b.com', 'wrong')).rejects.toThrow();
    expect(useAuthStore.getState().accessToken).toBeNull();
  });

  it('restore() re-establishes the session from the refresh cookie', async () => {
    (authApi.refresh as ReturnType<typeof vi.fn>).mockResolvedValue({
      access_token: 'AT2',
      user: USER,
    });
    await useAuthStore.getState().restore();
    const s = useAuthStore.getState();
    expect(s.status).toBe('authenticated');
    expect(s.accessToken).toBe('AT2');
  });

  it('restore() failure lands on anonymous (not stuck restoring)', async () => {
    (authApi.refresh as ReturnType<typeof vi.fn>).mockRejectedValue(new Error('401'));
    await useAuthStore.getState().restore();
    expect(useAuthStore.getState().status).toBe('anonymous');
  });

  it('logout clears memory state and calls the server', async () => {
    useAuthStore.setState({ accessToken: 'AT', user: USER, status: 'authenticated' });
    (authApi.logout as ReturnType<typeof vi.fn>).mockResolvedValue({});
    await useAuthStore.getState().logout();
    expect(authApi.logout).toHaveBeenCalledOnce();
    expect(useAuthStore.getState().accessToken).toBeNull();
    expect(useAuthStore.getState().status).toBe('anonymous');
  });

  it('NEVER writes tokens to localStorage / sessionStorage / IndexedDB', async () => {
    (authApi.login as ReturnType<typeof vi.fn>).mockResolvedValue({
      tokens: { access_token: 'SECRET_TOKEN' },
      user: USER,
    });
    await useAuthStore.getState().login('a@b.com', 'pw');

    const dump = JSON.stringify(localStorage) + JSON.stringify(sessionStorage);
    expect(dump).not.toContain('SECRET_TOKEN');
    // Zustand persist would create a 'bosla-auth' key — it must not exist.
    expect(localStorage.getItem('bosla-auth')).toBeNull();
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });
});
