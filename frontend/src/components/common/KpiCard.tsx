import { ArrowDownRight, ArrowUpRight, ChevronLeft, Minus } from 'lucide-react';
import { useEffect, useLayoutEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { cn } from '@/lib/utils';
import type { GrowthMetric } from '@/types';

export type Accent = 'primary' | 'success' | 'warning' | 'danger' | 'info' | 'cyan';

// Per-accent static class strings (Tailwind can't build these dynamically). The
// icon sits in a soft, semantically-coloured rounded tile; borders warm to the
// accent on hover for a calm, premium feel — no gradients or glows.
const ACCENTS: Record<Accent, { chip: string; border: string }> = {
  primary: { chip: 'bg-primary-light text-primary', border: 'hover:border-primary/40' },
  success: { chip: 'bg-success/10 text-success', border: 'hover:border-success/40' },
  warning: { chip: 'bg-warning/10 text-warning', border: 'hover:border-warning/40' },
  danger: { chip: 'bg-danger/10 text-danger', border: 'hover:border-danger/40' },
  info: { chip: 'bg-info/10 text-info', border: 'hover:border-info/40' },
  cyan: { chip: 'bg-cyan-500/10 text-cyan-600 dark:text-cyan-400', border: 'hover:border-cyan-500/40' },
};

// Small coloured pill for a real previous-period comparison. Green up / red down /
// neutral grey for an exact zero. Callers pass a real growth_pct — never a
// placeholder — so a null pct (no prior baseline) renders "جديد" instead.
export function GrowthPill({ pct }: { pct: number }) {
  const up = pct > 0;
  const down = pct < 0;
  const Arrow = up ? ArrowUpRight : down ? ArrowDownRight : Minus;
  return (
    <span
      dir="ltr"
      className={cn(
        'inline-flex items-center gap-0.5 rounded-md px-1.5 py-0.5 text-xs font-bold tabular-nums',
        up ? 'bg-success/10 text-success' : down ? 'bg-danger/10 text-danger' : 'bg-text-muted/10 text-text-muted',
      )}
    >
      <Arrow className="h-3 w-3" aria-hidden />
      {`${up ? '+' : ''}${pct.toFixed(1)}%`}
    </span>
  );
}

export function KpiCard({
  label,
  value,
  hint,
  growth,
  accent = 'primary',
  icon,
  onClick,
}: {
  label: string;
  value: string;
  hint?: string;
  growth?: GrowthMetric | null;
  accent?: Accent;
  icon?: React.ReactNode;
  onClick?: () => void;
}) {
  const { t } = useTranslation();
  const a = ACCENTS[accent];
  const clickable = Boolean(onClick);
  const pct = growth?.growth_pct ?? null;

  return (
    <div
      className={cn(
        'card group flex h-full flex-col gap-4 p-5 transition-all duration-200',
        'hover:-translate-y-0.5 hover:shadow-card-hover',
        a.border,
        clickable && 'cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40',
      )}
      onClick={onClick}
      role={clickable ? 'button' : undefined}
      tabIndex={clickable ? 0 : undefined}
      aria-label={clickable ? `${label} — ${t('actions.openDetails')}` : undefined}
      title={clickable ? t('actions.openDetails') : undefined}
      onKeyDown={
        clickable
          ? (e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                onClick?.();
              }
            }
          : undefined
      }
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-[13px] font-medium text-text-muted">{label}</p>
          <p className="mt-2 text-2xl font-extrabold leading-tight tracking-tight text-text-main">
            <AnimatedValue value={value} />
          </p>
        </div>
        {icon && (
          <span
            aria-hidden
            className={cn(
              'flex h-11 w-11 shrink-0 items-center justify-center rounded-xl transition-transform duration-200 ease-out group-hover:scale-105',
              a.chip,
            )}
          >
            {icon}
          </span>
        )}
      </div>

      {/* Footer: a real comparison indicator when we have one, else a quiet
          "open details" affordance — so clickable cards keep a consistent height.
          Rendered only when there is something to show, keeping plain metric cards
          (used on other pages) compact. */}
      {(growth || hint || clickable) && (
        <div className="mt-auto flex items-center gap-2 text-xs">
          {growth ? (
            pct !== null ? (
              <>
                <GrowthPill pct={pct} />
                <span className="text-text-muted">{t('dashboard:overview.vsPrevious')}</span>
              </>
            ) : (
              <span className="inline-flex items-center rounded-md bg-text-muted/10 px-1.5 py-0.5 font-semibold text-text-muted">
                {t('states.new')}
              </span>
            )
          ) : hint ? (
            <span className="text-text-muted">{hint}</span>
          ) : (
            <span className="inline-flex items-center gap-0.5 text-text-muted transition-colors group-hover:text-primary">
              {t('actions.openDetails')}
              <ChevronLeft className="h-3 w-3 transition-transform duration-200 group-hover:-translate-x-0.5" />
            </span>
          )}
        </div>
      )}
    </div>
  );
}

// --------------------------------------------------------------------------- //
// Count-up animation
//
// KPI values arrive pre-formatted (e.g. "٨٤٤,٤٧٠ ⃁", "100.0%"). We parse the
// numeric run, keep any prefix/suffix, and re-render intermediate frames with the
// SAME Intl locale (ar-SA for Arabic-Indic digits, en-US for Latin) so the final
// frame matches the original string exactly. Honours prefers-reduced-motion.
// --------------------------------------------------------------------------- //
const AR_DIGITS = /[٠-٩]/;

type Parsed = { target: number; decimals: number; locale: string; prefix: string; suffix: string };

function parseValue(value: string): Parsed | null {
  const m = value.match(/[-−]?[\d٠-٩][\d٠-٩.,٫٬،]*/);
  if (!m || m.index === undefined) return null;

  const run = m[0];
  const isArabic = AR_DIGITS.test(run);
  const latin = run
    .replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660))
    .replace(/٫/g, '.') // Arabic decimal separator
    .replace(/[٬،,\s]/g, '') // group separators + spaces
    .replace(/−/g, '-'); // minus sign

  const target = parseFloat(latin);
  if (!Number.isFinite(target)) return null;

  const dot = latin.indexOf('.');
  return {
    target,
    decimals: dot === -1 ? 0 : latin.length - dot - 1,
    locale: isArabic ? 'ar-SA' : 'en-US',
    prefix: value.slice(0, m.index),
    suffix: value.slice(m.index + run.length),
  };
}

function AnimatedValue({ value }: { value: string }) {
  const parsed = useMemo(() => parseValue(value), [value]);
  const [display, setDisplay] = useState(value);

  // Track reduced-motion preference reactively.
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    setReduced(mq.matches);
    const onChange = () => setReduced(mq.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  useLayoutEffect(() => {
    if (!parsed || reduced) {
      setDisplay(value);
      return;
    }
    const { target, decimals, locale, prefix, suffix } = parsed;
    const fmt = new Intl.NumberFormat(locale, {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
    const render = (n: number) => `${prefix}${fmt.format(n)}${suffix}`;

    // Paint the starting frame before the browser draws, to avoid a flash of the
    // final value.
    setDisplay(render(0));

    const duration = 900;
    const easeOut = (p: number) => 1 - Math.pow(1 - p, 3);
    let raf = 0;
    let startTs = 0;
    const step = (ts: number) => {
      if (!startTs) startTs = ts;
      const p = Math.min(1, (ts - startTs) / duration);
      if (p < 1) {
        setDisplay(render(target * easeOut(p)));
        raf = requestAnimationFrame(step);
      } else {
        setDisplay(value); // snap to the exact original string
      }
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [value, parsed, reduced]);

  return <span className="tabular-nums">{display}</span>;
}
