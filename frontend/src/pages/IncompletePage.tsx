import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';

import { ordersApi } from '@/api/endpoints';
import { SectionCard } from '@/components/common/Card';
import { DataTable, Pagination } from '@/components/common/DataTable';
import { ExportButtons } from '@/components/common/ExportButtons';
import { FilterBar } from '@/components/common/FilterBar';
import { KpiCard } from '@/components/common/KpiCard';
import { StatusBadge } from '@/components/common/StatusBadge';
import { formatCurrency, formatDate } from '@/lib/utils';
import { useFilterStore } from '@/stores/filters';

export default function IncompletePage() {
  const { t } = useTranslation(['pages', 'domain', 'common']);
  const navigate = useNavigate();
  const applied = useFilterStore((s) => s.applied);
  const [page, setPage] = useState(1);
  const [includeCancelled, setIncludeCancelled] = useState(false);
  const [includeRefunded, setIncludeRefunded] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ['incomplete', applied, page, includeCancelled, includeRefunded],
    queryFn: () =>
      ordersApi.incomplete(applied, {
        page, page_size: 25,
        include_cancelled: includeCancelled, include_refunded: includeRefunded,
      }),
  });

  const s = data?.summary;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-xl font-extrabold text-text-main">{t('pages:incomplete.title')}</h2>
        <ExportButtons excelPath="incomplete-orders/excel" baseName="bawsala-incomplete" />
      </div>
      <FilterBar />

      <div className="flex flex-wrap gap-4 text-sm">
        <label className="flex items-center gap-2"><input type="checkbox" checked={includeCancelled} onChange={(e) => setIncludeCancelled(e.target.checked)} /> {t('pages:incomplete.includeCancelled')}</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={includeRefunded} onChange={(e) => setIncludeRefunded(e.target.checked)} /> {t('pages:incomplete.includeRefunded')}</label>
      </div>

      {s && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          <KpiCard label={t('pages:incomplete.count')} value={String(s.incomplete_count ?? 0)} accent="warning" />
          <KpiCard label={t('pages:incomplete.value')} value={formatCurrency(Number(s.incomplete_value ?? 0))} accent="warning" />
          <KpiCard label={t('pages:incomplete.pending')} value={String(s.pending_count ?? 0)} accent="warning" />
          <KpiCard label={t('pages:incomplete.processing')} value={String(s.processing_count ?? 0)} accent="warning" />
          <KpiCard label={t('pages:incomplete.failed')} value={String(s.failed_count ?? 0)} accent="danger" />
          <KpiCard label={t('pages:incomplete.unknown')} value={String(s.unknown_count ?? 0)} accent="info" />
          <KpiCard label={t('pages:incomplete.avgAge')} value={`${s.average_age_hours ?? 0} س`} accent="primary" />
          <KpiCard label={t('pages:incomplete.older24h')} value={String(s.older_than_24h ?? 0)} accent="warning" />
          <KpiCard label={t('pages:incomplete.older48h')} value={String(s.older_than_48h ?? 0)} accent="danger" />
          <KpiCard label={t('pages:incomplete.older7d')} value={String(s.older_than_7d ?? 0)} accent="danger" />
        </div>
      )}

      <SectionCard title={t('pages:incomplete.title')}>
        <DataTable
          columns={[
            { key: 'order_number', header: t('domain:order.orderNumber'), render: (r) => r.order_number ?? t('common:states.notAvailable') },
            { key: 'created_at', header: t('domain:order.date'), render: (r) => formatDate(r.created_at) },
            { key: 'age_hours', header: t('pages:incomplete.ageHours'), align: 'center', render: (r) => (r.age_hours != null ? `${r.age_hours}` : '—') },
            { key: 'order_total', header: t('domain:order.total'), align: 'end', render: (r) => formatCurrency(r.order_total) },
            { key: 'status_original', header: t('domain:order.statusOriginal'), render: (r) => r.status_original ?? '—' },
            { key: 'status_normalized', header: t('domain:order.statusNormalized'), align: 'center', render: (r) => <StatusBadge status={r.status_normalized} /> },
          ]}
          rows={(data?.list.items ?? []).map((o) => ({ ...o }))}
          loading={isLoading}
          onRowClick={(r) => navigate(`/orders/${r.id}`)}
        />
        {data && <Pagination page={data.list.page} pages={data.list.pages} total={data.list.total} onPage={setPage} />}
      </SectionCard>
    </div>
  );
}
