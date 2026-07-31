import { screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { securityAlertsApi } from '@/api/endpoints';
import { Sidebar } from '@/layouts/Sidebar';
import { useAuthStore } from '@/stores/auth';
import type { User } from '@/types';
import { renderWithProviders } from '../../tests/renderWithProviders';

vi.mock('@/api/endpoints', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/endpoints')>();
  return { ...actual, securityAlertsApi: { openCount: vi.fn() } };
});

const mockedApi = vi.mocked(securityAlertsApi);

function globalAdminUser(): User {
  return { id: 1, name: 'Admin', email: 'admin@example.com', role: 'admin', is_active: true, organizations: [] };
}
function deniedUser(): User {
  return { id: 2, name: 'Viewer', email: 'viewer@example.com', role: 'viewer', is_active: true, organizations: [] };
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe('Sidebar — security alerts badge', () => {
  it('shows the open-alert count for an admin with visible alerts', async () => {
    useAuthStore.setState({ accessToken: 't', status: 'authenticated', user: globalAdminUser() });
    mockedApi.openCount.mockResolvedValue({ open_count: 3 });
    renderWithProviders(<Sidebar collapsed={false} mobileOpen={false} onCloseMobile={() => {}} />);
    await waitFor(() => expect(screen.getAllByText('3').length).toBeGreaterThan(0));
  });

  it('shows no badge when there are zero open alerts', async () => {
    useAuthStore.setState({ accessToken: 't', status: 'authenticated', user: globalAdminUser() });
    mockedApi.openCount.mockResolvedValue({ open_count: 0 });
    renderWithProviders(<Sidebar collapsed={false} mobileOpen={false} onCloseMobile={() => {}} />);
    await waitFor(() => expect(mockedApi.openCount).toHaveBeenCalled());
    expect(screen.queryByLabelText(/security alerts|التنبيهات الأمنية/i)).not.toBeInTheDocument();
  });

  it('does not query open-alert count for a user without audit access', async () => {
    useAuthStore.setState({ accessToken: 't', status: 'authenticated', user: deniedUser() });
    renderWithProviders(<Sidebar collapsed={false} mobileOpen={false} onCloseMobile={() => {}} />);
    await waitFor(() => expect(screen.queryByText(/audit trail|سجل التدقيق/i)).not.toBeInTheDocument());
    expect(mockedApi.openCount).not.toHaveBeenCalled();
  });
});
