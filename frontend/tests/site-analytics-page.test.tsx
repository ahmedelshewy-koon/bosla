import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('@/api/endpoints', () => ({
  integrationsApi: { ga4Status: vi.fn() },
  siteAnalyticsApi: {
    overview: vi.fn(),
    realtime: vi.fn(),
    acquisition: vi.fn(),
    campaigns: vi.fn(),
    geo: vi.fn(),
    devices: vi.fn(),
    pages: vi.fn(),
    dailyTrend: vi.fn(),
    landingPages: vi.fn(),
    transactions: vi.fn(),
    products: vi.fn(),
    ecommerceFunnel: vi.fn(),
    purchases: vi.fn(),
    reconciliation: vi.fn(),
  },
}));

import { integrationsApi, siteAnalyticsApi } from '@/api/endpoints';
import { setLanguage } from '@/lib/i18n';
import SiteAnalyticsPage from '@/pages/SiteAnalyticsPage';
import type { Ga4Status, MetricComparison, SiteOverview, SiteReconciliation } from '@/types';

const ga4StatusMock = integrationsApi.ga4Status as ReturnType<typeof vi.fn>;
const overviewMock = siteAnalyticsApi.overview as ReturnType<typeof vi.fn>;
const realtimeMock = siteAnalyticsApi.realtime as ReturnType<typeof vi.fn>;
const acquisitionMock = siteAnalyticsApi.acquisition as ReturnType<typeof vi.fn>;
const campaignsMock = siteAnalyticsApi.campaigns as ReturnType<typeof vi.fn>;
const geoMock = siteAnalyticsApi.geo as ReturnType<typeof vi.fn>;
const devicesMock = siteAnalyticsApi.devices as ReturnType<typeof vi.fn>;
const pagesMock = siteAnalyticsApi.pages as ReturnType<typeof vi.fn>;
const dailyTrendMock = siteAnalyticsApi.dailyTrend as ReturnType<typeof vi.fn>;
const landingPagesMock = siteAnalyticsApi.landingPages as ReturnType<typeof vi.fn>;
const transactionsMock = siteAnalyticsApi.transactions as ReturnType<typeof vi.fn>;
const productsMock = siteAnalyticsApi.products as ReturnType<typeof vi.fn>;
const funnelMock = siteAnalyticsApi.ecommerceFunnel as ReturnType<typeof vi.fn>;
const purchasesMock = siteAnalyticsApi.purchases as ReturnType<typeof vi.fn>;
const reconciliationMock = siteAnalyticsApi.reconciliation as ReturnType<typeof vi.fn>;

const CONNECTED_STATUS: Ga4Status = {
  provider: 'ga4', status: 'connected', enabled: true, google_subject_id: 'google-user',
  google_account_email: 'owner@ish7an.example', ga4_account_id: '123456',
  ga4_property_id: '987654321', ga4_property_name: 'Ish7an',
  site_domain: 'ish7an.kounworld.com',
  last_tested_at: null, last_success_at: null, last_sync_at: null, last_error: null, updated_at: null,
};
const NOT_CONNECTED_STATUS: Ga4Status = {
  ...CONNECTED_STATUS, status: 'not_connected', google_subject_id: null,
  google_account_email: null, ga4_account_id: null, ga4_property_id: null,
  ga4_property_name: null, site_domain: null,
};

function metric(current: number): MetricComparison {
  return { current, previous: null, difference: null, growth_pct: null };
}

const OVERVIEW_NO_COMPARE: SiteOverview = {
  date_from: '2026-07-01', date_to: '2026-07-10', compare: false,
  users: metric(1000), new_users: metric(300), sessions: metric(1200),
  engagement_rate: metric(0.62), views: metric(4500),
};
const OVERVIEW_WITH_COMPARE: SiteOverview = {
  date_from: '2026-07-01', date_to: '2026-07-10', compare: true,
  users: { current: 1000, previous: 800, difference: 200, growth_pct: 25 },
  new_users: metric(300), sessions: metric(1200), engagement_rate: metric(0.62), views: metric(4500),
};

const EMPTY_RECONCILIATION: SiteReconciliation = {
  date_from: '2026-07-01', date_to: '2026-07-10',
  matched_count: 0, missing_from_ga4_count: 0, missing_from_bosla_count: 0, revenue_diff_count: 0,
  matched: [], missing_from_ga4: [], missing_from_bosla: [], conversion_by_source: [],
};

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={qc}>
        <SiteAnalyticsPage />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  setLanguage('en');
  ga4StatusMock.mockResolvedValue(CONNECTED_STATUS);
  overviewMock.mockResolvedValue(OVERVIEW_NO_COMPARE);
  realtimeMock.mockResolvedValue({ active_users: 5 });
  acquisitionMock.mockResolvedValue([]);
  campaignsMock.mockResolvedValue([]);
  geoMock.mockResolvedValue([]);
  devicesMock.mockResolvedValue([]);
  pagesMock.mockResolvedValue([]);
  dailyTrendMock.mockResolvedValue([]);
  landingPagesMock.mockResolvedValue([]);
  transactionsMock.mockResolvedValue([]);
  productsMock.mockResolvedValue([]);
  funnelMock.mockResolvedValue([]);
  purchasesMock.mockResolvedValue({
    date_from: '2026-07-01', date_to: '2026-07-10', compare: false,
    transactions: metric(10), revenue: metric(1000), average_revenue: metric(100),
  });
  reconciliationMock.mockResolvedValue(EMPTY_RECONCILIATION);
});

describe('SiteAnalyticsPage — not connected', () => {
  it('shows an empty state and a link to Integrations instead of report sections', async () => {
    ga4StatusMock.mockResolvedValue(NOT_CONNECTED_STATUS);
    renderPage();

    expect(await screen.findByText("Google Analytics 4 is not connected yet, or a property hasn't been selected.")).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Go to Integrations' })).toHaveAttribute('href', '/settings/integrations');
    expect(overviewMock).not.toHaveBeenCalled();
  });
});

describe('SiteAnalyticsPage — connected: overview & filters', () => {
  it('renders overview KPI labels once the report resolves', async () => {
    renderPage();
    await waitFor(() => expect(overviewMock).toHaveBeenCalledOnce());
    expect(await screen.findByText('Users')).toBeInTheDocument();
    expect(screen.getByText('New Users')).toBeInTheDocument();
    expect(screen.getByText('Sessions')).toBeInTheDocument();
    expect(screen.getByText('Engagement Rate')).toBeInTheDocument();
  });

  it('changing the date range refetches the overview with the new dates', async () => {
    const { container } = renderPage();
    await waitFor(() => expect(overviewMock).toHaveBeenCalledTimes(1));

    const dateInputs = container.querySelectorAll('input[type="date"]');
    expect(dateInputs).toHaveLength(2);
    fireEvent.change(dateInputs[0], { target: { value: '2026-06-01' } });

    await waitFor(() =>
      expect(overviewMock).toHaveBeenLastCalledWith(expect.objectContaining({ date_from: '2026-06-01' })),
    );
  });

  it('a quick-period button changes the range and triggers a new fetch', async () => {
    renderPage();
    await waitFor(() => expect(overviewMock).toHaveBeenCalledTimes(1));
    const firstCallArgs = overviewMock.mock.calls[0][0];

    fireEvent.click(screen.getByRole('button', { name: '7 days' }));

    await waitFor(() => expect(overviewMock).toHaveBeenCalledTimes(2));
    const secondCallArgs = overviewMock.mock.calls[1][0];
    expect(secondCallArgs.date_from).not.toBe(firstCallArgs.date_from);
  });

  it('toggling "compare" requests a comparison and renders a growth pill', async () => {
    overviewMock.mockImplementation((f: { compare?: boolean }) =>
      Promise.resolve(f.compare ? OVERVIEW_WITH_COMPARE : OVERVIEW_NO_COMPARE),
    );
    renderPage();
    await waitFor(() => expect(overviewMock).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByLabelText('Compare to previous period'));

    await waitFor(() =>
      expect(overviewMock).toHaveBeenLastCalledWith(expect.objectContaining({ compare: true })),
    );
    expect(await screen.findByText('+25.0%')).toBeInTheDocument();
  });
});

describe('SiteAnalyticsPage — realtime polling', () => {
  it('polls active users every 30 seconds', async () => {
    vi.useFakeTimers();
    try {
      renderPage();
      await act(async () => {
        await vi.advanceTimersByTimeAsync(0);
      });
      expect(realtimeMock).toHaveBeenCalledTimes(1);

      await act(async () => {
        await vi.advanceTimersByTimeAsync(30_000);
      });
      expect(realtimeMock).toHaveBeenCalledTimes(2);
    } finally {
      vi.useRealTimers();
    }
  });
});

describe('SiteAnalyticsPage — reconciliation', () => {
  it('renders matched/missing order rows and the revenue-diff section', async () => {
    reconciliationMock.mockResolvedValue({
      date_from: '2026-07-01', date_to: '2026-07-10',
      matched_count: 1, missing_from_ga4_count: 1, missing_from_bosla_count: 1, revenue_diff_count: 1,
      matched: [{ order_number: 'BOS-1001', bosla_total: 200, ga4_revenue: 210, difference: 10, source_medium: 'google / cpc' }],
      missing_from_ga4: [{ order_number: 'BOS-1002', bosla_total: 50, ga4_revenue: null, difference: null, source_medium: null }],
      missing_from_bosla: [{ order_number: 'GA-9001', bosla_total: null, ga4_revenue: 75, difference: null, source_medium: 'direct / none' }],
      conversion_by_source: [{ dimensions: { sessionSourceMedium: 'google / cpc' }, metrics: { sessions: 500, purchases: 1, revenue: 210, conversion_rate: 0.2 } }],
    } satisfies SiteReconciliation);

    renderPage();

    expect(await screen.findByText('BOS-1002')).toBeInTheDocument();
    expect(screen.getByText('GA-9001')).toBeInTheDocument();
    expect(screen.getByText('BOS-1001')).toBeInTheDocument();
    // Appears twice by design: the summary stat tile and the diff table's own section title.
    expect(screen.getAllByText('Revenue Differences')).toHaveLength(2);
  });

  it('never renders a token-like field anywhere on the page', async () => {
    const { container } = renderPage();
    await waitFor(() => expect(overviewMock).toHaveBeenCalledOnce());
    expect(container.innerHTML).not.toMatch(/refresh_token|encrypted_refresh_token/i);
  });
});

describe('SiteAnalyticsPage — Arabic / RTL', () => {
  it('renders the Arabic title and RTL direction', async () => {
    setLanguage('ar');
    renderPage();
    expect(await screen.findByText('تحليلات الموقع')).toBeInTheDocument();
    expect(document.documentElement.dir).toBe('rtl');
  });
});
