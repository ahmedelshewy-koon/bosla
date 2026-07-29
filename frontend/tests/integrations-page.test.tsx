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
    ga4Status: vi.fn(),
    startGa4Oauth: vi.fn(),
    ga4Properties: vi.fn(),
    selectGa4Property: vi.fn(),
    testGa4: vi.fn(),
    disconnectGa4: vi.fn(),
  },
}));

vi.mock('@/components/common/Toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}));

import { integrationsApi } from '@/api/endpoints';
import { toast } from '@/components/common/Toast';
import { setLanguage } from '@/lib/i18n';
import IntegrationsPage from '@/pages/IntegrationsPage';
import { useAuthStore } from '@/stores/auth';
import type { Ga4Property, Ga4Status, IntegrationRow, User } from '@/types';

const listMock = integrationsApi.list as ReturnType<typeof vi.fn>;
const ga4StatusMock = integrationsApi.ga4Status as ReturnType<typeof vi.fn>;
const startOauthMock = integrationsApi.startGa4Oauth as ReturnType<typeof vi.fn>;
const ga4PropertiesMock = integrationsApi.ga4Properties as ReturnType<typeof vi.fn>;
const selectPropertyMock = integrationsApi.selectGa4Property as ReturnType<typeof vi.fn>;
const testGa4Mock = integrationsApi.testGa4 as ReturnType<typeof vi.fn>;
const disconnectGa4Mock = integrationsApi.disconnectGa4 as ReturnType<typeof vi.fn>;
const createCustomMock = integrationsApi.createCustom as ReturnType<typeof vi.fn>;
const testCustomMock = integrationsApi.testCustom as ReturnType<typeof vi.fn>;

const ADMIN: User = { id: 1, name: 'Admin', email: 'admin@x.com', role: 'admin', is_active: true };
const VIEWER: User = { id: 2, name: 'Viewer', email: 'viewer@x.com', role: 'viewer', is_active: true };

const GSC_ROW: IntegrationRow = {
  provider: 'google_search_console', display_name: 'Google Search Console',
  category: 'analytics', implemented: false, custom: false, status: 'coming_soon',
  description: null, base_url: null, auth_type: null, auth_header: null, has_secret: false, preset: null,
  enabled: false, account_identifier: null, last_tested_at: null, last_success_at: null, last_error: null, updated_at: null,
};
const WHATSAPP_ROW: IntegrationRow = {
  provider: 'whatsapp', display_name: 'WhatsApp Business Cloud API',
  category: 'messaging', implemented: false, custom: false, status: 'coming_soon',
  description: null, base_url: null, auth_type: null, auth_header: null, has_secret: false, preset: null,
  enabled: false, account_identifier: null, last_tested_at: null, last_success_at: null, last_error: null, updated_at: null,
};

const GA4_NOT_CONNECTED: Ga4Status = {
  provider: 'ga4', status: 'not_connected', enabled: false, google_subject_id: null,
  google_account_email: null, ga4_account_id: null, ga4_property_id: null,
  ga4_property_name: null, site_domain: null,
  last_tested_at: null, last_success_at: null, last_sync_at: null, last_error: null, updated_at: null,
};
const GA4_NEEDS_PROPERTY: Ga4Status = {
  ...GA4_NOT_CONNECTED, status: 'needs_property_selection', enabled: true,
  google_account_email: 'owner@ish7an.example',
};
const GA4_CONNECTED: Ga4Status = {
  ...GA4_NOT_CONNECTED, status: 'connected', enabled: true, google_account_email: 'owner@ish7an.example',
  ga4_account_id: '123456', ga4_property_id: '987654321', site_domain: 'ish7an.kounworld.com',
  last_tested_at: '2026-07-27T10:00:00Z', last_success_at: '2026-07-27T10:00:00Z', last_sync_at: '2026-07-27T10:00:00Z',
};

const PROPERTIES: Ga4Property[] = [
  { account_id: '123456', account_name: 'Ish7an', property_id: '987654321', property_name: 'Ish7an Website', site_domain: 'ish7an.kounworld.com', suggested: true },
  { account_id: '123456', account_name: 'Ish7an', property_id: '111222333', property_name: 'Other Property', site_domain: 'example.com', suggested: false },
];

function renderPage(search = '') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter initialEntries={[`/settings/integrations${search}`]}>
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
  listMock.mockResolvedValue([GSC_ROW, WHATSAPP_ROW]);
  // Plain writable stand-in — jsdom's real Location throws on href assignment.
  Object.defineProperty(window, 'location', { writable: true, value: { href: '' } });
});

describe('IntegrationsPage — rendering & loading/error states', () => {
  it('shows a loading skeleton while requests are in flight', () => {
    signInAs(ADMIN);
    ga4StatusMock.mockReturnValue(new Promise(() => {}));
    const { container } = renderPage();
    expect(container.querySelectorAll('.skeleton').length).toBeGreaterThan(0);
  });

  it('shows an error state with retry when a request fails', async () => {
    signInAs(ADMIN);
    ga4StatusMock.mockRejectedValue(new Error('network down'));
    renderPage();
    expect(await screen.findByRole('button', { name: 'Retry' })).toBeInTheDocument();
  });

  it('renders the popular integration catalog for GSC/WhatsApp', async () => {
    signInAs(VIEWER);
    ga4StatusMock.mockResolvedValue(GA4_NOT_CONNECTED);
    renderPage();
    expect(await screen.findByText('Google Search Console')).toBeInTheDocument();
    expect(screen.getByText('WhatsApp Business Cloud API')).toBeInTheDocument();
    expect(screen.getAllByText('Admin access required')).toHaveLength(2);
  });

  it('lets an admin add a custom REST API connection', async () => {
    signInAs(ADMIN);
    ga4StatusMock.mockResolvedValue(GA4_NOT_CONNECTED);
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
      ...GSC_ROW,
      provider: 'custom_inventory',
      display_name: 'Inventory API',
      custom: true,
      implemented: true,
      status: 'connected',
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
    ga4StatusMock.mockResolvedValue(GA4_NOT_CONNECTED);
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
    ga4StatusMock.mockResolvedValue(GA4_NOT_CONNECTED);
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

describe('IntegrationsPage — GA4 OAuth connect flow', () => {
  it('viewer sees status but no connect button', async () => {
    signInAs(VIEWER);
    ga4StatusMock.mockResolvedValue(GA4_NOT_CONNECTED);
    renderPage();
    await screen.findByText('Google Analytics 4');
    expect(screen.queryByRole('button', { name: 'Connect Google Account' })).not.toBeInTheDocument();
    expect(screen.getByText('Only admins can configure, test, or disconnect integrations.')).toBeInTheDocument();
  });

  it('admin can start the OAuth flow — redirects the browser to the authorize URL', async () => {
    signInAs(ADMIN);
    ga4StatusMock.mockResolvedValue(GA4_NOT_CONNECTED);
    startOauthMock.mockResolvedValue({
      authorize_url: 'https://accounts.google.com/o/oauth2/v2/auth?client_id=x&state=y',
    });
    renderPage();

    const connectBtn = await screen.findByRole('button', { name: 'Connect Google Account' });
    fireEvent.click(connectBtn);

    await waitFor(() => expect(startOauthMock).toHaveBeenCalledOnce());
    await waitFor(() =>
      expect(window.location.href).toBe('https://accounts.google.com/o/oauth2/v2/auth?client_id=x&state=y'),
    );
  });

  it('shows "Reconnect" instead of "Connect" when the connection needs setup', async () => {
    signInAs(ADMIN);
    ga4StatusMock.mockResolvedValue({ ...GA4_NOT_CONNECTED, status: 'needs_setup', last_error: 'refresh_failed' });
    renderPage();
    expect(await screen.findByRole('button', { name: 'Reconnect Google Account' })).toBeInTheDocument();
  });

  it('shows the property picker when a property still needs to be selected, highlighting the suggested match', async () => {
    signInAs(ADMIN);
    ga4StatusMock.mockResolvedValue(GA4_NEEDS_PROPERTY);
    ga4PropertiesMock.mockResolvedValue(PROPERTIES);
    renderPage();

    expect(await screen.findByText('Ish7an Website — Ish7an')).toBeInTheDocument();
    expect(screen.getByText('Suggested')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Use this property' })).toBeDisabled();

    fireEvent.click(screen.getByText('ish7an.kounworld.com'));
    const confirmBtn = screen.getByRole('button', { name: 'Use this property' });
    expect(confirmBtn).toBeEnabled();

    selectPropertyMock.mockResolvedValue(GA4_CONNECTED);
    fireEvent.click(confirmBtn);
    await waitFor(() =>
      expect(selectPropertyMock).toHaveBeenCalledWith({ account_id: '123456', property_id: '987654321' }),
    );
  });

  it('shows the empty-properties hint when the Google account has no GA4 properties', async () => {
    signInAs(ADMIN);
    ga4StatusMock.mockResolvedValue(GA4_NEEDS_PROPERTY);
    ga4PropertiesMock.mockResolvedValue([]);
    renderPage();
    expect(await screen.findByText('No GA4 properties were found on this Google account.')).toBeInTheDocument();
  });

  it('shows connected details and runs the test/disconnect actions', async () => {
    signInAs(ADMIN);
    ga4StatusMock.mockResolvedValue(GA4_CONNECTED);
    testGa4Mock.mockResolvedValue({
      provider: 'ga4', ok: true, status: 'connected', tested_at: '2026-07-27T10:00:00Z', message_code: 'connection_ok',
    });
    disconnectGa4Mock.mockResolvedValue({ ...GA4_NOT_CONNECTED });
    renderPage();

    expect(await screen.findByText('owner@ish7an.example')).toBeInTheDocument();
    expect(screen.getByText('ish7an.kounworld.com')).toBeInTheDocument();
    expect(screen.getByText('987654321')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Test configuration' }));
    await waitFor(() => expect(testGa4Mock).toHaveBeenCalledOnce());
    expect(toast.success).toHaveBeenCalledWith('Connection verified — GA4 is reachable.');

    fireEvent.click(screen.getByRole('button', { name: 'Disconnect' }));
    await waitFor(() => expect(disconnectGa4Mock).toHaveBeenCalledOnce());
    expect(toast.success).toHaveBeenCalledWith('Google Analytics 4 disconnected.');
  });

  it('never renders a token-like field for GA4', async () => {
    signInAs(ADMIN);
    ga4StatusMock.mockResolvedValue(GA4_CONNECTED);
    const { container } = renderPage();
    await screen.findByText('owner@ish7an.example');
    expect(container.innerHTML).not.toMatch(/refresh_token|encrypted_refresh_token/i);
  });
});

describe('IntegrationsPage — OAuth callback redirect handling', () => {
  it('toasts success and refetches status for ?ga4=connected', async () => {
    signInAs(ADMIN);
    ga4StatusMock.mockResolvedValue(GA4_NEEDS_PROPERTY);
    ga4PropertiesMock.mockResolvedValue(PROPERTIES);
    renderPage('?ga4=connected');
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Google account connected. Now select the GA4 property to report on.'));
  });

  it('toasts a mapped error message for ?ga4=error&reason=...', async () => {
    signInAs(ADMIN);
    ga4StatusMock.mockResolvedValue(GA4_NOT_CONNECTED);
    renderPage('?ga4=error&reason=ga4_state_expired');
    await waitFor(() =>
      expect(toast.error).toHaveBeenCalledWith('The authorization request expired. Please try again.'),
    );
  });
});

describe('IntegrationsPage — Arabic / RTL', () => {
  it('renders the natural Arabic labels the product spec requires', async () => {
    setLanguage('ar');
    signInAs(ADMIN);
    ga4StatusMock.mockResolvedValue(GA4_NOT_CONNECTED);
    renderPage();

    await screen.findByText('Google Analytics 4');
    expect(screen.getByText('التكاملات')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'ربط حساب Google' })).toBeInTheDocument();
    expect(screen.getAllByText('إعداد الربط')).toHaveLength(2);
    expect(document.documentElement.dir).toBe('rtl');
  });
});
