import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('@/api/endpoints', () => ({
  tenantsApi: {
    organizations: vi.fn(),
    createOrganization: vi.fn(),
    updateOrganization: vi.fn(),
    stores: vi.fn(),
    createStore: vi.fn(),
    updateStore: vi.fn(),
    memberships: vi.fn(),
    addMembership: vi.fn(),
    updateMembership: vi.fn(),
  },
}));

import { tenantsApi } from '@/api/endpoints';
import { TenantSettings } from '@/components/settings/TenantSettings';
import { setLanguage } from '@/lib/i18n';
import { useAuthStore } from '@/stores/auth';
import type { TenantOrganization, TenantStore, User } from '@/types';

const organizationsMock = tenantsApi.organizations as ReturnType<typeof vi.fn>;
const storesMock = tenantsApi.stores as ReturnType<typeof vi.fn>;
const membershipsMock = tenantsApi.memberships as ReturnType<typeof vi.fn>;
const createOrganizationMock = tenantsApi.createOrganization as ReturnType<typeof vi.fn>;
const createStoreMock = tenantsApi.createStore as ReturnType<typeof vi.fn>;

const ADMIN: User = { id: 1, name: 'Admin', email: 'admin@example.com', role: 'admin', is_active: true };
const VIEWER: User = { id: 2, name: 'Viewer', email: 'viewer@example.com', role: 'viewer', is_active: true };
const NOW = '2026-07-29T00:00:00Z';

function organization(role: 'admin' | 'viewer' = 'admin'): TenantOrganization {
  return {
    id: 10,
    name: 'Bosla',
    slug: 'bosla',
    is_active: true,
    membership_role: role,
    created_at: NOW,
    updated_at: NOW,
  };
}

const STORE: TenantStore = {
  id: 20,
  organization_id: 10,
  name: 'Main Store',
  slug: 'main',
  domain: null,
  timezone: 'Africa/Cairo',
  currency: 'EGP',
  is_active: true,
  created_at: NOW,
  updated_at: NOW,
};

function signIn(user: User) {
  useAuthStore.setState({ accessToken: 'token', user, status: 'authenticated' });
}

function renderSettings() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <TenantSettings />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  setLanguage('en');
  signIn(ADMIN);
  organizationsMock.mockResolvedValue([organization()]);
  storesMock.mockResolvedValue([STORE]);
  membershipsMock.mockResolvedValue([
    {
      id: 30,
      organization_id: 10,
      user_id: 1,
      user_name: 'Admin',
      user_email: 'admin@example.com',
      role: 'admin',
      is_active: true,
      created_at: NOW,
      updated_at: NOW,
    },
  ]);
});

describe('TenantSettings', () => {
  it('renders loading and empty states', async () => {
    organizationsMock.mockReturnValueOnce(new Promise(() => {}));
    const first = renderSettings();
    expect(screen.getByText('Loading…')).toBeInTheDocument();
    first.unmount();

    organizationsMock.mockResolvedValueOnce([]);
    renderSettings();
    expect(await screen.findByText('No organizations are available.')).toBeInTheDocument();
  });

  it('lets an authorized admin create an organization and invalidates the list', async () => {
    createOrganizationMock.mockResolvedValue({ ...organization(), id: 11, slug: 'new-org' });
    renderSettings();
    fireEvent.change(screen.getByLabelText('Organization name'), { target: { value: 'New Org' } });
    fireEvent.change(screen.getAllByLabelText('Slug')[0], { target: { value: 'new-org' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create organization' }));

    await waitFor(() => expect(createOrganizationMock).toHaveBeenCalledWith({
      name: 'New Org',
      slug: 'new-org',
    }));
    await waitFor(() => expect(organizationsMock.mock.calls.length).toBeGreaterThan(1));
  });

  it('creates stores and loads memberships only for tenant admins', async () => {
    createStoreMock.mockResolvedValue({ ...STORE, id: 21, name: 'Online', slug: 'online' });
    renderSettings();
    await screen.findByText('Main Store');

    fireEvent.change(screen.getByLabelText('Store name'), { target: { value: 'Online' } });
    fireEvent.change(screen.getAllByLabelText('Slug')[1], { target: { value: 'online' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create store' }));

    await waitFor(() => expect(createStoreMock).toHaveBeenCalledWith(
      10,
      expect.objectContaining({
        name: 'Online',
        slug: 'online',
        timezone: 'Africa/Cairo',
        currency: 'EGP',
      }),
    ));
    expect(membershipsMock).toHaveBeenCalledWith(10);
  });

  it('hides write and membership controls from viewers and renders Arabic RTL', async () => {
    setLanguage('ar');
    signIn(VIEWER);
    organizationsMock.mockResolvedValue([organization('viewer')]);
    renderSettings();

    expect(await screen.findByText('المنظمات والمتاجر والعضويات')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'إنشاء منظمة' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'إنشاء متجر' })).not.toBeInTheDocument();
    expect(membershipsMock).not.toHaveBeenCalled();
    expect(document.documentElement.dir).toBe('rtl');
  });
});
