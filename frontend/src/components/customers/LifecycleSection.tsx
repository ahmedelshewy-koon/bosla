import { useQuery } from '@tanstack/react-query';
import { Layers, RotateCcw, UserCheck, UserMinus, UserPlus, Users } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { extractError } from '@/api/client';
import { customersApi, jobsApi, type LifecycleMovementItem, type LifecycleOpts } from '@/api/endpoints';
import { TrendChart } from '@/components/charts/Charts';
import { SectionCard } from '@/components/common/Card';
import { type Column, DataTable, Pagination } from '@/components/common/DataTable';
import { ExportButtons } from '@/components/common/ExportButtons';
import { toast } from '@/components/common/Toast';
import { KpiCard } from '@/components/common/KpiCard';
import { cn, formatCurrency, formatDate, formatNumber } from '@/lib/utils';
import { useFilterStore } from '@/stores/filters';
import { useJobsStore } from '@/stores/jobs';

const GAP_OPTIONS = [7, 14, 30, 60, 90];
const INACTIVITY_OPTIONS = [30, 60, 90];
type Segment = 'new' | 'existing' | 'reactivated' | 'retained' | 'lost' | 'active' | 'inactive';

export function LifecycleSection() {
  const { t } = useTranslation(['pages', 'domain', 'common']);
  const applied = useFilterStore((s) => s.applied);

  const [gapDays, setGapDays] = useState(30);
  const [inactivityDays, setInactivityDays] = useState(90);
  const [scope, setScope] = useState<'global' | 'filtered'>('global');
  const [segment, setSegment] = useState<Segment | null>(null);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');

  const opts: LifecycleOpts = {
    reactivation_gap_days: gapDays,
    inactivity_days: inactivityDays,
    cohort_scope: scope,
  };

  const trackJob = useJobsStore((s) => s.track);
  async function backgroundExport() {
    try {
      const job = await jobsApi.createExport('customer_lifecycle_excel', { ...applied, ...opts });
      trackJob(job);
      toast.success(t('pages:jobs.queued'));
    } catch (err) {
      toast.error(extractError(err));
    }
  }

  const summary = useQuery({
    queryKey: ['lifecycle-summary', applied, opts],
    queryFn: () => customersApi.lifecycleSummary(applied, opts),
  });
  const trends = useQuery({
    queryKey: ['lifecycle-trends', applied, opts],
    queryFn: () => customersApi.lifecycleTrends(applied, opts, 'month'),
  });
  const movements = useQuery({
    queryKey: ['lifecycle-movements', applied, opts, segment, page, search],
    queryFn: () => customersApi.lifecycleMovements(applied, segment as string, opts, page, search || undefined),
    enabled: segment !== null,
  });

  const s = summary.data;
  const hasEntityFilters = Boolean(
    applied.vendor_name || applied.product_name || applied.payment_method || applied.payment_brand,
  );
  const newLabel =
    scope === 'filtered' && hasEntityFilters
      ? t('pages:customers.lifecycle.newFiltered')
      : t('pages:customers.lifecycle.new');

  const pick = (seg: Segment) => {
    setSegment((cur) => (cur === seg ? null : seg));
    setPage(1);
  };

  const rate = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${v.toFixed(1)}%`);

  const buckets = (trends.data?.buckets ?? []).map((b) => ({
    ...b,
    label: b.bucket.slice(0, 7),
  }));

  return (
    <SectionCard
      title={t('pages:customers.lifecycle.title')}
      action={
        <div className="flex flex-wrap items-center gap-2">
          <LabeledSelect
            label={t('pages:customers.lifecycle.gapLabel')}
            value={gapDays}
            options={GAP_OPTIONS}
            unit={t('pages:customers.lifecycle.days')}
            onChange={(v) => setGapDays(v)}
          />
          <LabeledSelect
            label={t('pages:customers.lifecycle.inactivityLabel')}
            value={inactivityDays}
            options={INACTIVITY_OPTIONS}
            unit={t('pages:customers.lifecycle.days')}
            onChange={(v) => setInactivityDays(v)}
          />
          <div className="flex gap-1" role="group" aria-label={t('pages:customers.lifecycle.scope')}>
            {(['global', 'filtered'] as const).map((sc) => (
              <button
                key={sc}
                className={cn('btn-outline px-2.5 py-1 text-xs', scope === sc && 'border-primary text-primary')}
                onClick={() => setScope(sc)}
              >
                {t(`pages:customers.lifecycle.scope_${sc}`)}
              </button>
            ))}
          </div>
          <ExportButtons excelPath="customer-lifecycle/excel" pdfPath="customer-lifecycle/pdf" baseName="bawsala-customer-lifecycle" />
          <button className="btn-outline" onClick={backgroundExport} title={t('pages:jobs.backgroundExportHint')}>
            <Layers className="h-4 w-4" />
            {t('pages:jobs.backgroundExport')}
          </button>
        </div>
      }
    >
      {/* KPI deck — clicking a segment card opens the matching drill-down list */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
        <KpiCard
          label={newLabel}
          value={formatNumber(s?.segments.new.count ?? 0)}
          accent="success"
          icon={<UserPlus className="h-5 w-5" />}
          onClick={() => pick('new')}
        />
        <KpiCard
          label={t('pages:customers.lifecycle.existing')}
          value={formatNumber(s?.segments.existing.count ?? 0)}
          accent="primary"
          icon={<Users className="h-5 w-5" />}
          onClick={() => pick('existing')}
        />
        <KpiCard
          label={t('pages:customers.lifecycle.reactivated')}
          value={formatNumber(s?.segments.reactivated.count ?? 0)}
          accent="info"
          icon={<RotateCcw className="h-5 w-5" />}
          onClick={() => pick('reactivated')}
        />
        <KpiCard
          label={t('pages:customers.lifecycle.retained')}
          value={formatNumber(s?.segments.retained.count ?? 0)}
          hint={`${t('pages:customers.lifecycle.retention')}: ${rate(s?.totals.retention_rate)}`}
          accent="cyan"
          icon={<UserCheck className="h-5 w-5" />}
          onClick={() => pick('retained')}
        />
        <KpiCard
          label={t('pages:customers.lifecycle.lost')}
          value={formatNumber(s?.segments.lost.count ?? 0)}
          hint={`${t('pages:customers.lifecycle.revenueAtRisk')}: ${formatCurrency(s?.segments.lost.revenue_at_risk ?? 0)}`}
          accent="danger"
          icon={<UserMinus className="h-5 w-5" />}
          onClick={() => pick('lost')}
        />
      </div>
      <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <KpiCard label={t('pages:customers.lifecycle.retention')} value={rate(s?.totals.retention_rate)} accent="success" />
        <KpiCard label={t('pages:customers.lifecycle.churn')} value={rate(s?.totals.churn_rate)} accent="warning" />
        <KpiCard
          label={t('pages:customers.lifecycle.active')}
          value={formatNumber(s?.active.count ?? 0)}
          accent="success"
          onClick={() => pick('active')}
        />
        <KpiCard
          label={t('pages:customers.lifecycle.inactive')}
          value={formatNumber(s?.inactive.count ?? 0)}
          accent="warning"
          onClick={() => pick('inactive')}
        />
      </div>

      {/* Monthly movement charts */}
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <div>
          <h4 className="mb-2 text-sm font-bold text-text-main">{t('pages:customers.lifecycle.trendTitle')}</h4>
          <TrendChart
            data={buckets}
            xKey="label"
            series={[
              { key: 'new', name: newLabel },
              { key: 'existing', name: t('pages:customers.lifecycle.existing') },
              { key: 'reactivated', name: t('pages:customers.lifecycle.reactivated') },
            ]}
            height={260}
          />
        </div>
        <div>
          <h4 className="mb-2 text-sm font-bold text-text-main">{t('pages:customers.lifecycle.retentionTitle')}</h4>
          <TrendChart
            data={buckets}
            xKey="label"
            series={[
              { key: 'retained', name: t('pages:customers.lifecycle.retained'), color: '#16A34A' },
              { key: 'lost', name: t('pages:customers.lifecycle.lost'), color: '#DC2626' },
            ]}
            height={260}
            area={false}
          />
        </div>
      </div>

      {/* Drill-down list for the selected segment */}
      {segment !== null && (
        <div className="mt-4">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <h4 className="text-sm font-bold text-text-main">
              {t('pages:customers.lifecycle.movementsTitle')} — {t(`pages:customers.lifecycle.${segment}`)}
            </h4>
            <input
              type="search"
              className="input max-w-56 py-1.5 text-sm"
              placeholder={t('pages:customers.lifecycle.search')}
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </div>
          <DataTable<LifecycleMovementItem & { id: string }>
            columns={movementColumns(t, segment)}
            rows={(movements.data?.items ?? []).map((i) => ({ ...i, id: i.customer_key }))}
            loading={movements.isLoading}
          />
          <Pagination
            page={movements.data?.page ?? 1}
            pages={movements.data?.pages ?? 0}
            total={movements.data?.total ?? 0}
            onPage={setPage}
          />
        </div>
      )}
    </SectionCard>
  );
}

function LabeledSelect({
  label,
  value,
  options,
  unit,
  onChange,
}: {
  label: string;
  value: number;
  options: number[];
  unit: string;
  onChange: (v: number) => void;
}) {
  return (
    <label className="flex items-center gap-1 text-xs text-text-muted">
      {label}
      <select
        className="input px-1.5 py-1 text-xs"
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
      >
        {options.map((o) => (
          <option key={o} value={o}>
            {o} {unit}
          </option>
        ))}
      </select>
    </label>
  );
}

function movementColumns(t: (k: string) => string, segment: Segment): Column<LifecycleMovementItem>[] {
  const base: Column<LifecycleMovementItem>[] = [
    { key: 'display_name', header: t('domain:fields.customer_name'), render: (r: LifecycleMovementItem) => r.display_name },
    { key: 'mobile', header: t('domain:fields.mobile'), render: (r: LifecycleMovementItem) => r.mobile ?? '—' },
    { key: 'orders', header: t('pages:customers.orders'), align: 'center' as const },
    {
      key: 'revenue',
      header: t('pages:customers.lifecycle.revenue'),
      align: 'end' as const,
      render: (r: LifecycleMovementItem) => formatCurrency(r.revenue),
    },
    { key: 'first_purchase', header: t('pages:customers.firstPurchase'), render: (r: LifecycleMovementItem) => formatDate(r.first_purchase) },
    { key: 'last_purchase', header: t('pages:customers.lastPurchase'), render: (r: LifecycleMovementItem) => formatDate(r.last_purchase) },
  ];
  if (segment === 'reactivated') {
    base.push(
      {
        key: 'previous_last_purchase_at',
        header: t('pages:customers.lifecycle.prevLastPurchase'),
        render: (r: LifecycleMovementItem) => formatDate(r.previous_last_purchase_at),
      },
      {
        key: 'reactivated_at',
        header: t('pages:customers.lifecycle.returnDate'),
        render: (r: LifecycleMovementItem) => formatDate(r.reactivated_at),
      },
      {
        key: 'gap_days',
        header: t('pages:customers.lifecycle.gapDays'),
        align: 'center' as const,
        render: (r: LifecycleMovementItem) => (r.gap_days === null ? '—' : String(r.gap_days)),
      },
    );
  }
  if (segment === 'lost') {
    base.push({
      key: 'revenue_at_risk',
      header: t('pages:customers.lifecycle.revenueAtRisk'),
      align: 'end' as const,
      render: (r: LifecycleMovementItem) => formatCurrency(r.revenue_at_risk ?? 0),
    });
  }
  return base;
}
