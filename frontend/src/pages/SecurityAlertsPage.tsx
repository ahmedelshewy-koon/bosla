import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, ShieldAlert, ShieldCheck, XCircle } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { extractError } from '@/api/client';
import { securityAlertsApi } from '@/api/endpoints';
import { DataTable, Pagination, type Column } from '@/components/common/DataTable';
import { EmptyState, ErrorState, TableSkeleton } from '@/components/common/States';
import { toast } from '@/components/common/Toast';
import { useAuditAccess } from '@/hooks/useAuditAccess';
import type { SecurityAlertRow } from '@/types';

const STATUSES = ['open', 'acknowledged', 'resolved', 'dismissed'];
const SEVERITIES = ['info', 'warning', 'critical'];

export default function SecurityAlertsPage() {
  const { t, i18n } = useTranslation();
  const ar = i18n.language.startsWith('ar');
  const { hasAccess } = useAuditAccess();
  const qc = useQueryClient();

  const [status, setStatus] = useState('open');
  const [severity, setSeverity] = useState('');
  const [page, setPage] = useState(1);

  const query = useQuery({
    queryKey: ['security-alerts', status, severity, page],
    queryFn: () => securityAlertsApi.list({ status: status || undefined, severity: severity || undefined, page, page_size: 25 }),
    enabled: hasAccess,
    staleTime: 30_000,
    refetchInterval: 60_000,
  });

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ['security-alerts'] });
    void qc.invalidateQueries({ queryKey: ['security-alerts-open-count'] });
  };

  const ack = useMutation({
    mutationFn: (id: number) => securityAlertsApi.acknowledge(id),
    onSuccess: () => { toast.success(t('audit:alerts.actions.success')); invalidate(); },
    onError: (e) => toast.error(extractError(e)),
  });
  const resolve = useMutation({
    mutationFn: (id: number) => securityAlertsApi.resolve(id),
    onSuccess: () => { toast.success(t('audit:alerts.actions.success')); invalidate(); },
    onError: (e) => toast.error(extractError(e)),
  });
  const dismiss = useMutation({
    mutationFn: (id: number) => securityAlertsApi.dismiss(id),
    onSuccess: () => { toast.success(t('audit:alerts.actions.success')); invalidate(); },
    onError: (e) => toast.error(extractError(e)),
  });

  if (!hasAccess) {
    return (
      <div className="grid min-h-64 place-items-center text-center text-text-muted">
        <div>
          <ShieldAlert className="mx-auto mb-3 h-10 w-10" />
          {t('audit:alerts.accessDenied')}
        </div>
      </div>
    );
  }

  const severityBadge = (sev: string) => {
    const cls = sev === 'critical' ? 'bg-danger/10 text-danger' : sev === 'warning' ? 'bg-warning/10 text-warning' : 'bg-muted text-text-muted';
    return <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${cls}`}>{t(`audit:severity.${sev}`)}</span>;
  };
  const statusBadge = (s: string) => {
    const cls = s === 'open' ? 'bg-danger/10 text-danger' : s === 'acknowledged' ? 'bg-warning/10 text-warning'
      : s === 'resolved' ? 'bg-emerald-500/10 text-emerald-600' : 'bg-muted text-text-muted';
    return <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${cls}`}>{t(`audit:alerts.status.${s}`)}</span>;
  };

  const columns: Column<SecurityAlertRow>[] = [
    { key: 'severity', header: t('audit:alerts.table.severity'), render: (r) => severityBadge(r.severity) },
    { key: 'alert_type', header: t('audit:alerts.table.type'), render: (r) => (
      <div>
        <div className="font-medium">{t(`audit:alerts.types.${r.alert_type}`, r.title)}</div>
        <div className="text-[11px] text-text-muted">{r.description}</div>
      </div>
    ) },
    { key: 'actor', header: t('audit:alerts.table.actor'), render: (r) => r.actor?.name ?? '—' },
    { key: 'detected_at', header: t('audit:alerts.table.detected'), render: (r) => <span className="text-xs">{new Date(r.detected_at).toLocaleString(ar ? 'ar-EG' : 'en-GB')}</span> },
    { key: 'last_activity_at', header: t('audit:alerts.table.lastActivity'), render: (r) => <span className="text-xs">{new Date(r.last_activity_at).toLocaleString(ar ? 'ar-EG' : 'en-GB')}</span> },
    { key: 'event_count', header: t('audit:alerts.table.events'), align: 'center' },
    { key: 'status', header: t('audit:alerts.table.status'), render: (r) => statusBadge(r.status) },
    {
      key: 'actions', header: t('audit:alerts.table.actions'), render: (r) => (
        <div className="flex items-center gap-1.5">
          {r.status === 'open' && (
            <button
              className="btn-outline py-1 text-xs"
              title={t('audit:alerts.actions.acknowledge')}
              disabled={ack.isPending}
              onClick={() => { if (window.confirm(t('audit:alerts.actions.acknowledgeConfirm'))) ack.mutate(r.id); }}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
            </button>
          )}
          {(r.status === 'open' || r.status === 'acknowledged') && (
            <button
              className="btn-outline py-1 text-xs text-emerald-600"
              title={t('audit:alerts.actions.resolve')}
              disabled={resolve.isPending}
              onClick={() => { if (window.confirm(t('audit:alerts.actions.resolveConfirm'))) resolve.mutate(r.id); }}
            >
              <Check className="h-3.5 w-3.5" />
            </button>
          )}
          {(r.status === 'open' || r.status === 'acknowledged') && (
            <button
              className="btn-outline py-1 text-xs text-rose-600"
              title={t('audit:alerts.actions.dismiss')}
              disabled={dismiss.isPending}
              onClick={() => { if (window.confirm(t('audit:alerts.actions.dismissConfirm'))) dismiss.mutate(r.id); }}
            >
              <XCircle className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-extrabold">{t('audit:alerts.title')}</h2>
        <p className="text-sm text-text-muted">{t('audit:alerts.subtitle')}</p>
      </div>

      <div className="flex flex-wrap gap-2">
        <select className="input" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">{t('audit:alerts.filters.allStatuses')}</option>
          {STATUSES.map((s) => <option key={s} value={s}>{t(`audit:alerts.status.${s}`)}</option>)}
        </select>
        <select className="input" value={severity} onChange={(e) => { setSeverity(e.target.value); setPage(1); }}>
          <option value="">{t('audit:alerts.filters.allSeverities')}</option>
          {SEVERITIES.map((s) => <option key={s} value={s}>{t(`audit:severity.${s}`)}</option>)}
        </select>
      </div>

      {query.isError ? (
        <ErrorState message={t('audit:alerts.error')} onRetry={() => query.refetch()} />
      ) : query.isLoading ? (
        <TableSkeleton />
      ) : !query.data?.items.length ? (
        <EmptyState message={t('audit:alerts.empty')} />
      ) : (
        <>
          <DataTable columns={columns} rows={query.data.items} />
          <Pagination page={page} pages={query.data.pages} total={query.data.total} onPage={setPage} />
        </>
      )}
    </div>
  );
}
