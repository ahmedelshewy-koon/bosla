import { useTranslation } from 'react-i18next';

import type { SiteAnalyticsFilters } from '@/types';

const QUICK_PERIODS: { key: string; days: number }[] = [
  { key: '7d', days: 7 },
  { key: '30d', days: 30 },
  { key: '90d', days: 90 },
];

function isoDate(d: Date) {
  return d.toISOString().slice(0, 10);
}

function periodFor(days: number): { date_from: string; date_to: string } {
  const now = new Date();
  const from = new Date(now);
  from.setDate(now.getDate() - days);
  return { date_from: isoDate(from), date_to: isoDate(now) };
}

/** Default range for the Site Analytics tab: the last 30 days, no comparison. */
export function defaultSiteAnalyticsFilters(): SiteAnalyticsFilters {
  return { ...periodFor(30), compare: false };
}

export function SiteAnalyticsFilterBar({
  value,
  onChange,
}: {
  value: SiteAnalyticsFilters;
  onChange: (next: SiteAnalyticsFilters) => void;
}) {
  const { t } = useTranslation(['pages', 'common']);

  return (
    <div className="card flex flex-wrap items-end gap-3 p-4">
      <div className="flex flex-wrap gap-1.5">
        {QUICK_PERIODS.map((p) => (
          <button
            key={p.key}
            type="button"
            className="btn-outline px-2.5 py-1 text-xs"
            onClick={() => onChange({ ...value, ...periodFor(p.days) })}
          >
            {t(`pages:siteAnalytics.filters.${p.key}`)}
          </button>
        ))}
      </div>
      <div className="flex flex-col">
        <label className="mb-1 text-[11px] text-text-muted">{t('common:common.from')}</label>
        <input
          type="date"
          className="input py-1.5"
          value={value.date_from}
          max={value.date_to}
          onChange={(e) => onChange({ ...value, date_from: e.target.value })}
        />
      </div>
      <div className="flex flex-col">
        <label className="mb-1 text-[11px] text-text-muted">{t('common:common.to')}</label>
        <input
          type="date"
          className="input py-1.5"
          value={value.date_to}
          min={value.date_from}
          onChange={(e) => onChange({ ...value, date_to: e.target.value })}
        />
      </div>
      <label className="flex items-center gap-2 pb-2 text-sm text-text-main">
        <input
          type="checkbox"
          checked={value.compare ?? false}
          onChange={(e) => onChange({ ...value, compare: e.target.checked })}
        />
        {t('pages:siteAnalytics.filters.compare')}
      </label>
    </div>
  );
}
