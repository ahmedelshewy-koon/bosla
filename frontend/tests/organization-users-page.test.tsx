import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import '@/lib/i18n';

vi.mock('@/api/endpoints', () => ({
  organizationUsersApi: { list: vi.fn(), create: vi.fn(), update: vi.fn() },
}));

import { organizationUsersApi } from '@/api/endpoints';
import { setLanguage } from '@/lib/i18n';
import UsersPage from '@/pages/UsersPage';
import { useAuthStore } from '@/stores/auth';
import { useTenantContextStore } from '@/stores/tenantContext';
import type { User } from '@/types';

function currentUser(membershipRole: 'admin' | 'viewer'): User {
  return {
    id: 1, name: 'Manager', email: 'manager@example.com',
    role: 'viewer', is_active: true,
    organizations: [{
      id: 2, name: 'Org', slug: 'org', is_active: true,
      membership_role: membershipRole,
      created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z',
      stores: [{
        id: 10, organization_id: 2, name: 'Cairo', slug: 'cairo',
        domain: null, timezone: 'Africa/Cairo', currency: 'EGP', is_active: true,
        created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z',
      }],
    }],
  };
}

function renderPage(user: User) {
  useAuthStore.setState({ user, accessToken: 'test', status: 'authenticated' });
  useTenantContextStore.getState().select(user.id, { organizationId: 2, storeId: 10 });
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter><UsersPage /></MemoryRouter>
  </QueryClientProvider>);
}

describe('Organization users page', () => {
  beforeEach(async () => {
    vi.clearAllMocks();
    await setLanguage('en');
    vi.mocked(organizationUsersApi.list).mockResolvedValue({
      items: [{
        membership_id: 5, id: 7, name: 'Nora', email: 'nora@example.com',
        status: 'active', admin_type: 'none', organization_role: 'viewer',
        stores: [{ store_id: 10, store_name: 'Cairo', role: 'analyst', is_active: true }],
        last_login_at: null, created_at: '2026-01-01T00:00:00Z',
        added_by: 'Manager', invite_status: 'not_created',
      }],
      total: 1, page: 1, page_size: 25, pages: 1,
    });
  });

  it('renders the server-paginated directory and store role', async () => {
    renderPage(currentUser('admin'));
    expect(await screen.findByText('Nora')).toBeInTheDocument();
    expect(screen.getByText('Cairo: analyst')).toBeInTheDocument();
    expect(screen.getByText('Not created')).toBeInTheDocument();
  });

  it('blocks organization viewers', () => {
    renderPage(currentUser('viewer'));
    expect(screen.getByText(/organization administrators only/i)).toBeInTheDocument();
    expect(organizationUsersApi.list).not.toHaveBeenCalled();
  });

  it('collects store grants without asking a manager for a password', async () => {
    renderPage(currentUser('admin'));
    fireEvent.click(await screen.findByRole('button', { name: /Invite user/i }));
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.queryByLabelText(/password/i)).not.toBeInTheDocument();
    expect(screen.getByText('Store permissions')).toBeInTheDocument();
    expect(screen.getAllByRole('option', { name: 'analyst' }).length).toBeGreaterThan(0);
  });
});
