import { useQuery } from '@tanstack/react-query';
import { Search } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';

import { ordersApi } from '@/api/endpoints';
import { SectionCard } from '@/components/common/Card';
import { DataTable, Pagination } from '@/components/common/DataTable';
import { ExportButtons } from '@/components/common/ExportButtons';
import { FilterBar } from '@/components/common/FilterBar';
import { StatusBadge } from '@/components/common/StatusBadge';
import { formatCurrency, formatDate } from '@/lib/utils';
import { useFilterStore } from '@/stores/filters';
import type { OrderRow } from '@/types';

export default function OrdersPage() {
  const { t } = useTranslation(['domain', 'common']);
  const navigate = useNavigate();
  const applied = useFilterStore((s) => s.applied);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [query, setQuery] = useState('');

  const { data, isLoading } = useQuery({
    queryKey: ['orders', applied, page, query],
    queryFn: () => ordersApi.list(applied, { page, page_size: 25, search: query }),
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-xl font-extrabold text-text-main">{t('common:nav.orders')}</h2>
        <ExportButtons excelPath="orders/excel" baseName="bawsala-orders" />
      </div>
      <FilterBar />

      <SectionCard
        title={t('common:nav.orders')}
        action={
          <form
            className="flex gap-2"
            onSubmit={(e) => { e.preventDefault(); setPage(1); setQuery(search); }}
          >
            <input className="input w-56 py-1.5" placeholder={t('common:actions.search')} value={search} onChange={(e) => setSearch(e.target.value)} />
            <button className="btn-outline px-3"><Search className="h-4 w-4" /></button>
          </form>
        }
      >
        <DataTable<OrderRow & { id: number }>
          columns={[
            { key: 'order_number', header: t('domain:order.orderNumber'), render: (r) => r.order_number ?? t('common:states.notAvailable') },
            { key: 'created_at', header: t('domain:order.date'), render: (r) => formatDate(r.created_at) },
            { key: 'vendors', header: t('domain:order.vendors'), render: (r) => r.vendors.join('، ') || '—' },
            { key: 'item_count', header: t('domain:order.itemCount'), align: 'center' },
            { key: 'order_total', header: t('domain:order.total'), align: 'end', render: (r) => formatCurrency(r.order_total) },
            { key: 'profit', header: t('domain:order.profit'), align: 'end', render: (r) => formatCurrency(r.profit) },
            { key: 'status_normalized', header: t('domain:order.statusNormalized'), align: 'center', render: (r) => <StatusBadge status={r.status_normalized} /> },
            { key: 'payment_brand', header: t('domain:order.paymentBrand'), render: (r) => r.payment_brand ?? '—' },
          ]}
          rows={(data?.items ?? []) as (OrderRow & { id: number })[]}
          loading={isLoading}
          onRowClick={(r) => navigate(`/orders/${r.id}`)}
        />
        {data && <Pagination page={data.page} pages={data.pages} total={data.total} onPage={setPage} />}
      </SectionCard>
    </div>
  );
}
