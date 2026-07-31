import { KeyRound, Link2, Pencil, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import type { IntegrationRow } from '@/types';

export function CustomIntegrationCard({
  row,
  isAdmin,
  deleting,
  onEdit,
  onDelete,
}: {
  row: IntegrationRow;
  isAdmin: boolean;
  deleting: boolean;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const { t } = useTranslation(['pages', 'common']);

  return (
    <article className="card flex h-full flex-col gap-4 p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-success/10 text-success">
            <Link2 className="h-5 w-5" />
          </span>
          <div className="min-w-0">
            <h3 className="truncate font-bold text-text-main">{row.display_name}</h3>
            <p className="text-xs text-text-muted">
              {t(`pages:integrations.categories.${row.category}`)}
            </p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {isAdmin && (
            <button
              type="button"
              aria-label={t('common:actions.delete')}
              title={t('common:actions.delete')}
              disabled={deleting}
              onClick={onDelete}
              className="flex h-7 w-7 items-center justify-center rounded-lg text-text-muted transition-colors hover:bg-danger/10 hover:text-danger disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
          <span className="badge bg-success/10 text-success">
            {t('pages:integrations.custom.configured')}
          </span>
        </div>
      </div>

      {row.description && <p className="text-sm text-text-muted">{row.description}</p>}

      <div className="space-y-2 rounded-xl bg-primary-light/30 p-3 text-xs">
        <div className="flex items-center gap-2">
          <Link2 className="h-3.5 w-3.5 shrink-0 text-primary" />
          <span className="truncate text-text-main" dir="ltr">{row.base_url}</span>
        </div>
        <div className="flex items-center gap-2 text-text-muted">
          <KeyRound className="h-3.5 w-3.5 shrink-0" />
          <span>{t(`pages:integrations.auth.${row.auth_type ?? 'none'}`)}</span>
          {row.has_secret && <span>••••••••</span>}
        </div>
      </div>

      {isAdmin && (
        <div className="mt-auto flex gap-2 border-t border-card-border pt-3">
          <button type="button" className="btn-outline px-3 py-1.5 text-xs" onClick={onEdit}>
            <Pencil className="h-3.5 w-3.5" />
            {t('common:actions.edit')}
          </button>
        </div>
      )}
    </article>
  );
}
