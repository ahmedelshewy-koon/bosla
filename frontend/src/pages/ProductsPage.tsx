import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { productsApi } from '@/api/endpoints';
import { HBarChart } from '@/components/charts/Charts';
import { SectionCard } from '@/components/common/Card';
import { DataTable } from '@/components/common/DataTable';
import { ExportButtons } from '@/components/common/ExportButtons';
import { FilterBar } from '@/components/common/FilterBar';
import { cn, formatCurrency, formatPercent } from '@/lib/utils';
import { useFilterStore } from '@/stores/filters';
import type { ProductRow } from '@/types';

const SORTS = [
  { key: 'sales', label: 'المبيعات' },
  { key: 'orders', label: 'الطلبات' },
  { key: 'qty', label: 'الكمية' },
  { key: 'profit', label: 'الربح' },
];

export default function ProductsPage() {
  const { t } = useTranslation(['pages', 'domain', 'common']);
  const applied = useFilterStore((s) => s.applied);
  const [sort, setSort] = useState('sales');
  const { data, isLoading } = useQuery({ queryKey: ['products', applied, sort], queryFn: () => productsApi.list(applied, 100, sort) });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-xl font-extrabold text-text-main">{t('pages:products.title')}</h2>
        <ExportButtons excelPath="products/excel" baseName="bawsala-products" />
      </div>
      <FilterBar />

      <SectionCard title={t('pages:products.title')}>
        <HBarChart data={(data ?? []).slice(0, 10)} categoryKey="product_name" valueKey="total_sales" name={t('domain:order.total')} />
      </SectionCard>

      <SectionCard
        title={t('pages:products.title')}
        action={
          <div className="flex gap-1">
            {SORTS.map((s) => (
              <button key={s.key} className={cn('btn-outline px-2.5 py-1 text-xs', sort === s.key && 'border-primary text-primary')} onClick={() => setSort(s.key)}>
                {s.label}
              </button>
            ))}
          </div>
        }
      >
        <DataTable<ProductRow & { id: string }>
          columns={[
            { key: 'product_name', header: t('domain:fields.product_name') },
            { key: 'vendor_name', header: t('domain:fields.vendor_name'), render: (r) => r.vendor_name ?? '—' },
            { key: 'distinct_orders', header: t('common:nav.orders'), align: 'center' },
            { key: 'quantity', header: t('domain:fields.qty'), align: 'center' },
            { key: 'total_sales', header: t('domain:order.total'), align: 'end', render: (r) => formatCurrency(r.total_sales) },
            { key: 'average_price', header: t('pages:products.avgPrice'), align: 'end', render: (r) => formatCurrency(r.average_price) },
            { key: 'total_profit', header: t('domain:order.profit'), align: 'end', render: (r) => formatCurrency(r.total_profit) },
            { key: 'sales_share', header: t('pages:products.salesShare'), align: 'center', render: (r) => formatPercent(r.sales_share) },
          ]}
          rows={(data ?? []).map((p, i) => ({ ...p, id: `${p.product_name}-${i}` }))}
          loading={isLoading}
        />
      </SectionCard>
    </div>
  );
}
