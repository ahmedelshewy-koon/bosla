import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { auditEventsApi } from '@/api/endpoints';
import AuditTrailPage from '@/pages/AuditTrailPage';
import { useAuthStore } from '@/stores/auth';
import type { AuditEventDetail, AuditEventRow, User } from '@/types';
import { renderWithProviders } from '../../tests/renderWithProviders';

vi.mock('@/api/endpoints', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/endpoints')>();
  return {
    ...actual,
    auditEventsApi: {
      list: vi.fn(),
      detail: vi.fn(),
      summary: vi.fn(),
      exportExcel: vi.fn(),
      exportPdf: vi.fn(),
    },
  };
});

const mockedApi = vi.mocked(auditEventsApi);

const SAMPLE_EVENT: AuditEventRow = {
  id: 1,
  event_type: 'login_succeeded',
  category: 'authentication',
  severity: 'info',
  result: 'success',
  actor: { id: 1, name: 'Ahmed', email: 'ahmed@example.com' },
  target: null,
  organization: { id: 1, name: 'Acme' },
  store: null,
  entity_type: 'user',
  entity_id: 1,
  ip_address: '203.0.113.0',
  request_id: 'abc123',
  created_at: '2026-01-01T10:00:00Z',
  metadata_preview: null,
};

const SAMPLE_DETAIL: AuditEventDetail = {
  ...SAMPLE_EVENT,
  user_agent: 'Mozilla/5.0',
  session_id: null,
  metadata: { note: 'ok' },
  related_by_request_id: [],
  related_by_entity: [],
};

function globalAdminUser(): User {
  return {
    id: 1, name: 'Global Admin', email: 'admin@example.com', role: 'admin', is_active: true,
    organizations: [],
  };
}

function orgViewerUser(): User {
  return {
    id: 2, name: 'Viewer', email: 'viewer@example.com', role: 'viewer', is_active: true,
    organizations: [
      { id: 1, name: 'Acme', slug: 'acme', is_active: true, membership_role: 'viewer', created_at: '', updated_at: '', stores: [] },
    ],
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  useAuthStore.setState({ accessToken: 'test-token', status: 'authenticated', user: globalAdminUser() });
  mockedApi.list.mockResolvedValue({ items: [SAMPLE_EVENT], total: 1, page: 1, page_size: 25, pages: 1 });
  mockedApi.summary.mockResolvedValue({
    total_events: 1, critical_events: 0, blocked_actions: 0, failed_logins: 0,
    permission_changes: 0, data_exports: 0, admin_store_access: 0,
    top_event_types: [], top_actors: [], daily_trend: [],
  });
  mockedApi.detail.mockResolvedValue(SAMPLE_DETAIL);
});

describe('AuditTrailPage — access control', () => {
  it('denies access and makes no API calls for a user without admin scope anywhere', async () => {
    useAuthStore.setState({ user: orgViewerUser() });
    renderWithProviders(<AuditTrailPage />);
    expect(await screen.findByText(/available to|متاحة لمديري/i)).toBeInTheDocument();
    expect(mockedApi.list).not.toHaveBeenCalled();
    expect(mockedApi.summary).not.toHaveBeenCalled();
  });

  it('renders the table for a global admin', async () => {
    renderWithProviders(<AuditTrailPage />);
    await waitFor(() => expect(mockedApi.list).toHaveBeenCalled());
    expect(await screen.findByText('Ahmed')).toBeInTheDocument();
  });
});

describe('AuditTrailPage — draft/applied filters', () => {
  it('does not refetch while typing in the search box; only refetches on Apply', async () => {
    renderWithProviders(<AuditTrailPage />);
    await waitFor(() => expect(mockedApi.list).toHaveBeenCalledTimes(1));

    const search = screen.getByLabelText(/Search by name|بحث بالاسم/i);
    fireEvent.change(search, { target: { value: 'ahmed' } });
    expect(mockedApi.list).toHaveBeenCalledTimes(1); // still just the initial load

    const applyButton = screen.getByRole('button', { name: /Apply|تطبيق/i });
    fireEvent.click(applyButton);
    await waitFor(() => expect(mockedApi.list).toHaveBeenCalledTimes(2));
    const lastCallFilters = mockedApi.list.mock.calls.at(-1)?.[0];
    expect(lastCallFilters?.search).toBe('ahmed');
  });

  it('reset restores default (empty) filters and refetches', async () => {
    renderWithProviders(<AuditTrailPage />);
    await waitFor(() => expect(mockedApi.list).toHaveBeenCalledTimes(1));

    const search = screen.getByLabelText(/Search by name|بحث بالاسم/i);
    fireEvent.change(search, { target: { value: 'ahmed' } });
    fireEvent.click(screen.getByRole('button', { name: /Apply|تطبيق/i }));
    await waitFor(() => expect(mockedApi.list).toHaveBeenCalledTimes(2));

    fireEvent.click(screen.getByRole('button', { name: /Reset|إعادة تعيين/i }));
    await waitFor(() => expect(mockedApi.list).toHaveBeenCalledTimes(3));
    const lastCallFilters = mockedApi.list.mock.calls.at(-1)?.[0];
    expect(lastCallFilters?.search).toBeUndefined();
    expect((search as HTMLInputElement).value).toBe('');
  });

  it('disables Apply while a request is in flight', async () => {
    let resolveList: (v: Awaited<ReturnType<typeof auditEventsApi.list>>) => void = () => {};
    mockedApi.list.mockImplementationOnce(
      () => new Promise((resolve) => { resolveList = resolve; }),
    );
    renderWithProviders(<AuditTrailPage />);
    const applyButton = await screen.findByRole('button', { name: /Apply|تطبيق/i });
    expect(applyButton).toBeDisabled();
    resolveList({ items: [SAMPLE_EVENT], total: 1, page: 1, page_size: 25, pages: 1 });
    await waitFor(() => expect(applyButton).not.toBeDisabled());
  });
});

describe('AuditTrailPage — event details drawer', () => {
  it('shows a translated label as the primary heading, not the raw event code', async () => {
    renderWithProviders(<AuditTrailPage />);
    await screen.findByText('Ahmed');

    const row = screen.getByText('Ahmed').closest('tr')!;
    fireEvent.click(within(row).getByRole('button', { name: /Details|التفاصيل/i }));

    await waitFor(() => expect(mockedApi.detail).toHaveBeenCalledWith(1));
    const dialog = await screen.findByRole('dialog');
    // The translated label ("Login succeeded"/"تسجيل دخول ناجح") appears as
    // the heading; the raw code "login_succeeded" is relegated to the
    // technical-code line, not used as the primary label.
    const heading = within(dialog).getByText((_, el) => el?.tagName === 'DIV' && el.className.includes('font-bold'));
    expect(heading.textContent).not.toBe('login_succeeded');
    expect(within(dialog).getByText(/login_succeeded/)).toBeInTheDocument();
  });

  it('renders sanitized metadata from the API response as-is', async () => {
    renderWithProviders(<AuditTrailPage />);
    await screen.findByText('Ahmed');
    const row = screen.getByText('Ahmed').closest('tr')!;
    fireEvent.click(within(row).getByRole('button', { name: /Details|التفاصيل/i }));

    const dialog = await screen.findByRole('dialog');
    expect(await within(dialog).findByText(/"note"/)).toBeInTheDocument();
    expect(within(dialog).getByText(/"ok"/)).toBeInTheDocument();
  });
});

describe('AuditTrailPage — states', () => {
  it('shows an empty state when there are no events', async () => {
    mockedApi.list.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 25, pages: 0 });
    renderWithProviders(<AuditTrailPage />);
    expect(await screen.findByText(/No events match|لا توجد أحداث/i)).toBeInTheDocument();
  });

  it('shows an error state when the list request fails', async () => {
    mockedApi.list.mockRejectedValue(new Error('network down'));
    renderWithProviders(<AuditTrailPage />);
    expect(await screen.findByText(/Failed to load|تعذر تحميل/i)).toBeInTheDocument();
  });
});
