import { useTranslation } from 'react-i18next';

import { cn } from '@/lib/utils';
import type { OrderStatus, Severity, SuggestionReasonType } from '@/types';

const STATUS_STYLES: Record<OrderStatus, string> = {
  COMPLETED: 'bg-success/10 text-success',
  PENDING: 'bg-warning/10 text-warning',
  PROCESSING: 'bg-warning/10 text-warning',
  FAILED: 'bg-danger/10 text-danger',
  CANCELLED: 'bg-danger/10 text-danger',
  REFUNDED: 'bg-info/10 text-info',
  UNKNOWN: 'bg-zinc-400/15 text-zinc-500',
};

export function StatusBadge({ status }: { status: OrderStatus | string }) {
  const { t } = useTranslation('domain');
  const key = (status as OrderStatus) in STATUS_STYLES ? (status as OrderStatus) : 'UNKNOWN';
  return (
    <span className={cn('badge', STATUS_STYLES[key])}>{t(`status.${status}`, { defaultValue: status })}</span>
  );
}

const SEVERITY_STYLES: Record<Severity, string> = {
  CRITICAL: 'bg-danger/10 text-danger',
  HIGH: 'bg-warning/15 text-warning',
  MEDIUM: 'bg-info/10 text-info',
  LOW: 'bg-zinc-400/15 text-zinc-500',
};

export function SeverityBadge({ severity }: { severity: Severity | string }) {
  const { t } = useTranslation('domain');
  const key = (severity as Severity) in SEVERITY_STYLES ? (severity as Severity) : 'LOW';
  return (
    <span className={cn('badge', SEVERITY_STYLES[key])}>{t(`severity.${severity}`, { defaultValue: severity })}</span>
  );
}

const REASON_STYLES: Record<SuggestionReasonType, string> = {
  declining_sales: 'bg-danger/10 text-danger',
  high_margin_low_volume: 'bg-info/10 text-info',
  top_seller_momentum: 'bg-success/10 text-success',
};

export function ReasonBadge({ type, title }: { type: SuggestionReasonType | string; title?: string }) {
  const { t } = useTranslation('domain');
  const key = (type as SuggestionReasonType) in REASON_STYLES ? (type as SuggestionReasonType) : 'high_margin_low_volume';
  return (
    <span className={cn('badge', REASON_STYLES[key])} title={title}>
      {t(`suggestionReason.${type}`, { defaultValue: type })}
    </span>
  );
}
