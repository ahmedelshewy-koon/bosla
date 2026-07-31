import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { AxiosResponse, InternalAxiosRequestConfig } from 'axios';
import { beforeEach, describe, expect, it } from 'vitest';

import { api } from '@/api/client';
import { StoreSelector } from '@/components/common/StoreSelector';
import { setLanguage } from '@/lib/i18n';
import { useAuthStore } from '@/stores/auth';
import { useTenantContextStore } from '@/stores/tenantContext';
import type { TenantOrganization, User } from '@/types';

const NOW = '2026-07-29T00:00:00Z';
const ORGANIZATION: TenantOrganization = {
  id: 10,
  name: 'Bosla',
  slug: 'bosla',
  is_active: true,
  membership_role: 'admin',
  created_at: NOW,
  updated_at: NOW,
  stores: [
    {
      id: 20,
      organization_id: 10,
      name: 'Cairo',
      slug: 'cairo',
      domain: null,
      timezone: 'Africa/Cairo',
      currency: 'EGP',
      is_active: true,
      created_at: NOW,
      updated_at: NOW,
    },
    {
      id: 21,
      organization_id: 10,
      name: 'Riyadh',
      slug: 'riyadh',
      domain: null,
      timezone: 'Asia/Riyadh',
      currency: 'SAR',
      is_active: true,
      created_at: NOW,
      updated_at: NOW,
    },
  ],
};
const USER: User = {
  id: 1,
  name: 'Admin',
  email: 'admin@example.com',
  role: 'admin',
  is_active: true,
  organizations: [ORGANIZATION],
  default_organization_id: 10,
  default_store_id: 20,
};

beforeEach(() => {
  setLanguage('en');
  useAuthStore.setState({
    accessToken: 'access',
    user: USER,
    status: 'authenticated',
  });
  useTenantContextStore.setState({ selectionsByUser: {} });
  useTenantContextStore.getState().ensureDefault(USER);
});

describe('StoreSelector', () => {
  it('clears tenant queries before changing stores', async () => {
    const client = new QueryClient();
    client.setQueryData(['orders'], { items: ['STORE-A-SECRET'] });
    render(
      <QueryClientProvider client={client}>
        <StoreSelector />
      </QueryClientProvider>,
    );

    fireEvent.change(screen.getByLabelText('Active store'), {
      target: { value: '10:21' },
    });

    await waitFor(() =>
      expect(
        useTenantContextStore.getState().selectionsByUser[USER.id],
      ).toEqual({ organizationId: 10, storeId: 21 }),
    );
    expect(client.getQueryData(['orders'])).toBeUndefined();
  });

  it('attaches the selected verified context to API requests', async () => {
    useTenantContextStore.getState().select(USER.id, {
      organizationId: 10,
      storeId: 21,
    });
    let captured: InternalAxiosRequestConfig | undefined;
    await api.get('/orders', {
      adapter: async (config): Promise<AxiosResponse> => {
        captured = config;
        return {
          data: { success: true, data: [] },
          status: 200,
          statusText: 'OK',
          headers: {},
          config,
        };
      },
    });
    expect(captured?.headers['X-Organization-ID']).toBe('10');
    expect(captured?.headers['X-Store-ID']).toBe('21');
  });

  it('keeps selections isolated by user and renders Arabic RTL', () => {
    useTenantContextStore.getState().select(2, {
      organizationId: 99,
      storeId: 100,
    });
    expect(useTenantContextStore.getState().selectionsByUser[1].storeId).toBe(20);
    expect(useTenantContextStore.getState().selectionsByUser[2].storeId).toBe(100);

    setLanguage('ar');
    const client = new QueryClient();
    render(
      <QueryClientProvider client={client}>
        <StoreSelector />
      </QueryClientProvider>,
    );
    expect(screen.getByLabelText('المتجر النشط')).toBeInTheDocument();
    expect(document.documentElement.dir).toBe('rtl');
  });
});
