import { AlertTriangle, Inbox, RefreshCw, Upload } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';

export function PageSkeleton() {
  return (
    <div className="space-y-4 p-6">
      <div className="skeleton h-8 w-48" />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="skeleton h-28" />
        ))}
      </div>
      <div className="skeleton h-80" />
    </div>
  );
}

export function KpiSkeleton({ count = 8 }: { count?: number }) {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="skeleton h-[124px]" />
      ))}
    </div>
  );
}

export function TableSkeleton({ rows = 8 }: { rows?: number }) {
  return (
    <div className="space-y-2">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="skeleton h-12" />
      ))}
    </div>
  );
}

export function EmptyState({ message, icon }: { message?: string; icon?: React.ReactNode }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-card-border bg-card/50 py-16 text-center">
      <div className="text-text-muted">{icon ?? <Inbox className="h-10 w-10" />}</div>
      <p className="max-w-sm text-sm text-text-muted">{message ?? t('states.noFilterResults')}</p>
    </div>
  );
}

export function NoDataState() {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col items-center justify-center gap-4 rounded-2xl border border-dashed border-card-border bg-card py-20 text-center">
      <div className="rounded-full bg-primary-light p-4 text-primary">
        <Upload className="h-8 w-8" />
      </div>
      <p className="max-w-md text-base font-medium text-text-main">{t('states.noData')}</p>
      <Link to="/upload" className="btn-primary">
        {t('nav.upload')}
      </Link>
    </div>
  );
}

export function ErrorState({ onRetry, message }: { onRetry?: () => void; message?: string }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col items-center justify-center gap-4 rounded-2xl border border-danger/20 bg-danger/5 py-14 text-center">
      <AlertTriangle className="h-9 w-9 text-danger" />
      <p className="max-w-sm text-sm text-text-main">{message ?? t('states.networkError')}</p>
      {onRetry && (
        <button className="btn-outline" onClick={onRetry}>
          <RefreshCw className="h-4 w-4" />
          {t('actions.retry')}
        </button>
      )}
    </div>
  );
}
