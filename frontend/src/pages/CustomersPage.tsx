import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router-dom';

import { customersApi } from '@/api/endpoints';
import { SectionCard } from '@/components/common/Card';
import { DataTable, Pagination } from '@/components/common/DataTable';
import { ExportButtons } from '@/components/common/ExportButtons';
import { FilterBar } from '@/components/common/FilterBar';
import { LifecycleSection } from '@/components/customers/LifecycleSection';
import { cn, formatCurrency, formatDate } from '@/lib/utils';
import { useFilterStore } from '@/stores/filters';
import type { CustomerRow } from '@/types';

const SEGMENTS = ['all', 'new', 'returning', 'active', 'inactive'];
const RANKINGS = ['top_spending', 'most_orders', 'most_active'];

export default function CustomersPage() {
  const { t } = useTranslation(['pages', 'domain', 'common']);
  const applied = useFilterStore((s) => s.applied);
  const [searchParams] = useSearchParams();
  const requestedSegment = searchParams.get('segment') ?? 'all';
  const [segment, setSegment] = useState(SEGMENTS.includes(requestedSegment) ? requestedSegment : 'all');
  const [tab, setTab] = useState('top_spending');
  const [page, setPage] = useState(1);

  // Server-paginated table: reset to page 1 whenever the applied filters or the
  // selected segment change, so the request never asks for an out-of-range page.
  useEffect(() => {
    setPage(1);
  }, [applied, segment]);

  const list = useQuery({
    queryKey: ['customers', applied, segment, page],
    queryFn: () => customersApi.list(applied, segment, page),
    placeholderData: keepPreviousData,
  });
  const ranking = useQuery({
    queryKey: ['customer-rank', applied, tab],
    queryFn: () => customersApi.rankings(applied, tab, 15),
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-xl font-extrabold text-text-main">{t('pages:customers.title')}</h2>
        <ExportButtons excelPath="customers/excel" baseName="bawsala-customers" />
      </div>
      <FilterBar />

      <LifecycleSection />

      <SectionCard
        title={t('pages:customers.rankings.top_spending')}
        action={
          <div className="flex gap-1">
            {RANKINGS.map((r) => (
              <button key={r} className={cn('btn-outline px-2.5 py-1 text-xs', tab === r && 'border-primary text-primary')} onClick={() => setTab(r)}>
                {t(`pages:customers.rankings.${r}`)}
              </button>
            ))}
          </div>
        }
      >
        <DataTable<CustomerRow & { id: string }>
          columns={rankingColumns(t)}
          rows={(ranking.data ?? []).map((c) => ({ ...c, id: c.customer_key }))}
          loading={ranking.isLoading}
        />
      </SectionCard>

      <SectionCard
        title={t('pages:customers.title')}
        action={
          <div className="flex flex-wrap gap-1">
            {SEGMENTS.map((s) => (
              <button key={s} className={cn('btn-outline px-2.5 py-1 text-xs', segment === s && 'border-primary text-primary')} onClick={() => setSegment(s)}>
                {t(`pages:customers.segments.${s}`)}
              </button>
            ))}
          </div>
        }
      >
        <DataTable<CustomerRow & { id: string }>
          columns={[
            ...rankingColumns(t),
            { key: 'first_purchase', header: t('pages:customers.firstPurchase'), render: (r) => formatDate(r.first_purchase) },
            { key: 'last_purchase', header: t('pages:customers.lastPurchase'), render: (r) => formatDate(r.last_purchase) },
            { key: 'segment', header: t('pages:customers.segment'), render: (r) => t(`pages:customers.segments.${r.segment}`, { defaultValue: r.segment }) },
          ]}
          rows={(list.data?.items ?? []).map((c) => ({ ...c, id: c.customer_key }))}
          loading={list.isLoading}
        />
        <Pagination
          page={list.data?.page ?? 1}
          pages={list.data?.pages ?? 0}
          total={list.data?.total ?? 0}
          onPage={setPage}
        />
      </SectionCard>
    </div>
  );
}

function rankingColumns(t: (k: string) => string) {
  return [
    { key: 'display_name', header: t('domain:fields.customer_name'), render: (r: CustomerRow) => r.display_name },
    { key: 'mobile', header: t('domain:fields.mobile'), render: (r: CustomerRow) => r.mobile ?? '—' },
    { key: 'orders', header: t('pages:customers.orders'), align: 'center' as const },
    { key: 'total_purchases', header: t('pages:customers.purchases'), align: 'end' as const, render: (r: CustomerRow) => formatCurrency(r.total_purchases) },
    { key: 'average_order', header: t('pages:customers.avgOrder'), align: 'end' as const, render: (r: CustomerRow) => formatCurrency(r.average_order) },
    { key: 'total_profit', header: t('pages:customers.profit'), align: 'end' as const, render: (r: CustomerRow) => formatCurrency(r.total_profit) },
  ];
}
