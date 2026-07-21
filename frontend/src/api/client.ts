import axios, { AxiosError } from 'axios';

import { useAuthStore } from '@/stores/auth';
import type { ApiError } from '@/types';

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  timeout: 120000,
});

// Attach the access token to every request.
api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().accessToken;
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

let refreshing: Promise<string | null> | null = null;

// Transparent refresh on 401, then retry once.
api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<ApiError>) => {
    const original = error.config as (typeof error.config & { _retried?: boolean }) | undefined;
    const status = error.response?.status;

    if (status === 401 && original && !original._retried) {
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
      useAuthStore.getState().logout();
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

export async function del<T>(url: string): Promise<T> {
  const { data } = await api.delete(url);
  return data.data as T;
}

/** POST that returns a binary blob (for Excel/PDF exports). */
export async function postBlob(url: string, params?: Record<string, unknown>): Promise<Blob> {
  const response = await api.post(url, null, { params, responseType: 'blob' });
  return response.data as Blob;
}
