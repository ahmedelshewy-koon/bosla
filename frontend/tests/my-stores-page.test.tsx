import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import '@/lib/i18n';

vi.mock('@/api/endpoints', () => ({
  tenantsApi: {
    stores: vi.fn(),
    createStore: vi.fn(),
    updateStore: vi.fn(),
  },
}));

vi.mock('@/components/common/Toast', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

import { tenantsApi } from '@/api/endpoints';
import { setLanguage } from '@/lib/i18n';
import MyStoresPage from '@/pages/MyStoresPage';
import { useAuthStore } from '@/stores/auth';
import type { TenantStore, User } from '@/types';

const store: TenantStore = {
  id: 10,
  organization_id: 2,
  name: 'Cairo Shop',
  slug: 'cairo-shop',
  domain: 'shop.example.com',
  platform: 'shopify',
  country: 'EG',
  timezone: 'Africa/Cairo',
  currency: 'EGP',
  is_active: true,
  order_count: 12,
  customer_count: 7,
  last_import_at: null,
  last_import_status: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
};

function user(role: 'admin' | 'viewer'): User {
  return {
    id: role === 'admin' ? 1 : 3,
    name: role,
    email: `${role}@example.com`,
    role,
    is_active: true,
    organizations: [{
      id: 2,
      name: 'Organization',
      slug: 'organization',
      is_active: true,
      membership_role: role,
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
      stores: [store],
    }],
  };
}

function renderPage(currentUser: User) {
  useAuthStore.setState({
    user: currentUser,
    accessToken: 'test',
    status: 'authenticated',
    refreshUser: vi.fn().mockResolvedValue(currentUser),
  });
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter><MyStoresPage /></MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('MyStoresPage', () => {
  beforeEach(async () => {
    vi.clearAllMocks();
    await setLanguage('en');
    vi.mocked(tenantsApi.stores).mockResolvedValue([store]);
  });

  it('renders isolated store statistics and manual upload status', async () => {
    renderPage(user('admin'));
    expect(await screen.findByText('Cairo Shop')).toBeInTheDocument();
    expect(screen.getByText('12')).toBeInTheDocument();
    expect(screen.getByText('7')).toBeInTheDocument();
    expect(screen.getByText(/Current data source: Excel\/CSV/i)).toBeInTheDocument();
    expect(screen.getByText(/external connections will be available later/i)).toBeInTheDocument();
  });

  it('keeps management actions away from viewers', async () => {
    renderPage(user('viewer'));
    expect(await screen.findByText('Cairo Shop')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Add store/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Edit/i })).not.toBeInTheDocument();
    expect(screen.getByText(/do not have permission to manage/i)).toBeInTheDocument();
  });

  it('opens a local-only form with no credential fields', async () => {
    renderPage(user('admin'));
    fireEvent.click(await screen.findByRole('button', { name: /Add store/i }));
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.getByText(/No keys, tokens, or connection details/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/api key|token|secret/i)).not.toBeInTheDocument();
  });
});
