import type { AxiosAdapter } from 'axios';
import { beforeEach, describe, expect, it, vi } from 'vitest';

// Control the auth store the interceptor talks to.
const refreshMock = vi.fn();
let currentToken: string | null = 'OLD';

vi.mock('@/stores/auth', () => ({
  useAuthStore: {
    getState: () => ({
      accessToken: currentToken,
      refresh: refreshMock,
      clearSession: () => {
        currentToken = null;
      },
    }),
  },
}));

import { api } from '@/api/client';

/**
 * A controllable axios adapter. Protected URLs 401 until the request carries
 * the post-refresh Authorization header; auth URLs behave per-config.
 */
function makeAdapter(): { adapter: AxiosAdapter; calls: () => number } {
  let protectedCalls = 0;
  const adapter: AxiosAdapter = async (config) => {
    const url = config.url ?? '';
    const auth = (config.headers?.Authorization as string) ?? '';
    protectedCalls += 1;
    const ok = {
      data: { success: true, data: {} },
      status: 200,
      statusText: 'OK',
      headers: {},
      config,
    };
    if (url.includes('/protected')) {
      if (auth.includes('NEW')) return ok;
      return Promise.reject({
        config,
        response: { status: 401, data: { success: false }, headers: {}, statusText: 'no', config },
        isAxiosError: true,
      });
    }
    return ok;
  };
  return { adapter, calls: () => protectedCalls };
}

beforeEach(() => {
  currentToken = 'OLD';
  refreshMock.mockReset();
});

describe('axios refresh coordinator', () => {
  it('runs ONE refresh for many concurrent 401s and retries each once', async () => {
    let resolveRefresh: (t: string | null) => void = () => {};
    refreshMock.mockImplementation(
      () =>
        new Promise((res) => {
          resolveRefresh = (t) => {
            currentToken = t;
            res(t);
          };
        }),
    );
    const { adapter } = makeAdapter();
    api.defaults.adapter = adapter;

    const requests = Promise.all([
      api.get('/protected/a'),
      api.get('/protected/b'),
      api.get('/protected/c'),
    ]);
    // Let the three 401s queue on the single in-flight refresh.
    await new Promise((r) => setTimeout(r, 10));
    resolveRefresh('NEW');
    const results = await requests;

    expect(refreshMock).toHaveBeenCalledOnce();
    expect(results.every((r) => r.status === 200)).toBe(true);
  });

  it('does not loop forever when refresh fails', async () => {
    refreshMock.mockResolvedValue(null); // refresh failed → no new token
    const { adapter } = makeAdapter();
    api.defaults.adapter = adapter;

    await expect(api.get('/protected/x')).rejects.toMatchObject({
      response: { status: 401 },
    });
    // One refresh attempt, then give up — no infinite retry.
    expect(refreshMock).toHaveBeenCalledOnce();
  });

  it('never triggers refresh for the auth endpoints themselves', async () => {
    const adapter: AxiosAdapter = async (config) =>
      Promise.reject({
        config,
        response: { status: 401, data: {}, headers: {}, statusText: 'no', config },
        isAxiosError: true,
      });
    api.defaults.adapter = adapter;

    await expect(api.post('/auth/refresh')).rejects.toBeTruthy();
    expect(refreshMock).not.toHaveBeenCalled();
  });
});
