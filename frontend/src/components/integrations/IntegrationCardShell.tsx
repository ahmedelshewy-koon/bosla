import { Trash2 } from 'lucide-react';

import { cn } from '@/lib/utils';

/** Shared visual shell for an integration card — icon, name/description,
 * category, status badge, safe identity/timestamp rows, and an actions slot.
 * Kept presentational so GA4 (implemented) and "coming soon" providers can
 * share one look without either owning the other's behavior. */
export function IntegrationCardShell({
  icon,
  name,
  description,
  category,
  statusLabel,
  statusClassName,
  rows,
  footer,
  children,
  onDelete,
  deleteLabel,
}: {
  icon: React.ReactNode;
  name: string;
  description: string;
  category: string;
  statusLabel: string;
  statusClassName: string;
  rows?: { label: string; value: string }[];
  footer?: React.ReactNode;
  children?: React.ReactNode;
  onDelete?: () => void;
  deleteLabel?: string;
}) {
  return (
    <div className="card flex h-full flex-col gap-4 p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span
            aria-hidden
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-primary-light text-primary"
          >
            {icon}
          </span>
          <div className="min-w-0">
            <h3 className="text-base font-bold text-text-main">{name}</h3>
            <p className="text-xs text-text-muted">{category}</p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {onDelete && (
            <button
              type="button"
              aria-label={deleteLabel}
              title={deleteLabel}
              onClick={onDelete}
              className="flex h-7 w-7 items-center justify-center rounded-lg text-text-muted transition-colors hover:bg-danger/10 hover:text-danger"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
          <span className={cn('badge shrink-0', statusClassName)}>{statusLabel}</span>
        </div>
      </div>

      <p className="text-sm text-text-muted">{description}</p>

      {rows && rows.length > 0 && (
        <dl className="space-y-1.5 border-t border-card-border pt-3 text-xs">
          {rows.map((r) => (
            <div key={r.label} className="flex items-center justify-between gap-2">
              <dt className="text-text-muted">{r.label}</dt>
              <dd className="truncate font-medium text-text-main" dir="auto">
                {r.value}
              </dd>
            </div>
          ))}
        </dl>
      )}

      {children}

      {footer && <div className="mt-auto flex flex-wrap items-center gap-2 border-t border-card-border pt-3">{footer}</div>}
    </div>
  );
}
