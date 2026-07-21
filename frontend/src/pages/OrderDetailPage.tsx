import { useQuery } from '@tanstack/react-query';
import { ArrowRight } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useNavigate, useParams } from 'react-router-dom';

import { ordersApi } from '@/api/endpoints';
import { SectionCard } from '@/components/common/Card';
import { PageSkeleton } from '@/components/common/States';
import { SeverityBadge, StatusBadge } from '@/components/common/StatusBadge';
import { formatCurrency, formatDate } from '@/lib/utils';

export default function OrderDetailPage() {
  const { t } = useTranslation(['domain', 'common']);
  const { id } = useParams();
  const navigate = useNavigate();
  const { data, isLoading } = useQuery({
    queryKey: ['order', id],
    queryFn: () => ordersApi.detail(Number(id)),
    enabled: !!id,
  });

  if (isLoading || !data) return <PageSkeleton />;
  const s = data.summary;

  return (
    <div className="space-y-4">
      <button className="btn-ghost gap-1" onClick={() => navigate(-1)}>
        <ArrowRight className="h-4 w-4" /> {t('common:actions.previous')}
      </button>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-extrabold text-text-main">
          {t('domain:order.orderNumber')}: {s.order_number ?? t('common:states.notAvailable')}
        </h2>
        <StatusBadge status={s.status_normalized} />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <SectionCard title={t('common:common.total')} className="lg:col-span-1">
          <dl className="space-y-2 text-sm">
            <Row label={t('domain:order.total')} value={formatCurrency(s.order_total)} />
            <Row label={t('domain:order.cost')} value={formatCurrency(s.total_cost)} />
            <Row label={t('domain:order.profit')} value={formatCurrency(s.profit)} />
            <Row label={t('domain:order.date')} value={formatDate(s.created_at, true)} />
            <Row label={t('domain:order.referenceNumber')} value={s.reference_number ?? '—'} />
            <Row label={t('domain:order.paymentMethod')} value={s.payment_method ?? '—'} />
            <Row label={t('domain:order.paymentBrand')} value={s.payment_brand ?? '—'} />
            <Row label={t('domain:order.sourceFile')} value={s.source_file ?? '—'} />
          </dl>
        </SectionCard>

        <SectionCard title={t('domain:order.calculationMethod')} className="lg:col-span-2">
          <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
            <Tag label="total_source" value={t(`domain:calc.${data.calculation.total_source}`, { defaultValue: String(data.calculation.total_source) })} />
            <Tag label="total_mode" value={t(`domain:calc.${data.calculation.total_calculation_mode}`, { defaultValue: String(data.calculation.total_calculation_mode) })} />
            <Tag label="cost_source" value={t(`domain:calc.${data.calculation.cost_source}`, { defaultValue: String(data.calculation.cost_source) })} />
            <Tag label="profit_source" value={t(`domain:calc.${data.calculation.profit_source}`, { defaultValue: String(data.calculation.profit_source) })} />
            <Tag label={t('domain:order.statusOriginal')} value={String(data.status.original ?? '—')} />
            <Tag label={t('domain:order.statusNormalized')} value={String(data.status.normalized)} />
          </div>
          {data.calculation.calculation_warning && (
            <div className="mt-3 rounded-lg bg-warning/10 px-3 py-2 text-xs text-warning">{String(data.calculation.calculation_warning)}</div>
          )}
        </SectionCard>
      </div>

      <SectionCard title={t('domain:order.items')}>
        <div className="overflow-x-auto rounded-xl border border-card-border">
          <table className="w-full text-right text-sm">
            <thead className="bg-primary-light/60">
              <tr>
                <th className="px-3 py-2 text-primary">{t('domain:fields.product_name')}</th>
                <th className="px-3 py-2 text-primary">{t('domain:fields.vendor_name')}</th>
                <th className="px-3 py-2 text-primary">{t('domain:fields.qty')}</th>
                <th className="px-3 py-2 text-primary">{t('domain:fields.unit_price')}</th>
                <th className="px-3 py-2 text-primary">{t('domain:order.total')}</th>
                <th className="px-3 py-2 text-primary">{t('domain:order.profit')}</th>
                <th className="px-3 py-2 text-primary">{t('domain:order.excelRow')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-card-border">
              {data.items.map((it, i) => (
                <tr key={i}>
                  <td className="px-3 py-2 text-text-main">{String(it.product_name ?? '—')}</td>
                  <td className="px-3 py-2 text-text-muted">{String(it.vendor_name ?? '—')}</td>
                  <td className="px-3 py-2">{String(it.qty ?? '—')}</td>
                  <td className="px-3 py-2">{formatCurrency(Number(it.unit_price ?? 0))}</td>
                  <td className="px-3 py-2">{formatCurrency(Number(it.line_total ?? 0))}</td>
                  <td className="px-3 py-2">{formatCurrency(Number(it.profit ?? 0))}</td>
                  <td className="px-3 py-2 text-text-muted">{String(it.excel_row_number ?? '—')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SectionCard>

      {data.issues.length > 0 && (
        <SectionCard title={t('domain:order.missingData')}>
          <ul className="space-y-2">
            {data.issues.map((iss, i) => (
              <li key={i} className="flex items-center gap-3 rounded-lg border border-card-border px-3 py-2 text-sm">
                <SeverityBadge severity={String(iss.severity)} />
                <span className="text-text-main">{String(iss.message_ar)}</span>
                <span className="ms-auto text-xs text-text-muted">
                  {t('domain:order.excelRow')}: {String(iss.excel_row_number ?? '—')}
                </span>
              </li>
            ))}
          </ul>
        </SectionCard>
      )}

      <SectionCard title={t('domain:order.sourceRows')}>
        <div className="space-y-2">
          {data.source_rows.map((sr, i) => (
            <details key={i} className="rounded-lg border border-card-border px-3 py-2 text-sm">
              <summary className="cursor-pointer text-text-main">
                {t('domain:order.excelRow')} {sr.excel_row_number} · {sr.sheet_name}
              </summary>
              <pre dir="ltr" className="mt-2 overflow-x-auto rounded bg-black/5 p-2 text-xs dark:bg-white/5">
                {JSON.stringify(sr.raw_data, null, 2)}
              </pre>
            </details>
          ))}
        </div>
      </SectionCard>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between border-b border-card-border pb-1.5">
      <dt className="text-text-muted">{label}</dt>
      <dd className="font-semibold text-text-main">{value}</dd>
    </div>
  );
}

function Tag({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-primary-light/50 px-3 py-2">
      <div className="text-[11px] text-text-muted">{label}</div>
      <div className="font-semibold text-text-main">{value}</div>
    </div>
  );
}
