import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';

import { vendorsApi } from '@/api/endpoints';
import { HBarChart } from '@/components/charts/Charts';
import { SectionCard } from '@/components/common/Card';
import { DataTable } from '@/components/common/DataTable';
import { ExportButtons } from '@/components/common/ExportButtons';
import { FilterBar } from '@/components/common/FilterBar';
import { formatCurrency, formatPercent } from '@/lib/utils';
import { useFilterStore } from '@/stores/filters';
import type { VendorRow } from '@/types';

export default function VendorsPage() {
  const { t } = useTranslation(['pages', 'domain', 'common']);
  const applied = useFilterStore((s) => s.applied);
  const { data, isLoading } = useQuery({ queryKey: ['vendors', applied], queryFn: () => vendorsApi.list(applied) });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-xl font-extrabold text-text-main">{t('pages:vendors.title')}</h2>
        <ExportButtons excelPath="vendors/excel" baseName="bawsala-vendors" />
      </div>
      <FilterBar />

      <SectionCard title={t('pages:vendors.title')}>
        <HBarChart data={(data ?? []).slice(0, 10)} categoryKey="vendor_name" valueKey="total_sales" name={t('domain:order.total')} />
      </SectionCard>

      <SectionCard title={t('pages:vendors.title')}>
        <DataTable<VendorRow & { id: string }>
          columns={[
            { key: 'vendor_name', header: t('domain:fields.vendor_name') },
            { key: 'total_sales', header: t('domain:order.total'), align: 'end', render: (r) => formatCurrency(r.total_sales) },
            { key: 'distinct_orders', header: t('common:nav.orders'), align: 'center' },
            { key: 'customers', header: t('common:nav.customers'), align: 'center' },
            { key: 'total_profit', header: t('domain:order.profit'), align: 'end', render: (r) => formatCurrency(r.total_profit) },
            { key: 'profit_margin', header: t('pages:products.avgPrice'), align: 'center', render: (r) => formatPercent(r.profit_margin) },
            { key: 'product_count', header: t('pages:vendors.productCount'), align: 'center' },
            { key: 'completion_rate', header: t('pages:vendors.completionRate'), align: 'center', render: (r) => formatPercent(r.completion_rate) },
            { key: 'sales_share', header: t('pages:vendors.salesShare'), align: 'center', render: (r) => formatPercent(r.sales_share) },
          ]}
          rows={(data ?? []).map((v) => ({ ...v, id: v.vendor_name }))}
          loading={isLoading}
        />
      </SectionCard>
    </div>
  );
}
