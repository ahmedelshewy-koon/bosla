import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';

import { paymentsApi } from '@/api/endpoints';
import { DonutChart } from '@/components/charts/Charts';
import { SectionCard } from '@/components/common/Card';
import { DataTable } from '@/components/common/DataTable';
import { FilterBar } from '@/components/common/FilterBar';
import { formatCurrency, formatPercent } from '@/lib/utils';
import { useFilterStore } from '@/stores/filters';
import type { PaymentRow } from '@/types';

export default function PaymentsPage() {
  const { t } = useTranslation(['pages', 'domain', 'common']);
  const applied = useFilterStore((s) => s.applied);
  const { data, isLoading } = useQuery({ queryKey: ['payments', applied], queryFn: () => paymentsApi.summary(applied) });

  const dims: { key: 'methods' | 'types' | 'brands'; title: string }[] = [
    { key: 'methods', title: t('pages:payments.byMethod') },
    { key: 'types', title: t('pages:payments.byType') },
    { key: 'brands', title: t('pages:payments.byBrand') },
  ];

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-extrabold text-text-main">{t('pages:payments.title')}</h2>
      <FilterBar />

      {dims.map((d) => (
        <div key={d.key} className="grid gap-4 lg:grid-cols-3">
          <SectionCard title={d.title} className="lg:col-span-1">
            <DonutChart data={data?.[d.key] ?? []} nameKey="value" valueKey="total_sales" />
          </SectionCard>
          <SectionCard title={d.title} className="lg:col-span-2">
            <DataTable<PaymentRow & { id: string }>
              columns={[
                { key: 'value', header: d.title },
                { key: 'total_sales', header: t('domain:order.total'), align: 'end', render: (r) => formatCurrency(r.total_sales) },
                { key: 'orders', header: t('common:nav.orders'), align: 'center' },
                { key: 'share', header: t('common:common.share'), align: 'center', render: (r) => formatPercent(r.share) },
                { key: 'completion_rate', header: t('pages:vendors.completionRate'), align: 'center', render: (r) => formatPercent(r.completion_rate) },
                { key: 'incomplete_rate', header: t('pages:payments.missingCount'), align: 'center', render: (r) => formatPercent(r.incomplete_rate) },
              ]}
              rows={(data?.[d.key] ?? []).map((p, i) => ({ ...p, id: `${p.value}-${i}` }))}
              loading={isLoading}
            />
          </SectionCard>
        </div>
      ))}
    </div>
  );
}
