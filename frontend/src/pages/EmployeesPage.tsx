import { useQuery } from '@tanstack/react-query';
import { FileDown, Filter } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { extractError } from '@/api/client';
import { downloadBlob, exportsApi, shiftsApi } from '@/api/endpoints';
import { HBarChart } from '@/components/charts/Charts';
import { SectionCard } from '@/components/common/Card';
import { DataTable, Pagination } from '@/components/common/DataTable';
import { EmptyState } from '@/components/common/States';
import { StatusBadge } from '@/components/common/StatusBadge';
import { toast } from '@/components/common/Toast';
import { formatDate, formatNumber } from '@/lib/utils';
import type { ShiftBrandRow, ShiftDailyRow, ShiftFilters, ShiftOrderRow } from '@/types';

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

const INITIAL_DRAFT: ShiftFilters = {
  date_from: todayIso(),
  date_to: todayIso(),
  time_from: '00:00',
  time_to: '23:59',
};

export default function EmployeesPage() {
  const { t } = useTranslation(['pages', 'domain', 'common']);
  const [draft, setDraft] = useState<ShiftFilters>(INITIAL_DRAFT);
  const [applied, setApplied] = useState<ShiftFilters | null>(null);
  const [page, setPage] = useState(1);

  const { data, isLoading } = useQuery({
    queryKey: ['shifts', applied, page],
    queryFn: () => shiftsApi.get(applied as ShiftFilters, { page, page_size: 25 }),
    enabled: !!applied,
  });

  // Distinct user_name values from the sheets — the real employee identity
  // (each order's processing account), not a manually maintained list.
  const { data: employeeOptions } = useQuery({
    queryKey: ['shift-employees'],
    queryFn: () => shiftsApi.employees(),
    staleTime: 5 * 60_000,
  });
  const { data: brands } = useQuery({
    queryKey: ['shift-brands'],
    queryFn: () => shiftsApi.brands(),
    staleTime: 5 * 60_000,
  });

  const apply = () => {
    setPage(1);
    setApplied(draft);
  };

  const [exporting, setExporting] = useState(false);
  const exportExcel = async () => {
    if (!applied) return;
    setExporting(true);
    try {
      const blob = await exportsApi.downloadShift(applied);
      downloadBlob(blob, `bosla_shift_${applied.date_from}_${applied.date_to}.xlsx`);
      toast.success('تم إنشاء التقرير');
    } catch (err) {
      toast.error(extractError(err));
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-xl font-extrabold text-text-main">{t('pages:employees.title')}</h2>
        <button type="button" className="btn-outline" disabled={!applied || exporting} onClick={() => void exportExcel()}>
          <FileDown className="h-4 w-4" />
          {t('common:actions.exportExcel')}
        </button>
      </div>

      <SectionCard title={t('pages:employees.filterTitle')}>
        <div className="flex flex-wrap items-end gap-2">
          <div className="flex flex-col">
            <label className="mb-1 text-[11px] text-text-muted">{t('common:common.from')}</label>
            <input
              type="date"
              className="input py-1.5"
              value={draft.date_from}
              onChange={(e) => setDraft((d) => ({ ...d, date_from: e.target.value }))}
            />
          </div>
          <div className="flex flex-col">
            <label className="mb-1 text-[11px] text-text-muted">{t('common:common.to')}</label>
            <input
              type="date"
              className="input py-1.5"
              value={draft.date_to}
              onChange={(e) => setDraft((d) => ({ ...d, date_to: e.target.value }))}
            />
          </div>
          <div className="flex flex-col">
            <label className="mb-1 text-[11px] text-text-muted">{t('pages:employees.timeFrom')}</label>
            <input
              type="time"
              className="input py-1.5"
              value={draft.time_from}
              onChange={(e) => setDraft((d) => ({ ...d, time_from: e.target.value }))}
            />
          </div>
          <div className="flex flex-col">
            <label className="mb-1 text-[11px] text-text-muted">{t('pages:employees.timeTo')}</label>
            <input
              type="time"
              className="input py-1.5"
              value={draft.time_to}
              onChange={(e) => setDraft((d) => ({ ...d, time_to: e.target.value }))}
            />
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-end gap-2 border-t border-card-border pt-3">
          <div className="flex min-w-[10rem] flex-1 flex-col sm:flex-none">
            <label className="mb-1 text-[11px] text-text-muted">{t('pages:employees.employee')}</label>
            <select
              className="input w-full py-1.5 sm:w-44"
              value={draft.user_name ?? ''}
              onChange={(e) => setDraft((d) => ({ ...d, user_name: e.target.value || undefined }))}
            >
              <option value="">{t('common:common.all')}</option>
              {(employeeOptions ?? []).map((name) => (
                <option key={name} value={name}>{name}</option>
              ))}
            </select>
          </div>
          <div className="flex min-w-[10rem] flex-1 flex-col sm:flex-none">
            <label className="mb-1 text-[11px] text-text-muted">{t('domain:fields.brand_name')}</label>
            <select
              className="input w-full py-1.5 sm:w-44"
              value={draft.brand_name ?? ''}
              onChange={(e) => setDraft((d) => ({ ...d, brand_name: e.target.value || undefined }))}
            >
              <option value="">{t('common:common.all')}</option>
              {(brands ?? []).map((b) => (
                <option key={b} value={b}>{b}</option>
              ))}
            </select>
          </div>
          <button type="button" className="btn-primary ms-auto" onClick={apply}>
            <Filter className="h-4 w-4" />
            {t('common:actions.apply')}
          </button>
        </div>
      </SectionCard>

      {!applied ? (
        <SectionCard title={t('pages:employees.title')}>
          <EmptyState message={t('pages:employees.promptApply')} />
        </SectionCard>
      ) : (
        <>
          {applied.user_name && (
            <p className="text-sm text-text-muted">
              {t('pages:employees.shiftFor', { name: applied.user_name })}
            </p>
          )}
          <SectionCard title={t('pages:employees.coinsByBrand')}>
            <HBarChart
              data={(data?.brands ?? []).slice(0, 10)}
              categoryKey="brand_name"
              valueKey="total_coins"
              name={t('pages:employees.totalCoins')}
            />
          </SectionCard>

          <SectionCard title={t('pages:employees.brandBreakdown')}>
            <DataTable<ShiftBrandRow & { id: string }>
              columns={[
                { key: 'brand_name', header: t('domain:fields.brand_name') },
                { key: 'total_orders', header: t('common:nav.orders'), align: 'center' },
                { key: 'total_coins', header: t('pages:employees.totalCoins'), align: 'end', render: (r) => formatNumber(r.total_coins) },
              ]}
              rows={(data?.brands ?? []).map((r) => ({ ...r, id: r.brand_name }))}
              loading={isLoading}
            />
          </SectionCard>

          <SectionCard title={t('pages:employees.dailyBreakdown')}>
            <DataTable<ShiftDailyRow & { id: string }>
              columns={[
                { key: 'day', header: t('domain:order.date'), render: (r) => formatDate(r.day) },
                { key: 'total_orders', header: t('common:nav.orders'), align: 'center' },
                { key: 'total_coins', header: t('pages:employees.totalCoins'), align: 'end', render: (r) => formatNumber(r.total_coins) },
              ]}
              rows={(data?.daily ?? []).map((r) => ({ ...r, id: r.day }))}
              loading={isLoading}
            />
          </SectionCard>

          <SectionCard title={t('common:nav.orders')}>
            <DataTable<ShiftOrderRow & { id: number }>
              columns={[
                { key: 'order_number', header: t('domain:order.orderNumber'), render: (r) => r.order_number ?? t('common:states.notAvailable') },
                { key: 'created_at', header: t('domain:order.date'), render: (r) => formatDate(r.created_at, true) },
                { key: 'brands', header: t('domain:fields.brand_name'), render: (r) => r.brands.join('، ') || '—' },
                { key: 'total_coins', header: t('pages:employees.totalCoins'), align: 'center', render: (r) => formatNumber(r.total_coins) },
                { key: 'status_normalized', header: t('domain:order.statusNormalized'), align: 'center', render: (r) => <StatusBadge status={r.status_normalized} /> },
              ]}
              rows={(data?.orders.items ?? []) as (ShiftOrderRow & { id: number })[]}
              loading={isLoading}
            />
            {data && <Pagination page={data.orders.page} pages={data.orders.pages} total={data.orders.total} onPage={setPage} />}
          </SectionCard>
        </>
      )}
    </div>
  );
}
