import { useQuery } from '@tanstack/react-query';
import { ChevronDown, Filter, RotateCcw, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { dashboardApi, importsApi, productsApi, vendorsApi } from '@/api/endpoints';
import { useFilterStore } from '@/stores/filters';
import type { Filters } from '@/types';

const STATUSES = ['COMPLETED', 'PENDING', 'PROCESSING', 'FAILED', 'CANCELLED', 'REFUNDED', 'UNKNOWN'];

const QUICK_PERIODS: { key: string; label: string; days?: number; special?: string }[] = [
  { key: 'today', label: 'اليوم', days: 0 },
  { key: 'yesterday', label: 'أمس', special: 'yesterday' },
  { key: '7d', label: 'آخر 7 أيام', days: 7 },
  { key: '30d', label: 'آخر 30 يوم', days: 30 },
  { key: 'month', label: 'الشهر الحالي', special: 'month' },
  { key: 'prevMonth', label: 'الشهر السابق', special: 'prevMonth' },
];

function isoDate(d: Date) {
  return d.toISOString().slice(0, 10);
}

function computePeriod(p: (typeof QUICK_PERIODS)[number]): { date_from?: string; date_to?: string } {
  const now = new Date();
  if (p.special === 'yesterday') {
    const y = new Date(now);
    y.setDate(now.getDate() - 1);
    return { date_from: isoDate(y), date_to: isoDate(y) };
  }
  if (p.special === 'month') {
    return { date_from: isoDate(new Date(now.getFullYear(), now.getMonth(), 1)), date_to: isoDate(now) };
  }
  if (p.special === 'prevMonth') {
    const from = new Date(now.getFullYear(), now.getMonth() - 1, 1);
    const to = new Date(now.getFullYear(), now.getMonth(), 0);
    return { date_from: isoDate(from), date_to: isoDate(to) };
  }
  const from = new Date(now);
  from.setDate(now.getDate() - (p.days ?? 0));
  return { date_from: isoDate(from), date_to: isoDate(now) };
}

export function FilterBar() {
  const { t, i18n } = useTranslation();
  const isAr = i18n.language.startsWith('ar');
  const { draft, applied, setDraft, apply, reset, removeFilter } = useFilterStore();

  const { data: vendors } = useQuery({
    queryKey: ['filter-vendors'],
    queryFn: () => vendorsApi.list({}, 100),
    staleTime: 5 * 60_000,
  });
  const { data: brands } = useQuery({
    queryKey: ['filter-brands'],
    queryFn: () => productsApi.brands(),
    staleTime: 5 * 60_000,
  });
  const { data: imports } = useQuery({
    queryKey: ['filter-imports'],
    queryFn: () => importsApi.list(1),
    staleTime: 5 * 60_000,
  });
  // Full country list (statuses-agnostic) so the dropdown stays stable regardless
  // of the currently applied filters.
  const { data: countries } = useQuery({
    queryKey: ['filter-countries'],
    queryFn: () => dashboardApi.countries({ sales_status_scope: 'all' }),
    staleTime: 5 * 60_000,
  });
  const countryLabel = (code: string) => {
    const c = countries?.find((x) => x.country_code === code);
    return c ? `${c.flag} ${isAr ? c.country_ar : c.country_en}` : code;
  };

  const activeChips = Object.entries(applied).filter(
    ([k, v]) => v !== undefined && v !== '' && k !== 'sales_status_scope',
  ) as [keyof Filters, string][];

  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  // Close the dropdown when clicking outside it or pressing Escape.
  useEffect(() => {
    if (!open) return;
    const onPointer = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', onPointer);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onPointer);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  const applyAndClose = () => {
    apply();
    setOpen(false);
  };

  return (
    <div ref={rootRef} className="relative mb-4">
      {/* Trigger row — the panel opens beneath it; active filters stay visible while collapsed */}
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          className={`btn-outline ${open ? 'border-primary text-primary' : ''}`}
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
        >
          <Filter className="h-4 w-4" />
          {t('actions.filters')}
          {activeChips.length > 0 && (
            <span className="badge bg-primary text-white">{activeChips.length}</span>
          )}
          <ChevronDown className={`h-4 w-4 transition-transform ${open ? 'rotate-180' : ''}`} />
        </button>

        {activeChips.map(([key, value]) => (
          <span key={key} className="badge bg-primary-light text-primary">
            {key === 'country_code' ? countryLabel(String(value)) : String(value)}
            <button
              onClick={() => removeFilter(key)}
              className="hover:text-primary-hover"
              aria-label={t('actions.removeFilter')}
            >
              <X className="h-3 w-3" />
            </button>
          </span>
        ))}
        {activeChips.length > 0 && (
          <button
            type="button"
            className="text-xs text-text-muted underline-offset-2 hover:underline"
            onClick={reset}
          >
            {t('actions.reset')}
          </button>
        )}
      </div>

      {/* Dropdown panel */}
      {open && (
        <div className="card absolute inset-x-0 top-full z-30 mt-2 space-y-3 p-4 shadow-lg">
          <div className="flex flex-wrap items-end gap-2">
            <div className="flex flex-wrap gap-1.5">
              {QUICK_PERIODS.map((p) => (
                <button
                  key={p.key}
                  className="btn-outline px-2.5 py-1 text-xs"
                  onClick={() => setDraft(computePeriod(p))}
                >
                  {p.label}
                </button>
              ))}
            </div>
            <div className="flex flex-col">
              <label className="mb-1 text-[11px] text-text-muted">{t('common.from')}</label>
              <input type="date" className="input py-1.5" value={draft.date_from ?? ''} onChange={(e) => setDraft({ date_from: e.target.value })} />
            </div>
            <div className="flex flex-col">
              <label className="mb-1 text-[11px] text-text-muted">{t('common.to')}</label>
              <input type="date" className="input py-1.5" value={draft.date_to ?? ''} onChange={(e) => setDraft({ date_to: e.target.value })} />
            </div>
          </div>

          <div className="flex flex-wrap items-end gap-2">
            <Select label={t('domain:fields.order_status')} value={draft.order_status} onChange={(v) => setDraft({ order_status: v })}
              options={STATUSES.map((s) => ({ value: s, label: t(`domain:status.${s}`) }))} />
            <Select label={t('domain:fields.vendor_name')} value={draft.vendor_name} onChange={(v) => setDraft({ vendor_name: v })}
              options={(vendors ?? []).map((v) => ({ value: v.vendor_name, label: v.vendor_name }))} />
            <Select label={t('domain:fields.brand_name')} value={draft.brand_name} onChange={(v) => setDraft({ brand_name: v })}
              options={(brands ?? []).map((b) => ({ value: b, label: b }))} />
            <Select label={t('nav.imports')} value={draft.import_id ? String(draft.import_id) : undefined} onChange={(v) => setDraft({ import_id: v ? Number(v) : undefined })}
              options={(imports?.items ?? []).map((i) => ({ value: String(i.id), label: i.original_filename }))} />
            <Select label={t('domain:fields.payment_brand')} value={draft.payment_brand} onChange={(v) => setDraft({ payment_brand: v })}
              options={['Mada', 'Visa', 'Mastercard', 'Apple Pay', 'STC Pay', 'urpay'].map((b) => ({ value: b, label: b }))} />
            <Select label={t('pages:countries.country')} value={draft.country_code} onChange={(v) => setDraft({ country_code: v })}
              options={(countries ?? []).map((c) => ({ value: c.country_code, label: `${c.flag} ${isAr ? c.country_ar : c.country_en}` }))} />

            <label className="flex items-center gap-2 text-xs text-text-muted">
              <input
                type="checkbox"
                checked={draft.sales_status_scope === 'all'}
                onChange={(e) => setDraft({ sales_status_scope: e.target.checked ? 'all' : 'completed_only' })}
              />
              {t('dashboard:revenueRule.all')}
            </label>

            <div className="ms-auto flex gap-2">
              <button className="btn-outline" onClick={reset}>
                <RotateCcw className="h-4 w-4" />
                {t('actions.reset')}
              </button>
              <button className="btn-primary" onClick={applyAndClose}>
                <Filter className="h-4 w-4" />
                {t('actions.apply')}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function Select({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value?: string;
  onChange: (v: string | undefined) => void;
  options: { value: string; label: string }[];
}) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col">
      <label className="mb-1 text-[11px] text-text-muted">{label}</label>
      <select className="input py-1.5" value={value ?? ''} onChange={(e) => onChange(e.target.value || undefined)}>
        <option value="">{t('common.all')}</option>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </div>
  );
}
