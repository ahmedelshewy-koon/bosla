import { useQuery } from '@tanstack/react-query';
import { BarChart3, Globe2, Radio, Receipt, ShoppingCart, TrendingUp, Users } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';

import { integrationsApi, siteAnalyticsApi } from '@/api/endpoints';
import { DonutChart, HBarChart, TrendChart } from '@/components/charts/Charts';
import { SectionCard } from '@/components/common/Card';
import { DataTable } from '@/components/common/DataTable';
import { EmptyState, ErrorState, KpiSkeleton, TableSkeleton } from '@/components/common/States';
import { KpiCard } from '@/components/common/KpiCard';
import { EcommerceFunnel } from '@/components/site-analytics/EcommerceFunnel';
import { defaultSiteAnalyticsFilters, SiteAnalyticsFilterBar } from '@/components/site-analytics/SiteAnalyticsFilterBar';
import { formatCurrency, formatNumber, formatPercent } from '@/lib/utils';
import type { Ga4Row, GrowthMetric, MetricComparison, SiteAnalyticsFilters } from '@/types';

function toGrowth(m: MetricComparison | undefined): GrowthMetric | null {
  if (!m || m.previous === null || m.difference === null) return null;
  return { current: m.current, previous: m.previous, difference: m.difference, growth_pct: m.growth_pct };
}

function firstDimensionValue(row: Ga4Row): string {
  return Object.values(row.dimensions)[0] || '—';
}

// A GA4 dimension report row reshaped for display: metrics stay nested (not
// spread into the object) so every DataTable here has one concrete, fully
// known row type — no dynamic-key indexing against an inferred shape.
type NamedRow = { id: number; name: string; metrics: Record<string, number> };

function toNamedRows(rows: Ga4Row[] | undefined): NamedRow[] {
  return (rows ?? []).map((r, i) => ({ id: i, name: firstDimensionValue(r), metrics: r.metrics }));
}

// Charts accept loosely-typed rows — flatten just the one metric they need.
function toChartData(rows: NamedRow[], valueKey: string) {
  return rows.map((r) => ({ name: r.name, [valueKey]: r.metrics[valueKey] ?? 0 }));
}

export default function SiteAnalyticsPage() {
  const { t } = useTranslation(['pages', 'domain', 'common']);
  const [filters, setFilters] = useState<SiteAnalyticsFilters>(defaultSiteAnalyticsFilters());

  const statusQuery = useQuery({ queryKey: ['ga4-status'], queryFn: () => integrationsApi.ga4Status() });
  const connected = statusQuery.data?.status === 'connected';

  const overview = useQuery({
    queryKey: ['site-overview', filters],
    queryFn: () => siteAnalyticsApi.overview(filters),
    enabled: connected,
  });
  const realtime = useQuery({
    queryKey: ['site-realtime'],
    queryFn: () => siteAnalyticsApi.realtime(),
    enabled: connected,
    refetchInterval: 30_000,
  });
  const acquisition = useQuery({
    queryKey: ['site-acquisition', filters],
    queryFn: () => siteAnalyticsApi.acquisition(filters),
    enabled: connected,
  });
  const campaigns = useQuery({
    queryKey: ['site-campaigns', filters],
    queryFn: () => siteAnalyticsApi.campaigns(filters),
    enabled: connected,
  });
  const geo = useQuery({
    queryKey: ['site-geo', filters],
    queryFn: () => siteAnalyticsApi.geo(filters),
    enabled: connected,
  });
  const devices = useQuery({
    queryKey: ['site-devices', filters],
    queryFn: () => siteAnalyticsApi.devices(filters),
    enabled: connected,
  });
  const pages = useQuery({
    queryKey: ['site-pages', filters],
    queryFn: () => siteAnalyticsApi.pages(filters),
    enabled: connected,
  });
  const dailyTrend = useQuery({
    queryKey: ['site-daily-trend', filters],
    queryFn: () => siteAnalyticsApi.dailyTrend(filters),
    enabled: connected,
  });
  const landingPages = useQuery({
    queryKey: ['site-landing-pages', filters],
    queryFn: () => siteAnalyticsApi.landingPages(filters),
    enabled: connected,
  });
  const transactions = useQuery({
    queryKey: ['site-transactions', filters],
    queryFn: () => siteAnalyticsApi.transactions(filters),
    enabled: connected,
  });
  const products = useQuery({
    queryKey: ['site-products', filters],
    queryFn: () => siteAnalyticsApi.products(filters),
    enabled: connected,
  });
  const funnel = useQuery({
    queryKey: ['site-funnel', filters],
    queryFn: () => siteAnalyticsApi.ecommerceFunnel(filters),
    enabled: connected,
  });
  const purchases = useQuery({
    queryKey: ['site-purchases', filters],
    queryFn: () => siteAnalyticsApi.purchases(filters),
    enabled: connected,
  });
  const reconciliation = useQuery({
    queryKey: ['site-reconciliation', filters],
    queryFn: () => siteAnalyticsApi.reconciliation(filters),
    enabled: connected,
  });

  if (statusQuery.isLoading) return <KpiSkeleton count={5} />;
  if (statusQuery.isError) return <ErrorState onRetry={() => void statusQuery.refetch()} />;

  if (!connected) {
    return (
      <div className="space-y-4">
        <div>
          <h2 className="text-xl font-extrabold text-text-main">{t('pages:siteAnalytics.title')}</h2>
          <p className="mt-1 text-sm text-text-muted">{t('pages:siteAnalytics.subtitle')}</p>
        </div>
        <EmptyState
          icon={<BarChart3 className="h-10 w-10" />}
          message={t('pages:siteAnalytics.notConnected')}
        />
        <div className="text-center">
          <Link to="/settings/integrations" className="btn-primary inline-flex">
            {t('pages:siteAnalytics.goToIntegrations')}
          </Link>
        </div>
      </div>
    );
  }

  const o = overview.data;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-extrabold text-text-main">{t('pages:siteAnalytics.title')}</h2>
          <p className="mt-1 text-sm text-text-muted" dir="ltr">
            {statusQuery.data?.site_domain}
          </p>
        </div>
        <div className="flex items-center gap-2 rounded-xl border border-card-border bg-card px-3 py-2">
          <Radio className="h-4 w-4 text-success" />
          <span className="text-xs text-text-muted">{t('pages:siteAnalytics.realtimeUsers')}</span>
          <span className="text-lg font-extrabold tabular-nums text-text-main">
            {realtime.isLoading ? '—' : formatNumber(realtime.data?.active_users ?? 0)}
          </span>
        </div>
      </div>

      <SiteAnalyticsFilterBar value={filters} onChange={setFilters} />

      {/* ===== Overview KPIs ===== */}
      {overview.isLoading || !o ? (
        <KpiSkeleton count={5} />
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
          <KpiCard label={t('pages:siteAnalytics.kpi.users')} value={formatNumber(o.users.current)} growth={toGrowth(o.users)} accent="primary" icon={<Users className="h-5 w-5" />} />
          <KpiCard label={t('pages:siteAnalytics.kpi.newUsers')} value={formatNumber(o.new_users.current)} growth={toGrowth(o.new_users)} accent="info" icon={<Users className="h-5 w-5" />} />
          <KpiCard label={t('pages:siteAnalytics.kpi.sessions')} value={formatNumber(o.sessions.current)} growth={toGrowth(o.sessions)} accent="cyan" icon={<TrendingUp className="h-5 w-5" />} />
          <KpiCard label={t('pages:siteAnalytics.kpi.engagementRate')} value={formatPercent(o.engagement_rate.current * 100)} growth={toGrowth(o.engagement_rate)} accent="success" icon={<TrendingUp className="h-5 w-5" />} />
          <KpiCard label={t('pages:siteAnalytics.kpi.views')} value={formatNumber(o.views.current)} growth={toGrowth(o.views)} accent="warning" icon={<Globe2 className="h-5 w-5" />} />
        </div>
      )}

      <SectionCard title={t('pages:siteAnalytics.sections.dailyTrend')}>
        {dailyTrend.isLoading ? (
          <TableSkeleton />
        ) : (
          <TrendChart
            data={(dailyTrend.data ?? []).map((row) => ({
              date: row.dimensions.date,
              sessions: row.metrics.sessions ?? 0,
              users: row.metrics.activeUsers ?? 0,
              views: row.metrics.screenPageViews ?? 0,
            }))}
            xKey="date"
            series={[
              { key: 'sessions', name: t('pages:siteAnalytics.kpi.sessions') },
              { key: 'users', name: t('pages:siteAnalytics.kpi.users') },
              { key: 'views', name: t('pages:siteAnalytics.kpi.views') },
            ]}
          />
        )}
      </SectionCard>

      {/* ===== Acquisition & campaigns ===== */}
      <div className="grid gap-4 lg:grid-cols-2">
        <DimensionSection
          title={t('pages:siteAnalytics.sections.acquisition')}
          rows={acquisition.data}
          loading={acquisition.isLoading}
          dimensionLabel={t('pages:siteAnalytics.dims.sourceMedium')}
          valueKey="sessions"
          valueLabel={t('pages:siteAnalytics.kpi.sessions')}
          extraColumns={[
            { key: 'activeUsers', header: t('pages:siteAnalytics.kpi.users') },
            { key: 'conversions', header: t('pages:siteAnalytics.kpi.conversions') },
          ]}
        />
        <DimensionSection
          title={t('pages:siteAnalytics.sections.campaigns')}
          rows={campaigns.data}
          loading={campaigns.isLoading}
          dimensionLabel={t('pages:siteAnalytics.dims.campaign')}
          valueKey="sessions"
          valueLabel={t('pages:siteAnalytics.kpi.sessions')}
          extraColumns={[
            { key: 'activeUsers', header: t('pages:siteAnalytics.kpi.users') },
            { key: 'conversions', header: t('pages:siteAnalytics.kpi.conversions') },
          ]}
        />
      </div>

      {/* ===== Geography & devices ===== */}
      <div className="grid gap-4 lg:grid-cols-2">
        <SectionCard title={t('pages:siteAnalytics.sections.countries')}>
          {geo.isLoading ? (
            <TableSkeleton />
          ) : !geo.data?.length ? (
            <EmptyState />
          ) : (
            <HBarChart
              data={toChartData(toNamedRows(geo.data), 'activeUsers')}
              categoryKey="name"
              valueKey="activeUsers"
              name={t('pages:siteAnalytics.kpi.users')}
            />
          )}
        </SectionCard>
        <SectionCard title={t('pages:siteAnalytics.sections.devices')}>
          {devices.isLoading ? (
            <TableSkeleton />
          ) : !devices.data?.length ? (
            <EmptyState />
          ) : (
            <DonutChart
              data={toChartData(toNamedRows(devices.data), 'activeUsers')}
              nameKey="name"
              valueKey="activeUsers"
            />
          )}
        </SectionCard>
        <SectionCard title={t('pages:siteAnalytics.sections.topPages')} className="lg:col-span-2">
          <DataTable<NamedRow>
            columns={[
              { key: 'name', header: t('pages:siteAnalytics.dims.page'), render: (r) => r.name },
              { key: 'views', header: t('pages:siteAnalytics.kpi.views'), align: 'end', render: (r) => formatNumber(r.metrics.screenPageViews) },
              { key: 'users', header: t('pages:siteAnalytics.kpi.users'), align: 'end', render: (r) => formatNumber(r.metrics.activeUsers) },
            ]}
            rows={toNamedRows(pages.data)}
            loading={pages.isLoading}
          />
        </SectionCard>
        <SectionCard title={t('pages:siteAnalytics.sections.landingPages')} className="lg:col-span-2">
          <DataTable<NamedRow>
            columns={[
              { key: 'name', header: t('pages:siteAnalytics.dims.landingPage'), render: (r) => r.name },
              { key: 'sessions', header: t('pages:siteAnalytics.kpi.sessions'), align: 'end', render: (r) => formatNumber(r.metrics.sessions) },
              { key: 'users', header: t('pages:siteAnalytics.kpi.users'), align: 'end', render: (r) => formatNumber(r.metrics.activeUsers) },
              { key: 'transactions', header: t('pages:siteAnalytics.kpi.transactions'), align: 'end', render: (r) => formatNumber(r.metrics.transactions) },
            ]}
            rows={toNamedRows(landingPages.data)}
            loading={landingPages.isLoading}
          />
        </SectionCard>
      </div>

      {/* ===== Products, funnel, purchases ===== */}
      <div className="grid gap-4 lg:grid-cols-2">
        <SectionCard title={t('pages:siteAnalytics.sections.topProducts')}>
          <DataTable<NamedRow>
            columns={[
              { key: 'name', header: t('domain:fields.product_name'), render: (r) => r.name },
              { key: 'itemsViewed', header: t('pages:siteAnalytics.dims.itemsViewed'), align: 'end', render: (r) => formatNumber(r.metrics.itemsViewed) },
              { key: 'itemsPurchased', header: t('pages:siteAnalytics.dims.itemsPurchased'), align: 'end', render: (r) => formatNumber(r.metrics.itemsPurchased) },
              { key: 'itemRevenue', header: t('domain:order.total'), align: 'end', render: (r) => formatCurrency(r.metrics.itemRevenue) },
            ]}
            rows={toNamedRows(products.data)}
            loading={products.isLoading}
          />
        </SectionCard>
        <SectionCard title={t('pages:siteAnalytics.sections.funnel')} className="flex flex-col justify-center">
          <EcommerceFunnel steps={funnel.data} loading={funnel.isLoading} />
        </SectionCard>
      </div>

      {purchases.data && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <KpiCard
            label={t('pages:siteAnalytics.kpi.transactions')}
            value={formatNumber(purchases.data.transactions.current)}
            growth={toGrowth(purchases.data.transactions)}
            accent="info"
            icon={<ShoppingCart className="h-5 w-5" />}
          />
          <KpiCard
            label={t('pages:siteAnalytics.kpi.revenue')}
            value={formatCurrency(purchases.data.revenue.current)}
            growth={toGrowth(purchases.data.revenue)}
            accent="success"
            icon={<Receipt className="h-5 w-5" />}
          />
          <KpiCard
            label={t('pages:siteAnalytics.kpi.averageRevenue')}
            value={formatCurrency(purchases.data.average_revenue.current)}
            growth={toGrowth(purchases.data.average_revenue)}
            accent="primary"
            icon={<TrendingUp className="h-5 w-5" />}
          />
        </div>
      )}

      <SectionCard title={t('pages:siteAnalytics.sections.transactions')}>
        <DataTable<NamedRow>
          columns={[
            { key: 'name', header: t('domain:fields.order_number'), render: (r) => r.name },
            { key: 'transactions', header: t('pages:siteAnalytics.kpi.transactions'), align: 'end', render: (r) => formatNumber(r.metrics.transactions) },
            { key: 'revenue', header: t('pages:siteAnalytics.kpi.revenue'), align: 'end', render: (r) => formatCurrency(r.metrics.purchaseRevenue) },
          ]}
          rows={toNamedRows(transactions.data)}
          loading={transactions.isLoading}
        />
      </SectionCard>

      {/* ===== Reconciliation: GA4 transactionId vs. Bosla order_number ===== */}
      <SectionCard title={t('pages:siteAnalytics.sections.reconciliation')}>
        {reconciliation.isLoading ? (
          <TableSkeleton />
        ) : !reconciliation.data ? (
          <EmptyState />
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <ReconciliationStat label={t('pages:siteAnalytics.reconciliation.matched')} value={reconciliation.data.matched_count} accent="success" />
              <ReconciliationStat label={t('pages:siteAnalytics.reconciliation.missingFromGa4')} value={reconciliation.data.missing_from_ga4_count} accent="warning" />
              <ReconciliationStat label={t('pages:siteAnalytics.reconciliation.missingFromBosla')} value={reconciliation.data.missing_from_bosla_count} accent="warning" />
              <ReconciliationStat label={t('pages:siteAnalytics.reconciliation.revenueDiffs')} value={reconciliation.data.revenue_diff_count} accent="danger" />
            </div>

            <SectionCard title={t('pages:siteAnalytics.reconciliation.bySource')}>
              {reconciliation.data.conversion_by_source.length === 0 ? (
                <EmptyState />
              ) : (
                <HBarChart
                  data={toChartData(toNamedRows(reconciliation.data.conversion_by_source), 'purchases')}
                  categoryKey="name"
                  valueKey="purchases"
                  name={t('pages:siteAnalytics.reconciliation.purchases')}
                />
              )}
            </SectionCard>

            <SectionCard title={t('pages:siteAnalytics.reconciliation.missingFromGa4')}>
              <DataTable
                columns={[
                  { key: 'order_number', header: t('domain:fields.order_number') },
                  { key: 'bosla_total', header: t('domain:order.total'), align: 'end', render: (r) => formatCurrency(r.bosla_total) },
                ]}
                rows={reconciliation.data.missing_from_ga4.map((r) => ({ ...r, id: r.order_number }))}
              />
            </SectionCard>

            <SectionCard title={t('pages:siteAnalytics.reconciliation.missingFromBosla')}>
              <DataTable
                columns={[
                  { key: 'order_number', header: t('domain:fields.order_number') },
                  { key: 'ga4_revenue', header: t('domain:order.total'), align: 'end', render: (r) => formatCurrency(r.ga4_revenue) },
                  { key: 'source_medium', header: t('pages:siteAnalytics.dims.sourceMedium') },
                ]}
                rows={reconciliation.data.missing_from_bosla.map((r) => ({ ...r, id: r.order_number }))}
              />
            </SectionCard>

            {reconciliation.data.revenue_diff_count > 0 && (
              <SectionCard title={t('pages:siteAnalytics.reconciliation.revenueDiffs')}>
                <DataTable
                  columns={[
                    { key: 'order_number', header: t('domain:fields.order_number') },
                    { key: 'bosla_total', header: t('pages:siteAnalytics.reconciliation.boslaTotal'), align: 'end', render: (r) => formatCurrency(r.bosla_total) },
                    { key: 'ga4_revenue', header: t('pages:siteAnalytics.reconciliation.ga4Revenue'), align: 'end', render: (r) => formatCurrency(r.ga4_revenue) },
                    { key: 'difference', header: t('pages:siteAnalytics.reconciliation.difference'), align: 'end', render: (r) => formatCurrency(r.difference) },
                  ]}
                  rows={reconciliation.data.matched
                    .filter((r) => Math.abs(r.difference ?? 0) > 0.01)
                    .map((r) => ({ ...r, id: r.order_number }))}
                />
              </SectionCard>
            )}
          </div>
        )}
      </SectionCard>
    </div>
  );
}

function ReconciliationStat({
  label,
  value,
  accent,
}: {
  label: string;
  value: number;
  accent: 'success' | 'warning' | 'danger';
}) {
  const styles = {
    success: 'bg-success/10 text-success',
    warning: 'bg-warning/10 text-warning',
    danger: 'bg-danger/10 text-danger',
  } as const;
  return (
    <div className={`rounded-xl p-3 text-center ${styles[accent]}`}>
      <p className="text-2xl font-extrabold tabular-nums">{formatNumber(value)}</p>
      <p className="mt-1 text-xs">{label}</p>
    </div>
  );
}

function DimensionSection({
  title,
  rows,
  loading,
  dimensionLabel,
  valueKey,
  valueLabel,
  extraColumns,
}: {
  title: string;
  rows: Ga4Row[] | undefined;
  loading: boolean;
  dimensionLabel: string;
  valueKey: string;
  valueLabel: string;
  extraColumns: { key: string; header: string }[];
}) {
  const namedRows = toNamedRows(rows);
  return (
    <SectionCard title={title}>
      {loading ? (
        <TableSkeleton />
      ) : namedRows.length === 0 ? (
        <EmptyState />
      ) : (
        <div className="space-y-4">
          <HBarChart data={toChartData(namedRows, valueKey).slice(0, 8)} categoryKey="name" valueKey={valueKey} name={valueLabel} />
          <DataTable<NamedRow>
            columns={[
              { key: 'name', header: dimensionLabel, render: (r) => r.name },
              { key: valueKey, header: valueLabel, align: 'end', render: (r) => formatNumber(r.metrics[valueKey]) },
              ...extraColumns.map((c) => ({
                key: c.key,
                header: c.header,
                align: 'end' as const,
                render: (r: NamedRow) => formatNumber(r.metrics[c.key]),
              })),
            ]}
            rows={namedRows}
          />
        </div>
      )}
    </SectionCard>
  );
}
