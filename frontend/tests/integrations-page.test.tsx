import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('@/api/endpoints', () => ({
  integrationsApi: {
    list: vi.fn(),
    get: vi.fn(),
    createCustom: vi.fn(),
    updateCustom: vi.fn(),
    deleteCustom: vi.fn(),
    testCustom: vi.fn(),
  },
}));

vi.mock('@/components/common/Toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}));

import { integrationsApi } from '@/api/endpoints';
import { setLanguage } from '@/lib/i18n';
import IntegrationsPage from '@/pages/IntegrationsPage';
import { useAuthStore } from '@/stores/auth';
import type { IntegrationRow, User } from '@/types';

const listMock = integrationsApi.list as ReturnType<typeof vi.fn>;
const createCustomMock = integrationsApi.createCustom as ReturnType<typeof vi.fn>;
const testCustomMock = integrationsApi.testCustom as ReturnType<typeof vi.fn>;

const ADMIN: User = { id: 1, name: 'Admin', email: 'admin@x.com', role: 'admin', is_active: true };
const VIEWER: User = { id: 2, name: 'Viewer', email: 'viewer@x.com', role: 'viewer', is_active: true };

const CUSTOM_ROW: IntegrationRow = {
  provider: 'custom_inventory', display_name: 'Inventory API',
  category: 'developer', implemented: true, custom: true, status: 'connected',
  description: null, base_url: 'https://inventory.example.com/v1', auth_type: 'none', auth_header: null,
  has_secret: false, preset: null,
  enabled: true, account_identifier: null, last_tested_at: null, last_success_at: null, last_error: null, updated_at: null,
};

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter initialEntries={['/settings/integrations']}>
      <QueryClientProvider client={qc}>
        <IntegrationsPage />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

function signInAs(user: User) {
  useAuthStore.setState({ accessToken: 'token', user, status: 'authenticated' });
}

beforeEach(() => {
  vi.clearAllMocks();
  setLanguage('en');
  useAuthStore.setState({ accessToken: null, user: null, status: 'anonymous' });
  listMock.mockResolvedValue([]);
  vi.spyOn(window, 'confirm').mockReturnValue(true);
});

describe('IntegrationsPage — rendering & loading/error states', () => {
  it('shows a loading skeleton while requests are in flight', () => {
    signInAs(ADMIN);
    listMock.mockReturnValue(new Promise(() => {}));
    const { container } = renderPage();
    expect(container.querySelectorAll('.skeleton').length).toBeGreaterThan(0);
  });

  it('shows an error state with retry when a request fails', async () => {
    signInAs(ADMIN);
    listMock.mockRejectedValue(new Error('network down'));
    renderPage();
    expect(await screen.findByRole('button', { name: 'Retry' })).toBeInTheDocument();
  });

  it('shows only custom API connections — no GA4 card and no catalog of unimplemented providers', async () => {
    signInAs(VIEWER);
    renderPage();
    expect(await screen.findByText('Your connections')).toBeInTheDocument();
    expect(screen.getByText('No API connections yet. Add one to get started.')).toBeInTheDocument();
    expect(screen.queryByText('Google Analytics 4')).not.toBeInTheDocument();
    expect(screen.queryByText('Google Search Console')).not.toBeInTheDocument();
    expect(screen.queryByText('Popular integrations')).not.toBeInTheDocument();
  });

  it('renders an existing custom API connection with edit/delete for admins', async () => {
    signInAs(ADMIN);
    listMock.mockResolvedValue([CUSTOM_ROW]);
    renderPage();
    expect(await screen.findByText('Inventory API')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Edit' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Delete' })).toBeInTheDocument();
  });

  it('lets an admin add a custom REST API connection', async () => {
    signInAs(ADMIN);
    testCustomMock.mockResolvedValue({
      ok: true,
      status_code: 200,
      duration_ms: 18,
      content_type: 'application/json',
      body_preview: { ok: true },
      truncated: false,
      error: null,
    });
    createCustomMock.mockResolvedValue({
      ...CUSTOM_ROW,
      display_name: 'Inventory API',
      base_url: 'https://inventory.example.com/v1',
      category: 'developer',
    });
    renderPage();

    fireEvent.click(await screen.findByRole('button', { name: 'Add API connection' }));
    fireEvent.change(screen.getByLabelText('Integration name'), {
      target: { value: 'Inventory API' },
    });
    fireEvent.change(screen.getByLabelText('Base API URL'), {
      target: { value: 'https://inventory.example.com/v1' },
    });
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Test API' }));
    await screen.findByText('API connection verified.');
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));

    await waitFor(() =>
      expect(createCustomMock).toHaveBeenCalledWith(expect.objectContaining({
        display_name: 'Inventory API',
        base_url: 'https://inventory.example.com/v1',
        auth_type: 'none',
      })),
    );
  });

  it('builds and tests a request like Postman before saving', async () => {
    signInAs(ADMIN);
    testCustomMock.mockResolvedValue({
      ok: true,
      status_code: 201,
      duration_ms: 24,
      content_type: 'application/json',
      body_preview: { id: 42 },
      truncated: false,
      error: null,
    });
    renderPage();

    fireEvent.click(await screen.findByRole('button', { name: 'Add API connection' }));
    fireEvent.change(screen.getByLabelText('Integration name'), {
      target: { value: 'Orders API' },
    });
    fireEvent.change(screen.getByLabelText('Base API URL'), {
      target: { value: 'https://api.example.com/v1' },
    });
    fireEvent.change(screen.getByLabelText('Endpoint path'), {
      target: { value: '/orders' },
    });
    fireEvent.change(screen.getByLabelText('Request method'), {
      target: { value: 'POST' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Test API' }));

    await waitFor(() => expect(testCustomMock).toHaveBeenCalledWith(
      expect.objectContaining({
        method: 'POST',
        endpoint_path: '/orders',
        base_url: 'https://api.example.com/v1',
      }),
    ));
    expect(await screen.findByText('201')).toBeInTheDocument();
    expect(screen.getByText(/"id": 42/)).toBeInTheDocument();
  });

  it('requires a successful retest after the request changes', async () => {
    signInAs(ADMIN);
    testCustomMock.mockResolvedValue({
      ok: true,
      status_code: 200,
      duration_ms: 12,
      content_type: 'application/json',
      body_preview: { ok: true },
      truncated: false,
      error: null,
    });
    renderPage();

    fireEvent.click(await screen.findByRole('button', { name: 'Add API connection' }));
    fireEvent.change(screen.getByLabelText('Integration name'), {
      target: { value: 'Orders API' },
    });
    fireEvent.change(screen.getByLabelText('Base API URL'), {
      target: { value: 'https://api.example.com/v1' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Test API' }));

    await screen.findByText('API connection verified.');
    expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled();

    fireEvent.change(screen.getByLabelText('Endpoint path'), {
      target: { value: '/orders' },
    });

    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
    expect(screen.getByText('Test the API before saving.')).toBeInTheDocument();
  });
});

describe('IntegrationsPage — Arabic / RTL', () => {
  it('renders the natural Arabic labels the product spec requires', async () => {
    setLanguage('ar');
    signInAs(ADMIN);
    renderPage();

    expect(await screen.findByText('التكاملات')).toBeInTheDocument();
    expect(await screen.findByText('اتصالاتك')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'إضافة ربط API' })).toBeInTheDocument();
    expect(document.documentElement.dir).toBe('rtl');
  });
});
