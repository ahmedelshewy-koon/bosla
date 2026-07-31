import { useQuery } from '@tanstack/react-query';
import {
  AlertTriangle,
  Banknote,
  BarChart3,
  ChevronLeft,
  ChevronRight,
  Receipt,
  RotateCcw,
  ShoppingCart,
  Sparkles,
  TrendingUp,
} from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';

import { dashboardApi, importsApi } from '@/api/endpoints';
import { CHART_COLORS, DonutChart, HBarChart, TrendChart } from '@/components/charts/Charts';
import { SectionCard } from '@/components/common/Card';
import { DataTable } from '@/components/common/DataTable';
import { ExportButtons } from '@/components/common/ExportButtons';
import { FilterBar } from '@/components/common/FilterBar';
import { GrowthPill, KpiCard, type Accent } from '@/components/common/KpiCard';
import { KpiSkeleton, NoDataState } from '@/components/common/States';
import {
  anchorInputValue,
  formatPeriodLabel,
  parseAnchorInput,
  periodRange,
  shiftAnchor,
  type TrendScope,
} from '@/lib/trendPeriod';
import { formatCurrency, formatNumber } from '@/lib/utils';
import { useAuthStore } from '@/stores/auth';
import { useFilterStore } from '@/stores/filters';
import { useSelectedTenant } from '@/stores/tenantContext';
import type { Filters, GrowthMetric } from '@/types';

export default function DashboardPage() {
  const { t, i18n } = useTranslation(['dashboard', 'common', 'domain', 'pages']);
  const isAr = i18n.language.startsWith('ar');
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const selection = useSelectedTenant(user);
  const currentStore = user?.organizations
    ?.find((organization) => organization.id === selection?.organizationId)
    ?.stores?.find((store) => store.id === selection?.storeId);
  const applied = useFilterStore((s) => s.applied);
  const [trendScope, setTrendScope] = useState<TrendScope>('daily');
  const [trendAnchor, setTrendAnchor] = useState(() => new Date());
  const [productRank, setProductRank] = useState<RankBy>('spending');
  const [customerRank, setCustomerRank] = useState<RankBy>('spending');

  const imports = useQuery({ queryKey: ['imports-count'], queryFn: () => importsApi.list(1) });
  const summary = useQuery({ queryKey: ['dash-summary', applied], queryFn: () => dashboardApi.summary(applied) });
  const trendPeriod = periodRange(trendScope, trendAnchor);
  const trends = useQuery({
    queryKey: ['dash-trends', applied, trendPeriod.date_from, trendPeriod.date_to, trendPeriod.group_by],
    queryFn: () => dashboardApi.trends({ ...applied, date_from: trendPeriod.date_from, date_to: trendPeriod.date_to }, trendPeriod.group_by),
  });
  const productSales = useQuery({ queryKey: ['dash-product-sales', applied], queryFn: () => dashboardApi.products(applied, 8, 'sales') });
  const brands = useQuery({ queryKey: ['dash-brands', applied], queryFn: () => dashboardApi.payments(applied, 'payment_brand') });
  const products = useQuery({
    queryKey: ['dash-products', applied, productRank],
    queryFn: () => dashboardApi.products(applied, 10, productRank === 'orders' ? 'orders' : 'sales'),
  });
  const customers = useQuery({
    queryKey: ['dash-customers', applied, customerRank],
    queryFn: () => dashboardApi.customers(applied, customerRank === 'orders' ? 'most_orders' : 'top_spending'),
  });
  const countries = useQuery({ queryKey: ['dash-countries', applied], queryFn: () => dashboardApi.countries(applied) });

  const hasImports = (imports.data?.total ?? 0) > 0;
  if (imports.isSuccess && !hasImports) return <NoDataState />;

  const k = summary.data?.kpis;
  const cmp = summary.data?.comparison;
  const setDraft = useFilterStore.getState().setDraft;
  const applyNow = useFilterStore.getState().apply;

  // Drill-down: apply the KPI's filter (clearing any stale order_status) then open the detail page.
  const drill = (path: string, extra?: Partial<Filters>) => {
    setDraft({ order_status: undefined, ...extra });
    applyNow();
    navigate(path);
  };

  // Config-driven KPI deck — one source of truth, rendered through a single card
  // component. Order matches the three-row overview (RTL: right → left, top →
  // bottom). Growth is attached only where the API actually returns a
  // previous-period comparison; every value comes straight from the summary API.
  type KpiConfig = {
    id: string;
    label: string;
    value: string;
    growth?: GrowthMetric | null;
    accent: Accent;
    icon: ReactNode;
    onClick: () => void;
  };
  const kpiCards: KpiConfig[] = k
    ? [
        // Row 1 — sales & orders
        { id: 'total_sales', label: t('dashboard:kpi.totalSales'), value: formatCurrency(k.total_sales), growth: cmp?.total_sales, accent: 'primary', icon: <Banknote className="h-5 w-5" />, onClick: () => drill('/orders') },
        { id: 'distinct_orders', label: t('dashboard:kpi.distinctOrders'), value: formatNumber(k.distinct_orders), growth: cmp?.distinct_orders, accent: 'info', icon: <ShoppingCart className="h-5 w-5" />, onClick: () => drill('/orders') },
        { id: 'total_profit', label: t('dashboard:kpi.totalProfit'), value: formatCurrency(k.total_profit), growth: cmp?.total_profit, accent: 'success', icon: <TrendingUp className="h-5 w-5" />, onClick: () => drill('/orders') },
        // Row 2 — cost & data quality
        { id: 'total_cost', label: t('dashboard:kpi.totalCost'), value: formatCurrency(k.total_cost), accent: 'warning', icon: <Receipt className="h-5 w-5" />, onClick: () => drill('/products') },
        { id: 'issue_count', label: t('dashboard:kpi.issueCount'), value: formatNumber(k.data_quality_issue_count), accent: 'danger', icon: <AlertTriangle className="h-5 w-5" />, onClick: () => drill('/data-quality') },
      ]
    : [];

  return (
    <div className="space-y-4">
      {currentStore && (
        <h1 className="text-3xl font-extrabold text-text-main">
          {isAr ? `أهلاً بك في ${currentStore.name}` : `Welcome to ${currentStore.name}`}
        </h1>
      )}

      <div className="flex items-center justify-between gap-3">
        <h2 className="text-xl font-extrabold text-text-main">{t('dashboard:title')}</h2>
        <ExportButtons excelPath="dashboard/excel" pdfPath="dashboard/pdf" baseName="bawsala-dashboard" />
      </div>

      <FilterBar />

      {/* ===== Performance overview — KPI section ===== */}
      {/* Direction is inherited from the app root (RTL for Arabic, LTR for English). */}
      <section aria-labelledby="kpi-overview-title" className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <span aria-hidden className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-primary-light text-primary">
              <BarChart3 className="h-5 w-5" />
            </span>
            <div>
              <h3 id="kpi-overview-title" className="text-lg font-extrabold leading-tight text-text-main">
                {t('dashboard:overview.title')}
              </h3>
              <p className="text-sm text-text-muted">{t('dashboard:overview.subtitle')}</p>
            </div>
          </div>

          {/* Revenue scope — the one control that changes these figures, kept opposite the title */}
          <div className="flex items-center gap-2 text-sm">
            <span className="text-text-muted">{t('dashboard:kpi.totalSales')}:</span>
            <button
              className={`btn-outline px-3 py-1 text-xs ${applied.sales_status_scope !== 'all' ? 'border-primary text-primary' : ''}`}
              onClick={() => { setDraft({ sales_status_scope: 'completed_only' }); applyNow(); }}
            >
              {t('dashboard:revenueRule.completedOnly')}
            </button>
            <button
              className={`btn-outline px-3 py-1 text-xs ${applied.sales_status_scope === 'all' ? 'border-primary text-primary' : ''}`}
              onClick={() => { setDraft({ sales_status_scope: 'all' }); applyNow(); }}
            >
              {t('dashboard:revenueRule.all')}
            </button>
          </div>
        </div>

        {summary.isLoading || !k ? (
          <KpiSkeleton count={5} />
        ) : (
          <>
            <div className="kpi-grid grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
              {kpiCards.map((c) => (
                <KpiCard
                  key={c.id}
                  label={c.label}
                  value={c.value}
                  growth={c.growth}
                  accent={c.accent}
                  icon={c.icon}
                  onClick={c.onClick}
                />
              ))}
            </div>
            {cmp && <PerformanceSummary cmp={cmp} />}
          </>
        )}
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <SectionCard title={t('dashboard:sections.salesByProduct')}>
          <HBarChart data={productSales.data ?? []} categoryKey="product_name" valueKey="total_sales" name={t('dashboard:kpi.totalSales')} />
        </SectionCard>
        <SectionCard title={t('dashboard:sections.salesByBrand')}>
          <DonutChart
            data={brands.data ?? []}
            nameKey="value"
            valueKey="total_sales"
            legendPosition="side"
          />
        </SectionCard>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
      <SectionCard
        title={t('dashboard:sections.salesTrend')}
        action={
          <div className="flex gap-1">
            {(['hourly', 'daily', 'weekly', 'monthly', 'yearly'] as TrendScope[]).map((g) => (
              <button
                key={g}
                className={`btn-outline px-2 py-1 text-xs ${trendScope === g ? 'border-primary text-primary' : ''}`}
                onClick={() => setTrendScope(g)}
              >
                {t(`dashboard:grouping.${g}`)}
              </button>
            ))}
          </div>
        }
      >
        <TrendPeriodNav scope={trendScope} anchor={trendAnchor} onChange={setTrendAnchor} />
        <TrendChart
          data={(trends.data?.series ?? []).map((p) => ({ ...p, label: p.period ? formatPeriodLabel(p.period, trendPeriod.group_by) : '' }))}
          xKey="label"
          series={[
            { key: 'sales', name: t('dashboard:kpi.totalSales'), color: CHART_COLORS[0] },
            { key: 'profit', name: t('dashboard:kpi.totalProfit'), color: CHART_COLORS[2] },
          ]}
        />
      </SectionCard>

      <SectionCard
        title={t('pages:countries.topBySales')}
        action={
          <button className="btn-outline px-2 py-1 text-xs" onClick={() => navigate('/countries')}>
            {t('common:common.viewAll', 'التفاصيل')}
          </button>
        }
      >
        <HBarChart
          data={(countries.data ?? [])
            .map((r) => ({ ...r, name: `${r.flag} ${isAr ? r.country_ar : r.country_en}` }))
            .slice(0, 8)}
          categoryKey="name"
          valueKey="total_sales"
          name={t('domain:order.total')}
          onBarClick={(r) => { setDraft({ country_code: r.country_code }); applyNow(); }}
        />
      </SectionCard>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <SectionCard
          title={t('dashboard:sections.topProducts')}
          action={<RankToggle value={productRank} onChange={setProductRank} />}
        >
          <DataTable
            columns={[
              { key: 'product_name', header: t('domain:fields.product_name') },
              { key: 'total_sales', header: t('dashboard:kpi.totalSales'), align: 'end', render: (r) => formatCurrency(r.total_sales) },
              { key: 'distinct_orders', header: t('dashboard:kpi.distinctOrders'), align: 'center' },
            ]}
            rows={(products.data ?? []).map((p, i) => ({ ...p, id: i }))}
            loading={products.isLoading}
          />
        </SectionCard>
        <SectionCard
          title={t('dashboard:sections.topCustomers')}
          action={<RankToggle value={customerRank} onChange={setCustomerRank} />}
        >
          <DataTable
            columns={[
              { key: 'display_name', header: t('domain:fields.customer_name') },
              { key: 'total_purchases', header: t('dashboard:kpi.totalSales'), align: 'end', render: (r) => formatCurrency(r.total_purchases) },
              { key: 'orders', header: t('dashboard:kpi.distinctOrders'), align: 'center' },
            ]}
            rows={(customers.data ?? []).map((c) => ({ ...c, id: c.customer_key }))}
            loading={customers.isLoading}
            onRowClick={(c) => navigate(`/customers?key=${encodeURIComponent(c.customer_key)}`)}
          />
        </SectionCard>
      </div>
    </div>
  );
}

// Slim performance-summary bar — only rendered when the API returns a
// previous-period comparison. Every figure is a real growth_pct; the closing
// insight is derived from the actual signs, not a canned message.
function PerformanceSummary({ cmp }: { cmp: Record<string, GrowthMetric> }) {
  const { t } = useTranslation(['dashboard', 'common']);
  const items = [
    { key: 'total_sales', label: t('dashboard:overview.salesGrowth') },
    { key: 'distinct_orders', label: t('dashboard:overview.ordersGrowth') },
    { key: 'distinct_customers', label: t('dashboard:overview.customersGrowth') },
    { key: 'total_profit', label: t('dashboard:overview.profitGrowth') },
  ].map((it) => ({ ...it, pct: cmp[it.key]?.growth_pct ?? null }));

  const known = items.filter((i): i is typeof i & { pct: number } => i.pct !== null);
  const pos = known.filter((i) => i.pct > 0).length;
  const neg = known.filter((i) => i.pct < 0).length;
  const insight =
    pos > neg
      ? t('dashboard:overview.insightPositive')
      : neg > pos
        ? t('dashboard:overview.insightNegative')
        : t('dashboard:overview.insightNeutral');

  return (
    <div className="card flex flex-col gap-3 p-4 lg:flex-row lg:items-center lg:justify-between">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
        {items.map((i) => (
          <div key={i.key} className="flex items-center gap-2 text-sm">
            <span className="text-text-muted">{i.label}</span>
            {i.pct !== null ? (
              <GrowthPill pct={i.pct} />
            ) : (
              <span className="text-xs font-semibold text-text-muted">{t('common:states.new')}</span>
            )}
          </div>
        ))}
      </div>
      <div className="flex items-center gap-2 text-sm font-semibold text-text-main">
        <Sparkles className="h-4 w-4 shrink-0 text-primary" aria-hidden />
        <span>{insight}</span>
      </div>
    </div>
  );
}

// Period navigator for the sales-trend chart — lets the user step through
// (or jump straight to) the specific day/week/month/... that the currently
// selected scope drills into. Input type follows the scope: a plain date for
// day/week, a month picker for month, a year number for year, and an hour
// picker (datetime-local, snapped to the hour) for hour.
function TrendPeriodNav({ scope, anchor, onChange }: { scope: TrendScope; anchor: Date; onChange: (d: Date) => void }) {
  const { t } = useTranslation(['dashboard', 'common']);
  const step = (dir: 1 | -1) => onChange(shiftAnchor(scope, anchor, dir));
  const inputType = scope === 'yearly' ? 'number' : scope === 'monthly' ? 'month' : scope === 'hourly' ? 'datetime-local' : 'date';

  return (
    <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
      <button className="btn-outline px-2 py-1" onClick={() => step(-1)} aria-label={t('common:actions.previous')}>
        <ChevronRight className="h-3.5 w-3.5" />
      </button>
      <input
        type={inputType}
        step={inputType === 'datetime-local' ? 3600 : undefined}
        className="input w-auto py-1 text-xs"
        value={anchorInputValue(scope, anchor)}
        onChange={(e) => {
          const parsed = parseAnchorInput(scope, e.target.value);
          if (parsed) onChange(parsed);
        }}
      />
      <button className="btn-outline px-2 py-1" onClick={() => step(1)} aria-label={t('common:actions.next')}>
        <ChevronLeft className="h-3.5 w-3.5" />
      </button>
      <button className="btn-outline px-2 py-1" onClick={() => onChange(new Date())}>
        <RotateCcw className="h-3.5 w-3.5" />
        {t('dashboard:period.now')}
      </button>
    </div>
  );
}

type RankBy = 'spending' | 'orders';

function RankToggle({ value, onChange }: { value: RankBy; onChange: (v: RankBy) => void }) {
  const { t } = useTranslation('dashboard');
  const options: { key: RankBy; label: string }[] = [
    { key: 'spending', label: t('rankBy.bySpending') },
    { key: 'orders', label: t('rankBy.byOrders') },
  ];
  return (
    <div className="flex gap-1">
      {options.map((o) => (
        <button
          key={o.key}
          className={`btn-outline px-2 py-1 text-xs ${value === o.key ? 'border-primary text-primary' : ''}`}
          onClick={() => onChange(o.key)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
