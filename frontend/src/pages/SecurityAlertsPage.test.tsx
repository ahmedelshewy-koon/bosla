import { fireEvent, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { securityAlertsApi } from '@/api/endpoints';
import SecurityAlertsPage from '@/pages/SecurityAlertsPage';
import { useAuthStore } from '@/stores/auth';
import type { SecurityAlertRow, User } from '@/types';
import { renderWithProviders } from '../../tests/renderWithProviders';

vi.mock('@/api/endpoints', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/endpoints')>();
  return {
    ...actual,
    securityAlertsApi: {
      list: vi.fn(),
      detail: vi.fn(),
      openCount: vi.fn(),
      acknowledge: vi.fn(),
      resolve: vi.fn(),
      dismiss: vi.fn(),
    },
  };
});

const mockedApi = vi.mocked(securityAlertsApi);

function openAlert(overrides: Partial<SecurityAlertRow> = {}): SecurityAlertRow {
  return {
    id: 10,
    alert_type: 'failed_login_burst',
    severity: 'critical',
    status: 'open',
    organization_id: null,
    store_id: null,
    actor: null,
    related_audit_event_id: 1,
    title: 'Repeated failed login attempts',
    description: '5 failed login attempts within 15 minutes.',
    metadata: null,
    detected_at: '2026-01-01T10:00:00Z',
    last_activity_at: '2026-01-01T10:05:00Z',
    event_count: 5,
    acknowledged_at: null,
    acknowledged_by_id: null,
    resolved_at: null,
    resolved_by_id: null,
    dismissed_at: null,
    dismissed_by_id: null,
    created_at: '2026-01-01T10:00:00Z',
    ...overrides,
  };
}

function globalAdminUser(): User {
  return { id: 1, name: 'Admin', email: 'admin@example.com', role: 'admin', is_active: true, organizations: [] };
}
function deniedUser(): User {
  return { id: 2, name: 'Analyst', email: 'analyst@example.com', role: 'viewer', is_active: true, organizations: [] };
}

beforeEach(() => {
  vi.clearAllMocks();
  useAuthStore.setState({ accessToken: 'test-token', status: 'authenticated', user: globalAdminUser() });
  mockedApi.list.mockResolvedValue({ items: [openAlert()], total: 1, page: 1, page_size: 25, pages: 1 });
});

it('denies access for a user without admin scope anywhere', async () => {
  useAuthStore.setState({ user: deniedUser() });
  renderWithProviders(<SecurityAlertsPage />);
  expect(await screen.findByText(/available to|متاحة لمديري/i)).toBeInTheDocument();
  expect(mockedApi.list).not.toHaveBeenCalled();
});

it('renders open alerts with acknowledge/resolve/dismiss actions', async () => {
  renderWithProviders(<SecurityAlertsPage />);
  expect(await screen.findByText(/Repeated failed login attempts|محاولات دخول فاشلة متكررة/i)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: /Acknowledge|إقرار/i })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: /Resolve|حل/i })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: /Dismiss|تجاهل/i })).toBeInTheDocument();
});

it('hides acknowledge for an already-acknowledged alert but keeps resolve/dismiss', async () => {
  mockedApi.list.mockResolvedValue({
    items: [openAlert({ status: 'acknowledged', acknowledged_at: '2026-01-01T10:10:00Z' })],
    total: 1, page: 1, page_size: 25, pages: 1,
  });
  renderWithProviders(<SecurityAlertsPage />);
  await screen.findByText(/Repeated failed login attempts|محاولات دخول فاشلة متكررة/i);
  expect(screen.queryByRole('button', { name: /Acknowledge|إقرار/i })).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: /Resolve|حل/i })).toBeInTheDocument();
});

it('hides all lifecycle actions for a resolved (terminal) alert', async () => {
  mockedApi.list.mockResolvedValue({
    items: [openAlert({ status: 'resolved', resolved_at: '2026-01-01T11:00:00Z' })],
    total: 1, page: 1, page_size: 25, pages: 1,
  });
  renderWithProviders(<SecurityAlertsPage />);
  await screen.findByText(/Repeated failed login attempts|محاولات دخول فاشلة متكررة/i);
  expect(screen.queryByRole('button', { name: /Acknowledge|إقرار/i })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /^Resolve$|^حل$/i })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /Dismiss|تجاهل/i })).not.toBeInTheDocument();
});

it('confirms then acknowledges, invalidating the alerts query', async () => {
  vi.spyOn(window, 'confirm').mockReturnValue(true);
  mockedApi.acknowledge.mockResolvedValue({ id: 10, status: 'acknowledged' });

  renderWithProviders(<SecurityAlertsPage />);
  await screen.findByText(/Repeated failed login attempts|محاولات دخول فاشلة متكررة/i);

  fireEvent.click(screen.getByRole('button', { name: /Acknowledge|إقرار/i }));
  await waitFor(() => expect(mockedApi.acknowledge).toHaveBeenCalledWith(10));
  // Query invalidation triggers a refetch of the list.
  await waitFor(() => expect(mockedApi.list).toHaveBeenCalledTimes(2));
});

it('does not call the API when the confirmation dialog is declined', async () => {
  vi.spyOn(window, 'confirm').mockReturnValue(false);

  renderWithProviders(<SecurityAlertsPage />);
  await screen.findByText(/Repeated failed login attempts|محاولات دخول فاشلة متكررة/i);
  fireEvent.click(screen.getByRole('button', { name: /Dismiss|تجاهل/i }));
  expect(mockedApi.dismiss).not.toHaveBeenCalled();
});

it('shows an empty state with no alerts', async () => {
  mockedApi.list.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 25, pages: 0 });
  renderWithProviders(<SecurityAlertsPage />);
  expect(await screen.findByText(/No alerts match|لا توجد تنبيهات/i)).toBeInTheDocument();
});

it('shows an error state when the request fails', async () => {
  mockedApi.list.mockRejectedValue(new Error('down'));
  renderWithProviders(<SecurityAlertsPage />);
  expect(await screen.findByText(/Failed to load|تعذر تحميل/i)).toBeInTheDocument();
});
