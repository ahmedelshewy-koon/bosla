import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { suggestionsApi } from '@/api/endpoints';
import { SectionCard } from '@/components/common/Card';
import { DataTable } from '@/components/common/DataTable';
import { FilterBar } from '@/components/common/FilterBar';
import { KpiCard } from '@/components/common/KpiCard';
import { ReasonBadge } from '@/components/common/StatusBadge';
import { toast } from '@/components/common/Toast';
import { formatCurrency, formatPercent } from '@/lib/utils';
import { useAuthStore } from '@/stores/auth';
import { useFilterStore } from '@/stores/filters';
import type { SuggestionRow, SuggestionStatus } from '@/types';

export default function SuggestionsPage() {
  const { t } = useTranslation(['pages', 'domain', 'common']);
  const qc = useQueryClient();
  const applied = useFilterStore((s) => s.applied);
  const isAdmin = useAuthStore((state) => state.user?.role === 'admin');
  const [includeHandled, setIncludeHandled] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ['suggestions', applied, includeHandled],
    queryFn: () => suggestionsApi.list(applied, includeHandled),
  });

  const act = useMutation({
    mutationFn: ({ product, status }: { product: string; status: SuggestionStatus }) =>
      suggestionsApi.act(product, status),
    onSuccess: () => {
      toast.success(t('pages:suggestions.actionSaved'));
      void qc.invalidateQueries({ queryKey: ['suggestions'] });
    },
  });

  const rows = data ?? [];
  const decliningCount = rows.filter((r) => r.reasons.some((x) => x.type === 'declining_sales')).length;
  const opportunityCount = rows.filter((r) => r.reasons.some((x) => x.type === 'high_margin_low_volume')).length;
  const topSellerCount = rows.filter((r) => r.reasons.some((x) => x.type === 'top_seller_momentum')).length;

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-extrabold text-text-main">{t('pages:suggestions.title')}</h2>
      <p className="text-sm text-text-muted">{t('pages:suggestions.subtitle')}</p>
      <FilterBar />

      {!applied.date_from && (
        <p className="text-xs text-text-muted">{t('pages:suggestions.noPreviousPeriod')}</p>
      )}

      <div className="flex flex-wrap gap-4 text-sm">
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={includeHandled} onChange={(e) => setIncludeHandled(e.target.checked)} />
          {t('pages:suggestions.includeHandled')}
        </label>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
        <KpiCard label={t('pages:suggestions.total')} value={String(rows.length)} accent="primary" />
        <KpiCard label={t('pages:suggestions.declining')} value={String(decliningCount)} accent="danger" />
        <KpiCard label={t('pages:suggestions.opportunity')} value={String(opportunityCount)} accent="info" />
        <KpiCard label={t('pages:suggestions.topSeller')} value={String(topSellerCount)} accent="success" />
      </div>

      <SectionCard title={t('pages:suggestions.title')}>
        <DataTable<SuggestionRow & { id: string }>
          columns={[
            {
              key: 'product_name',
              header: t('domain:fields.product_name'),
              render: (r) => (
                <div>
                  <div className="font-medium text-text-main">{r.product_name}</div>
                  <div className="text-xs text-text-muted">{r.vendor_name ?? '—'}</div>
                </div>
              ),
            },
            { key: 'current_price', header: t('pages:suggestions.currentPrice'), align: 'end', render: (r) => formatCurrency(r.offer.current_price, 2) },
            {
              key: 'suggested_price',
              header: t('pages:suggestions.suggestedPrice'),
              align: 'end',
              render: (r) => <span className="font-bold text-success">{formatCurrency(r.offer.suggested_price, 2)}</span>,
            },
            { key: 'discount_pct', header: t('pages:suggestions.discount'), align: 'center', render: (r) => `-${formatPercent(r.offer.discount_pct, 1)}` },
            { key: 'margin_after_discount', header: t('pages:suggestions.marginAfterDiscount'), align: 'end', render: (r) => formatPercent(r.offer.margin_after_discount) },
            { key: 'total_sales', header: t('domain:order.total'), align: 'end', render: (r) => formatCurrency(r.total_sales) },
            {
              key: 'reasons',
              header: t('pages:suggestions.reasons'),
              render: (r) => (
                <div className="flex flex-wrap gap-1">
                  {r.reasons.map((reason) => (
                    <ReasonBadge key={reason.type} type={reason.type} title={reason.message_ar} />
                  ))}
                </div>
              ),
            },
            {
              key: 'actions',
              header: '',
              align: 'end',
              render: (r) =>
                !isAdmin ? (
                  <span className="text-xs text-text-muted">{t('pages:users.viewOnly')}</span>
                ) : r.status === 'pending' ? (
                  <div className="flex justify-end gap-2">
                    <button
                      className="btn-outline px-2 py-1 text-xs"
                      disabled={act.isPending}
                      onClick={() => act.mutate({ product: r.product_name, status: 'applied' })}
                    >
                      {t('pages:suggestions.markApplied')}
                    </button>
                    <button
                      className="btn-outline px-2 py-1 text-xs"
                      disabled={act.isPending}
                      onClick={() => act.mutate({ product: r.product_name, status: 'dismissed' })}
                    >
                      {t('pages:suggestions.dismiss')}
                    </button>
                  </div>
                ) : (
                  <div className="flex items-center justify-end gap-2">
                    <span className={r.status === 'applied' ? 'badge bg-success/10 text-success' : 'badge bg-zinc-400/15 text-zinc-500'}>
                      {t(r.status === 'applied' ? 'pages:suggestions.statusApplied' : 'pages:suggestions.statusDismissed')}
                    </span>
                    <button
                      className="btn-outline px-2 py-1 text-xs"
                      disabled={act.isPending}
                      onClick={() => act.mutate({ product: r.product_name, status: 'pending' })}
                    >
                      {t('pages:suggestions.undo')}
                    </button>
                  </div>
                ),
            },
          ]}
          rows={rows.map((r) => ({ ...r, id: r.product_name }))}
          loading={isLoading}
          emptyMessage={t('pages:suggestions.empty')}
        />
      </SectionCard>
    </div>
  );
}
