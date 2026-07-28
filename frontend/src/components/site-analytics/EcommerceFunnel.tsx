import { useTranslation } from 'react-i18next';

import { EmptyState, TableSkeleton } from '@/components/common/States';
import { formatNumber } from '@/lib/utils';
import type { FunnelStep } from '@/types';

/** Single-hue magnitude bars (one series → no legend needed; the section
 * title already names it). Drop-off is a plain number, never color-alone —
 * the "-x%" text itself carries the meaning, with red as reinforcement only. */
export function EcommerceFunnel({ steps, loading }: { steps: FunnelStep[] | undefined; loading: boolean }) {
  const { t } = useTranslation(['pages']);
  if (loading) return <TableSkeleton rows={5} />;
  if (!steps || steps.every((s) => s.count === 0)) return <EmptyState />;

  const max = Math.max(1, ...steps.map((s) => s.count));

  return (
    <div className="space-y-3">
      {steps.map((s) => (
        <div key={s.event_name} className="space-y-1">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-text-main">{t(`pages:siteAnalytics.funnel.${s.name}`)}</span>
            <span className="tabular-nums text-text-muted">
              {formatNumber(s.count)}
              {s.drop_off_pct !== null && (
                <span className="ms-2 font-semibold text-danger">
                  −{s.drop_off_pct.toFixed(1)}%
                </span>
              )}
            </span>
          </div>
          <div className="h-3 w-full overflow-hidden rounded bg-primary-light/40">
            <div
              className="h-full rounded bg-primary transition-all duration-300"
              style={{ width: `${Math.max(2, (s.count / max) * 100)}%` }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}
