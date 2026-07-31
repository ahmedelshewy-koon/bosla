import axios, { AxiosError } from 'axios';

import { useAuthStore } from '@/stores/auth';
import { selectedTenantFor } from '@/stores/tenantContext';
import type { ApiError } from '@/types';

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  timeout: 120000,
  // The refresh token travels in an HttpOnly cookie scoped to /api/auth.
  withCredentials: true,
});

// Attach the in-memory access token to every request.
api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().accessToken;
  const user = useAuthStore.getState().user;
  if (token) config.headers.Authorization = `Bearer ${token}`;
  const tenant = selectedTenantFor(user);
  if (tenant) {
    config.headers['X-Organization-ID'] = String(tenant.organizationId);
    config.headers['X-Store-ID'] = String(tenant.storeId);
  }
  return config;
});

/** Endpoints that must never trigger a token refresh on 401. */
const NO_REFRESH = ['/auth/login', '/auth/refresh', '/auth/logout'];

let refreshing: Promise<string | null> | null = null;

// Transparent refresh on 401: one refresh flight shared by all concurrent
// 401s, each original request retried at most once, never for auth endpoints
// themselves (prevents infinite loops).
api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<ApiError>) => {
    const original = error.config as (typeof error.config & { _retried?: boolean }) | undefined;
    const status = error.response?.status;
    const url = original?.url ?? '';

    const refreshable =
      status === 401 && original && !original._retried && !NO_REFRESH.some((p) => url.includes(p));

    if (refreshable) {
      original._retried = true;
      refreshing ??= useAuthStore
        .getState()
        .refresh()
        .finally(() => {
          refreshing = null;
        });
      const newToken = await refreshing;
      if (newToken) {
        original.headers = original.headers ?? {};
        original.headers.Authorization = `Bearer ${newToken}`;
        return api(original);
      }
      // refresh() already dropped the session to anonymous; RequireAuth
      // will redirect to /login on the next render.
    }
    return Promise.reject(error);
  },
);

/** Unwrap the `{ success, data }` envelope. */
export function extractError(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const payload = error.response?.data as ApiError | undefined;
    if (payload?.error?.message_ar) return payload.error.message_ar;
    if (error.code === 'ERR_NETWORK') return 'تعذر الاتصال بالخادم.';
  }
  return 'حدث خطأ غير متوقع.';
}

export async function get<T>(url: string, params?: Record<string, unknown>): Promise<T> {
  const { data } = await api.get(url, { params });
  return data.data as T;
}

export async function post<T>(url: string, body?: unknown, params?: Record<string, unknown>): Promise<T> {
  const { data } = await api.post(url, body, { params });
  return data.data as T;
}

export async function patch<T>(url: string, body?: unknown): Promise<T> {
  const { data } = await api.patch(url, body);
  return data.data as T;
}

export async function put<T>(url: string, body?: unknown): Promise<T> {
  const { data } = await api.put(url, body);
  return data.data as T;
}

export async function del<T>(url: string): Promise<T> {
  const { data } = await api.delete(url);
  return data.data as T;
}

/** POST that returns a binary blob (for Excel/PDF exports). */
export async function postBlob(url: string, params?: Record<string, unknown>): Promise<Blob> {
  const response = await api.post(url, null, { params, responseType: 'blob' });
  return response.data as Blob;
}

/** GET that returns a binary blob (for completed background-job downloads / filtered report exports). */
export async function getBlob(url: string, params?: Record<string, unknown>): Promise<Blob> {
  const response = await api.get(url, { params, responseType: 'blob' });
  return response.data as Blob;
}
