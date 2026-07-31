import { useQuery } from '@tanstack/react-query';
import { Download, Filter, RotateCcw, ShieldAlert } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { extractError } from '@/api/client';
import { auditEventsApi, downloadBlob } from '@/api/endpoints';
import { DataTable, Pagination, type Column } from '@/components/common/DataTable';
import { Modal } from '@/components/common/Modal';
import { EmptyState, ErrorState, TableSkeleton } from '@/components/common/States';
import { toast } from '@/components/common/Toast';
import { useAuditAccess } from '@/hooks/useAuditAccess';
import { useAuthStore } from '@/stores/auth';
import type { AuditEventFilters, AuditEventRow } from '@/types';

const EVENT_TYPES = [
  'login_succeeded', 'login_failed', 'logout', 'refresh_succeeded', 'refresh_failed',
  'password_changed', 'account_activated', 'session_revoked',
  'invitation_created', 'invitation_sent', 'invitation_send_failed', 'invitation_resent',
  'invitation_cancelled', 'invitation_expired', 'invitation_accepted',
  'user_created', 'user_activated', 'user_deactivated', 'membership_added',
  'membership_role_changed', 'membership_deactivated', 'membership_reactivated',
  'store_membership_added', 'store_membership_role_changed', 'store_membership_deactivated',
  'store_membership_reactivated', 'admin_store_access', 'organization_switched', 'store_switched',
  'permission_denied', 'cross_scope_access_blocked', 'import_uploaded', 'import_confirmed',
  'import_reprocessed', 'import_deleted', 'duplicate_import_detected', 'data_exported',
  'data_quality_issue_resolved', 'setting_changed', 'status_mapping_changed',
  'mapping_template_changed', 'integration_connected', 'integration_disconnected',
  'integration_tested', 'integration_sync_failed',
] as const;

const CATEGORIES = ['authentication', 'invitation', 'user_permission', 'admin_access', 'import_data', 'settings_integration'];
const SEVERITIES = ['info', 'warning', 'critical'];
const RESULTS = ['success', 'failure', 'blocked'];

type DraftFilters = {
  date_from: string; date_to: string; organization_id: string; store_id: string;
  event_type: string; category: string; severity: string; result: string; search: string;
};

const EMPTY_DRAFT: DraftFilters = {
  date_from: '', date_to: '', organization_id: '', store_id: '',
  event_type: '', category: '', severity: '', result: '', search: '',
};

function toApiFilters(d: DraftFilters, page: number, pageSize: number, sortBy: string, sortOrder: 'asc' | 'desc'): AuditEventFilters {
  return {
    date_from: d.date_from || undefined,
    date_to: d.date_to || undefined,
    organization_id: d.organization_id ? Number(d.organization_id) : undefined,
    store_id: d.store_id ? Number(d.store_id) : undefined,
    event_type: d.event_type || undefined,
    category: d.category || undefined,
    severity: d.severity || undefined,
    result: d.result || undefined,
    search: d.search || undefined,
    page, page_size: pageSize, sort_by: sortBy, sort_order: sortOrder,
  };
}

export default function AuditTrailPage() {
  const { t, i18n } = useTranslation();
  const ar = i18n.language.startsWith('ar');
  const user = useAuthStore((s) => s.user);
  const { hasAccess } = useAuditAccess();

  const [draft, setDraft] = useState<DraftFilters>(EMPTY_DRAFT);
  const [applied, setApplied] = useState<DraftFilters>(EMPTY_DRAFT);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(25);
  const [sortBy, setSortBy] = useState('created_at');
  const [sortOrder, setSortOrder] = useState<'asc' | 'desc'>('desc');
  const [selected, setSelected] = useState<AuditEventRow | null>(null);
  const [exporting, setExporting] = useState<'xlsx' | 'pdf' | null>(null);

  const filters = toApiFilters(applied, page, pageSize, sortBy, sortOrder);

  const summaryQuery = useQuery({
    queryKey: ['audit-summary', applied],
    queryFn: () => auditEventsApi.summary(toApiFilters(applied, 1, 1, 'created_at', 'desc')),
    enabled: hasAccess,
  });

  const listQuery = useQuery({
    queryKey: ['audit-events', filters],
    queryFn: () => auditEventsApi.list(filters),
    enabled: hasAccess,
  });

  const detailQuery = useQuery({
    queryKey: ['audit-event-detail', selected?.id],
    queryFn: () => auditEventsApi.detail(selected!.id),
    enabled: !!selected,
  });

  if (!hasAccess) {
    return (
      <div className="grid min-h-64 place-items-center text-center text-text-muted">
        <div>
          <ShieldAlert className="mx-auto mb-3 h-10 w-10" />
          {t('audit:trail.accessDenied')}
        </div>
      </div>
    );
  }

  const apply = () => {
    setApplied(draft);
    setPage(1);
  };
  const reset = () => {
    setDraft(EMPTY_DRAFT);
    setApplied(EMPTY_DRAFT);
    setPage(1);
  };

  const organizations = user?.organizations ?? [];
  const selectedOrg = organizations.find((o) => String(o.id) === draft.organization_id);
  const storeOptions = selectedOrg?.stores ?? organizations.flatMap((o) => o.stores ?? []);

  const runExport = async (kind: 'xlsx' | 'pdf') => {
    setExporting(kind);
    try {
      const blob = kind === 'xlsx' ? await auditEventsApi.exportExcel(filters) : await auditEventsApi.exportPdf(filters);
      downloadBlob(blob, `audit-trail.${kind}`);
      toast.success(t('audit:trail.export.success'));
    } catch (err) {
      toast.error(extractError(err));
    } finally {
      setExporting(null);
    }
  };

  const fmtDate = (iso: string) => new Date(iso).toLocaleString(ar ? 'ar-EG' : 'en-GB');

  const severityBadge = (sev: string) => {
    const cls = sev === 'critical' ? 'bg-danger/10 text-danger' : sev === 'warning' ? 'bg-warning/10 text-warning' : 'bg-muted text-text-muted';
    return <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${cls}`}>{t(`audit:severity.${sev}`)}</span>;
  };
  const resultBadge = (res: string | null) => {
    if (!res) return <span className="text-text-muted">—</span>;
    const cls = res === 'blocked' ? 'bg-danger/10 text-danger' : res === 'failure' ? 'bg-warning/10 text-warning' : 'bg-emerald-500/10 text-emerald-600';
    return <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${cls}`}>{t(`audit:result.${res}`)}</span>;
  };

  const columns: Column<AuditEventRow>[] = [
    { key: 'created_at', header: t('audit:trail.table.timestamp'), render: (r) => <span className="text-xs">{fmtDate(r.created_at)}</span> },
    { key: 'event_type', header: t('audit:trail.table.event'), render: (r) => (
      <div>
        <div className="font-medium">{t(`audit:events.${r.event_type}`, r.event_type)}</div>
        <div className="text-[11px] text-text-muted" dir="ltr">{r.event_type}</div>
      </div>
    ) },
    { key: 'category', header: t('audit:trail.table.category'), render: (r) => r.category ? t(`audit:categories.${r.category}`, r.category) : '—' },
    { key: 'severity', header: t('audit:trail.table.severity'), render: (r) => severityBadge(r.severity) },
    { key: 'result', header: t('audit:trail.table.result'), render: (r) => resultBadge(r.result) },
    { key: 'actor', header: t('audit:trail.table.actor'), render: (r) => r.actor?.name ?? '—' },
    { key: 'target', header: t('audit:trail.table.target'), render: (r) => r.target?.name ?? '—' },
    { key: 'organization', header: t('audit:trail.table.organization'), render: (r) => r.organization?.name ?? '—' },
    { key: 'store', header: t('audit:trail.table.store'), render: (r) => r.store?.name ?? '—' },
    { key: 'ip_address', header: t('audit:trail.table.ip'), render: (r) => <span dir="ltr">{r.ip_address ?? '—'}</span> },
    {
      key: 'actions', header: '', render: (r) => (
        <button className="btn-outline py-1 text-xs" onClick={() => setSelected(r)}>{t('audit:trail.table.details')}</button>
      ),
    },
  ];

  const summary = summaryQuery.data;
  const cards: { key: string; label: string; value: number | undefined }[] = [
    { key: 'total', label: t('audit:trail.summary.totalEvents'), value: summary?.total_events },
    { key: 'critical', label: t('audit:trail.summary.criticalEvents'), value: summary?.critical_events },
    { key: 'blocked', label: t('audit:trail.summary.blockedActions'), value: summary?.blocked_actions },
    { key: 'failedLogins', label: t('audit:trail.summary.failedLogins'), value: summary?.failed_logins },
    { key: 'permissionChanges', label: t('audit:trail.summary.permissionChanges'), value: summary?.permission_changes },
    { key: 'exports', label: t('audit:trail.summary.dataExports'), value: summary?.data_exports },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-xl font-extrabold">{t('audit:trail.title')}</h2>
          <p className="text-sm text-text-muted">{t('audit:trail.subtitle')}</p>
        </div>
        <div className="flex gap-2">
          <button className="btn-outline" disabled={exporting !== null} onClick={() => runExport('xlsx')}>
            <Download className="h-4 w-4" />
            {exporting === 'xlsx' ? t('audit:trail.export.generating') : t('audit:trail.export.excel')}
          </button>
          <button className="btn-outline" disabled={exporting !== null} onClick={() => runExport('pdf')}>
            <Download className="h-4 w-4" />
            {exporting === 'pdf' ? t('audit:trail.export.generating') : t('audit:trail.export.pdf')}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
        {cards.map((c) => (
          <div key={c.key} className="card p-4">
            <p className="text-xs text-text-muted">{c.label}</p>
            <p className="mt-1 text-xl font-extrabold">{summaryQuery.isLoading ? '—' : (c.value ?? 0).toLocaleString(ar ? 'ar-SA' : 'en-US')}</p>
          </div>
        ))}
      </div>

      <div className="card space-y-3 p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Field label={t('audit:trail.filters.dateFrom')}>
            <input type="date" className="input" value={draft.date_from} onChange={(e) => setDraft({ ...draft, date_from: e.target.value })} />
          </Field>
          <Field label={t('audit:trail.filters.dateTo')}>
            <input type="date" className="input" value={draft.date_to} onChange={(e) => setDraft({ ...draft, date_to: e.target.value })} />
          </Field>
          <Field label={t('audit:trail.filters.organization')}>
            <select className="input" value={draft.organization_id} onChange={(e) => setDraft({ ...draft, organization_id: e.target.value, store_id: '' })}>
              <option value="">{t('audit:trail.filters.allOrganizations')}</option>
              {organizations.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </select>
          </Field>
          <Field label={t('audit:trail.filters.store')}>
            <select className="input" value={draft.store_id} onChange={(e) => setDraft({ ...draft, store_id: e.target.value })}>
              <option value="">{t('audit:trail.filters.allStores')}</option>
              {storeOptions.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </Field>
          <Field label={t('audit:trail.filters.eventType')}>
            <select className="input" value={draft.event_type} onChange={(e) => setDraft({ ...draft, event_type: e.target.value })}>
              <option value="">{t('audit:trail.filters.allEventTypes')}</option>
              {EVENT_TYPES.map((ev) => <option key={ev} value={ev}>{t(`audit:events.${ev}`)}</option>)}
            </select>
          </Field>
          <Field label={t('audit:trail.filters.category')}>
            <select className="input" value={draft.category} onChange={(e) => setDraft({ ...draft, category: e.target.value })}>
              <option value="">{t('audit:trail.filters.allCategories')}</option>
              {CATEGORIES.map((c) => <option key={c} value={c}>{t(`audit:categories.${c}`)}</option>)}
            </select>
          </Field>
          <Field label={t('audit:trail.filters.severity')}>
            <select className="input" value={draft.severity} onChange={(e) => setDraft({ ...draft, severity: e.target.value })}>
              <option value="">{t('audit:trail.filters.allSeverities')}</option>
              {SEVERITIES.map((s) => <option key={s} value={s}>{t(`audit:severity.${s}`)}</option>)}
            </select>
          </Field>
          <Field label={t('audit:trail.filters.result')}>
            <select className="input" value={draft.result} onChange={(e) => setDraft({ ...draft, result: e.target.value })}>
              <option value="">{t('audit:trail.filters.allResults')}</option>
              {RESULTS.map((r) => <option key={r} value={r}>{t(`audit:result.${r}`)}</option>)}
            </select>
          </Field>
          <div className="sm:col-span-2 lg:col-span-2">
            <Field label={t('audit:trail.filters.search')}>
              <input className="input" value={draft.search} onChange={(e) => setDraft({ ...draft, search: e.target.value })} />
            </Field>
          </div>
        </div>
        <div className="flex justify-end gap-2">
          <button className="btn-outline" onClick={reset}>
            <RotateCcw className="h-4 w-4" />
            {t('audit:trail.filters.reset')}
          </button>
          <button className="btn-primary" disabled={listQuery.isFetching} onClick={apply}>
            <Filter className="h-4 w-4" />
            {t('audit:trail.filters.apply')}
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="text-text-muted">{t('common.sort', 'Sort')}:</span>
        <select className="input py-1 text-xs" value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
          <option value="created_at">{t('audit:trail.table.timestamp')}</option>
          <option value="severity">{t('audit:trail.table.severity')}</option>
          <option value="result">{t('audit:trail.table.result')}</option>
          <option value="event_type">{t('audit:trail.table.event')}</option>
          <option value="category">{t('audit:trail.table.category')}</option>
        </select>
        <select className="input py-1 text-xs" value={sortOrder} onChange={(e) => setSortOrder(e.target.value as 'asc' | 'desc')}>
          <option value="desc">↓</option>
          <option value="asc">↑</option>
        </select>
      </div>

      {listQuery.isError ? (
        <ErrorState message={t('audit:trail.error')} onRetry={() => listQuery.refetch()} />
      ) : listQuery.isLoading ? (
        <TableSkeleton />
      ) : !listQuery.data?.items.length ? (
        <EmptyState message={t('audit:trail.empty')} />
      ) : (
        <>
          <DataTable columns={columns} rows={listQuery.data.items} onRowClick={setSelected} />
          <Pagination page={page} pages={listQuery.data.pages} total={listQuery.data.total} onPage={setPage} />
        </>
      )}

      {selected && (
        <Modal open title={t('audit:trail.drawer.title')} onClose={() => setSelected(null)} panelClassName="max-w-2xl">
          {detailQuery.isLoading ? (
            <TableSkeleton rows={4} />
          ) : detailQuery.data ? (
            <div className="space-y-3 text-sm">
              <div className="font-bold">{t(`audit:events.${detailQuery.data.event_type}`, detailQuery.data.event_type)}</div>
              <div className="rounded-lg bg-muted/30 p-2 text-xs text-text-muted" dir="ltr">
                {t('audit:trail.drawer.technicalCode')}: {detailQuery.data.event_type}
              </div>
              <Grid>
                <Item label={t('audit:trail.drawer.actor')} value={detailQuery.data.actor?.name} />
                <Item label={t('audit:trail.drawer.target')} value={detailQuery.data.target?.name} />
                <Item label={t('audit:trail.drawer.organization')} value={detailQuery.data.organization?.name} />
                <Item label={t('audit:trail.drawer.store')} value={detailQuery.data.store?.name} />
                <Item label={t('audit:trail.drawer.entity')} value={detailQuery.data.entity_id ? `${detailQuery.data.entity_type} #${detailQuery.data.entity_id}` : detailQuery.data.entity_type} />
                <Item label={t('audit:trail.drawer.ip')} value={detailQuery.data.ip_address ?? undefined} dir="ltr" />
                <Item label={t('audit:trail.drawer.requestId')} value={detailQuery.data.request_id ?? undefined} dir="ltr" />
                <Item label={t('audit:trail.table.timestamp')} value={fmtDate(detailQuery.data.created_at)} />
              </Grid>
              {detailQuery.data.user_agent && (
                <p className="truncate text-xs text-text-muted" dir="ltr" title={detailQuery.data.user_agent}>
                  {t('audit:trail.drawer.userAgent')}: {detailQuery.data.user_agent}
                </p>
              )}
              <div>
                <b className="text-xs text-text-muted">{t('audit:trail.drawer.metadata')}</b>
                {detailQuery.data.metadata && Object.keys(detailQuery.data.metadata).length ? (
                  <pre className="mt-1 max-h-48 overflow-auto rounded-lg bg-muted/30 p-2 text-[11px]" dir="ltr">
                    {JSON.stringify(detailQuery.data.metadata, null, 2)}
                  </pre>
                ) : (
                  <p className="text-xs text-text-muted">{t('audit:trail.drawer.noMetadata')}</p>
                )}
              </div>
              <RelatedList title={t('audit:trail.drawer.relatedByRequest')} items={detailQuery.data.related_by_request_id} empty={t('audit:trail.drawer.noRelated')} />
              <RelatedList title={t('audit:trail.drawer.relatedByEntity')} items={detailQuery.data.related_by_entity} empty={t('audit:trail.drawer.noRelated')} />
            </div>
          ) : null}
        </Modal>
      )}
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-[11px] font-semibold text-text-muted">{label}</span>
      {children}
    </label>
  );
}

function Grid({ children }: { children: React.ReactNode }) {
  return <div className="grid grid-cols-2 gap-2">{children}</div>;
}

function Item({ label, value, dir }: { label: string; value?: string; dir?: 'ltr' | 'rtl' }) {
  return (
    <div>
      <div className="text-[11px] text-text-muted">{label}</div>
      <div className="truncate text-sm" dir={dir}>{value || '—'}</div>
    </div>
  );
}

function RelatedList({ title, items, empty }: {
  title: string; empty: string;
  items: { id: number; event_type: string; created_at: string }[];
}) {
  const { t } = useTranslation();
  return (
    <div>
      <b className="text-xs text-text-muted">{title}</b>
      {items.length ? (
        <ul className="mt-1 space-y-1 text-xs">
          {items.map((e) => (
            <li key={e.id} className="flex items-center justify-between rounded-lg bg-muted/20 px-2 py-1">
              <span>{t(`audit:events.${e.event_type}`, e.event_type)}</span>
              <span className="text-text-muted" dir="ltr">{new Date(e.created_at).toLocaleString()}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-xs text-text-muted">{empty}</p>
      )}
    </div>
  );
}
