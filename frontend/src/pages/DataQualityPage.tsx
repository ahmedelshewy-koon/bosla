import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { dataQualityApi } from '@/api/endpoints';
import { HBarChart } from '@/components/charts/Charts';
import { SectionCard } from '@/components/common/Card';
import { DataTable, Pagination } from '@/components/common/DataTable';
import { ExportButtons } from '@/components/common/ExportButtons';
import { FilterBar } from '@/components/common/FilterBar';
import { KpiCard } from '@/components/common/KpiCard';
import { SeverityBadge } from '@/components/common/StatusBadge';
import { toast } from '@/components/common/Toast';
import { formatDate, formatPercent } from '@/lib/utils';
import { useAuthStore } from '@/stores/auth';
import { useFilterStore } from '@/stores/filters';
import type { IssueRow } from '@/types';

export default function DataQualityPage() {
  const { t } = useTranslation(['pages', 'domain', 'common']);
  const qc = useQueryClient();
  const applied = useFilterStore((s) => s.applied);
  const isAdmin = useAuthStore((state) => state.user?.role === 'admin');
  const [page, setPage] = useState(1);
  const [severity, setSeverity] = useState<string>('');

  const summary = useQuery({ queryKey: ['dq-summary', applied], queryFn: () => dataQualityApi.summary(applied) });
  const issues = useQuery({
    queryKey: ['dq-issues', applied, page, severity],
    queryFn: () => dataQualityApi.issues(applied, { page, page_size: 25, severity: severity || undefined }),
  });

  const resolve = useMutation({
    mutationFn: (id: number) => dataQualityApi.updateIssue(id, { is_resolved: true }),
    onSuccess: () => {
      toast.success('تم تحديث حالة المشكلة');
      void qc.invalidateQueries({ queryKey: ['dq-issues'] });
    },
  });

  const k = summary.data?.kpis;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-xl font-extrabold text-text-main">{t('pages:dataQuality.title')}</h2>
        <ExportButtons excelPath="data-quality/excel" baseName="bawsala-data-quality" />
      </div>
      <FilterBar />

      {k && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          <KpiCard label={t('pages:dataQuality.totalRows')} value={String(k.total_rows)} accent="info" />
          <KpiCard label={t('pages:dataQuality.validRows')} value={String(k.valid_rows)} accent="success" />
          <KpiCard label={t('pages:dataQuality.rowsWithIssues')} value={String(k.rows_with_issues)} accent="warning" />
          <KpiCard label={t('pages:dataQuality.critical')} value={String(k.critical)} accent="danger" />
          <KpiCard label={t('pages:dataQuality.high')} value={String(k.high)} accent="warning" />
          <KpiCard label={t('pages:dataQuality.medium')} value={String(k.medium)} accent="info" />
          <KpiCard label={t('pages:dataQuality.low')} value={String(k.low)} accent="primary" />
          <KpiCard label={t('pages:dataQuality.missingPct')} value={formatPercent(k.missing_value_percentage)} accent="warning" />
          <KpiCard label={t('pages:dataQuality.duplicateOrders')} value={String(k.duplicate_order_count)} accent="danger" />
          <KpiCard label={t('pages:dataQuality.invalidDates')} value={String(k.invalid_date_count)} accent="danger" />
          <KpiCard label={t('pages:dataQuality.unknownStatus')} value={String(k.unknown_status_count)} accent="info" />
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <SectionCard title={t('pages:dataQuality.byField')}>
          <HBarChart data={(summary.data?.charts.by_field ?? []).map((r) => ({ ...r, field: r.field ?? '—' }))} categoryKey="field" valueKey="count" name={t('common:common.count')} />
        </SectionCard>
        <SectionCard title={t('pages:dataQuality.byFile')}>
          <HBarChart data={summary.data?.charts.by_source_file ?? []} categoryKey="file" valueKey="count" name={t('common:common.count')} />
        </SectionCard>
      </div>

      <SectionCard
        title={t('pages:dataQuality.title')}
        action={
          <select className="input w-40 py-1.5" value={severity} onChange={(e) => { setSeverity(e.target.value); setPage(1); }}>
            <option value="">{t('common:common.all')}</option>
            {['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map((s) => (
              <option key={s} value={s}>{t(`domain:severity.${s}`)}</option>
            ))}
          </select>
        }
      >
        <DataTable<IssueRow>
          columns={[
            { key: 'severity', header: t('pages:dataQuality.title'), render: (r) => <SeverityBadge severity={r.severity} /> },
            { key: 'order_number', header: t('domain:order.orderNumber'), render: (r) => r.order_number ?? t('common:states.notAvailable') },
            { key: 'order_date', header: t('domain:order.date'), render: (r) => formatDate(r.order_date) },
            { key: 'excel_row_number', header: t('pages:dataQuality.rowNumber'), align: 'center' },
            { key: 'field_name', header: t('domain:order.missingData'), render: (r) => r.field_name ?? '—' },
            { key: 'message_ar', header: t('pages:dataQuality.description'), render: (r) => r.message_ar },
            { key: 'source_file', header: t('domain:order.sourceFile'), render: (r) => r.source_file ?? '—' },
            {
              key: 'actions', header: '', align: 'end',
              render: (r) => r.is_resolved ? <span className="badge bg-success/10 text-success">✓</span> : isAdmin ? (
                <button className="btn-outline px-2 py-1 text-xs" onClick={(e) => { e.stopPropagation(); resolve.mutate(r.id); }}>
                  {t('pages:dataQuality.markResolved')}
                </button>
              ) : <span className="text-xs text-text-muted">{t('pages:users.viewOnly')}</span>,
            },
          ]}
          rows={issues.data?.items ?? []}
          loading={issues.isLoading}
        />
        {issues.data && <Pagination page={issues.data.page} pages={issues.data.pages} total={issues.data.total} onPage={setPage} />}
      </SectionCard>
    </div>
  );
}
