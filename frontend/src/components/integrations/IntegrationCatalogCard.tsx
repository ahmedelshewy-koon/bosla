import { ArrowUpLeft, type LucideIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import type { IntegrationRow } from '@/types';

export function IntegrationCatalogCard({
  row,
  icon: Icon,
  accent,
  isAdmin,
  onConfigure,
}: {
  row: IntegrationRow;
  icon: LucideIcon;
  accent: string;
  isAdmin: boolean;
  onConfigure: () => void;
}) {
  const { t } = useTranslation(['pages']);
  const name = t(`pages:integrations.providers.${row.provider}.name`, {
    defaultValue: row.display_name,
  });
  const description = t(`pages:integrations.providers.${row.provider}.description`, {
    defaultValue: row.description ?? '',
  });

  return (
    <article className="card group flex min-h-48 flex-col p-4 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-lg">
      <div className="flex items-start justify-between gap-3">
        <span className={`flex h-11 w-11 items-center justify-center rounded-2xl ${accent}`}>
          <Icon className="h-5 w-5" />
        </span>
        <span className="badge bg-primary-light text-primary">
          {t(`pages:integrations.categories.${row.category}`)}
        </span>
      </div>
      <h3 className="mt-4 font-bold text-text-main">{name}</h3>
      <p className="mt-1 line-clamp-2 text-xs leading-5 text-text-muted">{description}</p>
      <div className="mt-auto pt-4">
        <button
          type="button"
          className="flex items-center gap-1 text-xs font-semibold text-primary transition-colors hover:text-primary-hover disabled:cursor-not-allowed disabled:opacity-50"
          disabled={!isAdmin}
          onClick={onConfigure}
        >
          {isAdmin
            ? t('pages:integrations.actions.configure')
            : t('pages:integrations.actions.adminOnly')}
          <ArrowUpLeft className="h-3.5 w-3.5" />
        </button>
      </div>
    </article>
  );
}
