import { useQuery } from '@tanstack/react-query';
import { Globe, ShoppingCart, Users } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { dashboardApi } from '@/api/endpoints';
import { DonutChart, HBarChart } from '@/components/charts/Charts';
import { SectionCard } from '@/components/common/Card';
import { DataTable } from '@/components/common/DataTable';
import { FilterBar } from '@/components/common/FilterBar';
import { KpiCard } from '@/components/common/KpiCard';
import { EmptyState } from '@/components/common/States';
import { formatCurrency, formatNumber, formatPercent } from '@/lib/utils';
import { useFilterStore } from '@/stores/filters';
import type { CountryRow } from '@/types';

export default function CountriesPage() {
  const { t, i18n } = useTranslation(['pages', 'domain', 'common']);
  const isAr = i18n.language.startsWith('ar');
  const applied = useFilterStore((s) => s.applied);
  const setDraft = useFilterStore((s) => s.setDraft);
  const apply = useFilterStore((s) => s.apply);
  const { data, isLoading } = useQuery({
    queryKey: ['countries', applied],
    queryFn: () => dashboardApi.countries(applied),
  });
  const filterByCountry = (code: string) => { setDraft({ country_code: code }); apply(); };

  const rows = data ?? [];
  const label = (r: CountryRow) => `${r.flag} ${isAr ? r.country_ar : r.country_en}`;
  const chartRows = rows.map((r) => ({ ...r, name: label(r) }));

  const totalCustomers = rows.reduce((s, r) => s + r.customers, 0);
  const totalOrders = rows.reduce((s, r) => s + r.distinct_orders, 0);

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-extrabold text-text-main">{t('pages:countries.title')}</h2>
      <p className="text-sm text-text-muted">{t('pages:countries.subtitle')}</p>
      <FilterBar />

      <div className="grid gap-4 sm:grid-cols-3">
        <KpiCard
          label={t('pages:countries.countryCount')}
          value={formatNumber(rows.length)}
          icon={<Globe className="h-4 w-4" />}
        />
        <KpiCard
          label={t('pages:countries.customers')}
          value={formatNumber(totalCustomers)}
          accent="info"
          icon={<Users className="h-4 w-4" />}
        />
        <KpiCard
          label={t('pages:countries.orders')}
          value={formatNumber(totalOrders)}
          accent="success"
          icon={<ShoppingCart className="h-4 w-4" />}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <SectionCard title={t('pages:countries.salesShare')}>
          <DonutChart data={chartRows} nameKey="name" valueKey="total_sales" />
        </SectionCard>
        <SectionCard title={t('pages:countries.topBySales')}>
          <HBarChart
            data={chartRows.slice(0, 8)}
            categoryKey="name"
            valueKey="total_sales"
            name={t('domain:order.total')}
          />
        </SectionCard>
      </div>

      <SectionCard title={t('pages:countries.byCountry')}>
        {!isLoading && !rows.length ? (
          <EmptyState />
        ) : (
          <DataTable<CountryRow & { id: string }>
            columns={[
              { key: 'country', header: t('pages:countries.country'), render: (r) => label(r) },
              { key: 'customers', header: t('pages:countries.customers'), align: 'center', render: (r) => formatNumber(r.customers) },
              { key: 'distinct_orders', header: t('pages:countries.orders'), align: 'center', render: (r) => formatNumber(r.distinct_orders) },
              { key: 'total_sales', header: t('domain:order.total'), align: 'end', render: (r) => formatCurrency(r.total_sales) },
              { key: 'sales_share', header: t('common:common.share'), align: 'center', render: (r) => formatPercent(r.sales_share) },
              { key: 'average_order_value', header: t('pages:customers.avgOrder'), align: 'end', render: (r) => formatCurrency(r.average_order_value) },
              { key: 'total_profit', header: t('pages:customers.profit'), align: 'end', render: (r) => formatCurrency(r.total_profit) },
              { key: 'profit_margin', header: t('pages:countries.profitMargin'), align: 'center', render: (r) => formatPercent(r.profit_margin) },
              { key: 'quantity', header: t('common:common.count'), align: 'center', render: (r) => formatNumber(r.quantity) },
            ]}
            rows={rows.map((r) => ({ ...r, id: r.country_code }))}
            loading={isLoading}
          />
        )}
      </SectionCard>
    </div>
  );
}
