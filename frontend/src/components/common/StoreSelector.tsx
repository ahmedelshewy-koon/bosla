import { useQueryClient } from '@tanstack/react-query';
import { Store } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { useAuthStore } from '@/stores/auth';
import { useTenantContextStore } from '@/stores/tenantContext';

export function StoreSelector() {
  const { t } = useTranslation('common');
  const queryClient = useQueryClient();
  const user = useAuthStore((state) => state.user);
  const storedSelection = useTenantContextStore((state) =>
    user ? state.selectionsByUser[user.id] : undefined,
  );
  const select = useTenantContextStore((state) => state.select);
  const options = (user?.organizations ?? []).flatMap((organization) =>
    (organization.stores ?? [])
      .filter((store) => organization.is_active && store.is_active)
      .map((store) => ({
        value: `${organization.id}:${store.id}`,
        organizationId: organization.id,
        storeId: store.id,
        label: `${organization.name} · ${store.name}`,
      })),
  );
  const selection = storedSelection ?? (
    options[0]
      ? { organizationId: options[0].organizationId, storeId: options[0].storeId }
      : null
  );

  if (!user || options.length === 0) {
    return (
      <span className="hidden text-xs text-text-muted sm:inline">
        {t('storeSelector.empty')}
      </span>
    );
  }

  return (
    <label className="flex items-center gap-1.5 text-xs text-text-muted">
      <Store className="h-4 w-4" />
      <span className="sr-only">{t('storeSelector.label')}</span>
      <select
        aria-label={t('storeSelector.label')}
        className="input max-w-52 py-1.5 text-xs"
        value={selection ? `${selection.organizationId}:${selection.storeId}` : ''}
        onChange={async (event) => {
          const option = options.find((candidate) => candidate.value === event.target.value);
          if (!option) return;
          // Update the selection FIRST — the axios interceptor reads it
          // synchronously per-request, so any refetch triggered below must
          // see the new store, not the one being switched away from.
          select(user.id, {
            organizationId: option.organizationId,
            storeId: option.storeId,
          });
          await queryClient.cancelQueries();
          // resetQueries() both wipes cached data immediately (no stale
          // previous-store data stays readable — see store-selector.test.tsx)
          // AND refetches active queries, unlike clear() (which empties the
          // cache but triggers nothing) or invalidateQueries() alone (which
          // keeps showing the old data while refetching in the background).
          await queryClient.resetQueries();
        }}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>{option.label}</option>
        ))}
      </select>
    </label>
  );
}
