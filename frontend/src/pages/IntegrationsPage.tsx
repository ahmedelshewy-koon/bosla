import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Braces,
  CreditCard,
  FileSpreadsheet,
  Globe2,
  Link2,
  MessageCircle,
  MessagesSquare,
  Plus,
  Search,
  Send,
  ShoppingBag,
  SlidersHorizontal,
  Store,
  Webhook,
  Zap,
  type LucideIcon,
} from 'lucide-react';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { extractError } from '@/api/client';
import { integrationsApi } from '@/api/endpoints';
import { ErrorState } from '@/components/common/States';
import { toast } from '@/components/common/Toast';
import { CustomIntegrationCard } from '@/components/integrations/CustomIntegrationCard';
import { CustomIntegrationModal } from '@/components/integrations/CustomIntegrationModal';
import { Ga4Card } from '@/components/integrations/Ga4Card';
import { IntegrationCatalogCard } from '@/components/integrations/IntegrationCatalogCard';
import { cn } from '@/lib/utils';
import { useAuthStore } from '@/stores/auth';
import { useSelectedTenant } from '@/stores/tenantContext';
import type { CustomIntegrationPayload, IntegrationRow } from '@/types';

const CATEGORIES = [
  'all',
  'ecommerce',
  'analytics',
  'marketing',
  'messaging',
  'payments',
  'productivity',
  'developer',
] as const;

const PROVIDERS: Record<string, {
  icon: LucideIcon;
  accent: string;
  base_url?: string;
  auth_type?: CustomIntegrationPayload['auth_type'];
  auth_header?: string;
}> = {
  google_search_console: {
    icon: Search,
    accent: 'bg-blue-500/10 text-blue-600',
    base_url: 'https://searchconsole.googleapis.com/webmasters/v3',
    auth_type: 'bearer',
  },
  whatsapp: {
    icon: MessageCircle,
    accent: 'bg-emerald-500/10 text-emerald-600',
    base_url: 'https://graph.facebook.com',
    auth_type: 'bearer',
  },
  shopify: {
    icon: ShoppingBag,
    accent: 'bg-green-500/10 text-green-600',
    auth_type: 'api_key',
    auth_header: 'X-Shopify-Access-Token',
  },
  woocommerce: {
    icon: Store,
    accent: 'bg-violet-500/10 text-violet-600',
    auth_type: 'api_key',
  },
  salla: {
    icon: ShoppingBag,
    accent: 'bg-cyan-500/10 text-cyan-600',
    base_url: 'https://api.salla.dev/admin/v2',
    auth_type: 'bearer',
  },
  zid: {
    icon: Store,
    accent: 'bg-indigo-500/10 text-indigo-600',
    base_url: 'https://api.zid.sa/v1',
    auth_type: 'bearer',
  },
  stripe: {
    icon: CreditCard,
    accent: 'bg-indigo-500/10 text-indigo-600',
    base_url: 'https://api.stripe.com/v1',
    auth_type: 'bearer',
  },
  slack: {
    icon: MessagesSquare,
    accent: 'bg-fuchsia-500/10 text-fuchsia-600',
    base_url: 'https://slack.com/api',
    auth_type: 'bearer',
  },
  google_sheets: {
    icon: FileSpreadsheet,
    accent: 'bg-emerald-500/10 text-emerald-600',
    base_url: 'https://sheets.googleapis.com/v4',
    auth_type: 'bearer',
  },
  meta_ads: {
    icon: Globe2,
    accent: 'bg-blue-500/10 text-blue-600',
    base_url: 'https://graph.facebook.com',
    auth_type: 'bearer',
  },
  tiktok_ads: {
    icon: Send,
    accent: 'bg-zinc-500/10 text-zinc-700 dark:text-zinc-200',
    base_url: 'https://business-api.tiktok.com/open_api',
    auth_type: 'bearer',
  },
  webhook: {
    icon: Webhook,
    accent: 'bg-amber-500/10 text-amber-600',
    auth_type: 'none',
  },
};

export default function IntegrationsPage() {
  const { t } = useTranslation(['pages', 'common']);
  const queryClient = useQueryClient();
  const user = useAuthStore((state) => state.user);
  const selection = useSelectedTenant(user);
  const organization = user?.organizations?.find((o) => o.id === selection?.organizationId);
  const store = organization?.stores?.find((s) => s.id === selection?.storeId);
  const externalConnectorsEnabled = import.meta.env.VITE_EXTERNAL_CONNECTORS_ENABLED === 'true';
  const isAdmin = (
    user?.role === 'admin' || organization?.membership_role === 'admin' || store?.access_role === 'admin'
  ) && externalConnectorsEnabled;
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState<(typeof CATEGORIES)[number]>('all');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<IntegrationRow | null>(null);
  const [preset, setPreset] = useState<IntegrationRow | null>(null);

  const query = useQuery({ queryKey: ['integrations'], queryFn: () => integrationsApi.list() });
  const ga4Query = useQuery({ queryKey: ['ga4-status'], queryFn: () => integrationsApi.ga4Status() });
  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['integrations'] });

  const save = useMutation({
    mutationFn: (payload: CustomIntegrationPayload) => {
      if (!editing) return integrationsApi.createCustom(payload);
      const { preset: _preset, ...update } = payload;
      return integrationsApi.updateCustom(editing.provider, update);
    },
    onSuccess: () => {
      toast.success(t(editing
        ? 'pages:integrations.custom.updated'
        : 'pages:integrations.custom.created'));
      setModalOpen(false);
      setEditing(null);
      setPreset(null);
      void invalidate();
    },
    onError: (error) => toast.error(extractError(error)),
  });

  const remove = useMutation({
    mutationFn: (provider: string) => integrationsApi.deleteCustom(provider),
    onSuccess: () => {
      toast.success(t('pages:integrations.custom.deleted'));
      void invalidate();
    },
    onError: (error) => toast.error(extractError(error)),
  });

  const rows = useMemo(() => query.data ?? [], [query.data]);
  const customRows = rows.filter((row) => row.custom);
  const customByPreset = useMemo(
    () => new Map(customRows.filter((row) => row.preset).map((row) => [row.preset as string, row])),
    [customRows],
  );
  const catalogRows = useMemo(() => {
    const needle = search.trim().toLocaleLowerCase();
    return rows
      .filter((row) => !row.custom && row.provider !== 'ga4')
      .filter((row) => category === 'all' || row.category === category)
      .filter((row) => {
        if (!needle) return true;
        const name = t(`pages:integrations.providers.${row.provider}.name`, {
          defaultValue: row.display_name,
        });
        const description = t(`pages:integrations.providers.${row.provider}.description`, {
          defaultValue: '',
        });
        return `${name} ${description}`.toLocaleLowerCase().includes(needle);
      });
  }, [category, rows, search, t]);

  const openBlank = () => {
    setEditing(null);
    setPreset(null);
    setModalOpen(true);
  };

  const openPreset = (row: IntegrationRow) => {
    const defaults = PROVIDERS[row.provider] ?? { icon: Braces, accent: 'bg-primary-light text-primary' };
    setEditing(null);
    setPreset({
      ...row,
      base_url: defaults.base_url ?? '',
      auth_type: defaults.auth_type ?? 'none',
      auth_header: defaults.auth_header ?? null,
      description: t(`pages:integrations.providers.${row.provider}.description`, {
        defaultValue: '',
      }),
    });
    setModalOpen(true);
  };

  return (
    <div className="space-y-6">
      <section className="relative overflow-hidden rounded-3xl border border-primary/10 bg-gradient-to-l from-primary/10 via-card to-card p-6 shadow-card">
        <div className="pointer-events-none absolute -left-16 -top-20 h-56 w-56 rounded-full bg-primary/10 blur-3xl" />
        <div className="relative flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-2xl">
            <span className="mb-3 inline-flex items-center gap-2 rounded-full bg-primary/10 px-3 py-1 text-xs font-semibold text-primary">
              <Zap className="h-3.5 w-3.5" />
              {t('pages:integrations.heroBadge')}
            </span>
            <h2 className="text-2xl font-extrabold text-text-main">
              {t('pages:integrations.title')}
            </h2>
            <p className="mt-2 text-sm leading-6 text-text-muted">
              {t('pages:integrations.subtitle')}
            </p>
          </div>
          {isAdmin && (
            <button type="button" className="btn-primary shrink-0" onClick={openBlank}>
              <Plus className="h-4 w-4" />
              {t('pages:integrations.addCustom')}
            </button>
          )}
        </div>

        <div className="relative mt-6 grid grid-cols-2 gap-3 sm:grid-cols-3">
          <Stat value={String(customRows.length + (ga4Query.data?.enabled ? 1 : 0))} label={t('pages:integrations.stats.connected')} />
          <Stat value={String(rows.filter((row) => !row.custom).length)} label={t('pages:integrations.stats.available')} />
          <Stat value={String(customRows.length)} label={t('pages:integrations.stats.custom')} className="col-span-2 sm:col-span-1" />
        </div>
      </section>

      {!externalConnectorsEnabled && (
        <div className="rounded-2xl border border-warning/30 bg-warning/10 p-4 text-sm text-text-main">
          <strong>{t('pages:integrations.comingSoonHint')}</strong>
        </div>
      )}

      {(query.isLoading || ga4Query.isLoading) && (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, index) => (
            <div key={index} className="skeleton h-52" />
          ))}
        </div>
      )}

      {(query.isError || ga4Query.isError) && (
        <ErrorState
          onRetry={() => {
            void query.refetch();
            void ga4Query.refetch();
          }}
        />
      )}

      {query.data && ga4Query.data && (
        <>
          <section className="space-y-3">
            <SectionHeading
              icon={Link2}
              title={t('pages:integrations.connectedTitle')}
              subtitle={t('pages:integrations.connectedSubtitle')}
            />
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              <Ga4Card status={ga4Query.data} isAdmin={isAdmin} />
              {customRows.map((row) => (
                <CustomIntegrationCard
                  key={row.provider}
                  row={row}
                  isAdmin={isAdmin}
                  deleting={remove.isPending && remove.variables === row.provider}
                  onEdit={() => {
                    setEditing(row);
                    setPreset(null);
                    setModalOpen(true);
                  }}
                  onDelete={() => {
                    if (window.confirm(t('pages:integrations.custom.deleteConfirm', { name: row.display_name }))) {
                      remove.mutate(row.provider);
                    }
                  }}
                />
              ))}
            </div>
          </section>

          <section className="space-y-4">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
              <SectionHeading
                icon={SlidersHorizontal}
                title={t('pages:integrations.catalogTitle')}
                subtitle={t('pages:integrations.catalogSubtitle')}
              />
              {isAdmin && (
                <button type="button" className="btn-secondary shrink-0" onClick={openBlank}>
                  <Plus className="h-4 w-4" />
                  {t('pages:integrations.addCustom')}
                </button>
              )}
              <div className="relative w-full lg:w-72">
                <Search className="absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted" />
                <input
                  className="input ps-9"
                  placeholder={t('pages:integrations.searchPlaceholder')}
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                />
              </div>
            </div>

            <div className="flex gap-2 overflow-x-auto pb-1">
              {CATEGORIES.map((item) => (
                <button
                  key={item}
                  type="button"
                  className={cn(
                    'shrink-0 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors',
                    category === item
                      ? 'border-primary bg-primary text-white'
                      : 'border-card-border bg-card text-text-muted hover:border-primary/40 hover:text-primary',
                  )}
                  onClick={() => setCategory(item)}
                >
                  {item === 'all'
                    ? t('pages:integrations.allCategories')
                    : t(`pages:integrations.categories.${item}`)}
                </button>
              ))}
            </div>

            {catalogRows.length > 0 ? (
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
                {catalogRows.map((row) => {
                  const meta = PROVIDERS[row.provider] ?? {
                    icon: Braces,
                    accent: 'bg-primary-light text-primary',
                  };
                  const connectedRow = customByPreset.get(row.provider) ?? null;
                  return (
                    <IntegrationCatalogCard
                      key={row.provider}
                      row={row}
                      icon={meta.icon}
                      accent={meta.accent}
                      isAdmin={isAdmin}
                      connectedRow={connectedRow}
                      deleting={Boolean(connectedRow) && remove.isPending && remove.variables === connectedRow?.provider}
                      onConfigure={() => openPreset(row)}
                      onEdit={() => {
                        if (!connectedRow) return;
                        setEditing(connectedRow);
                        setPreset(null);
                        setModalOpen(true);
                      }}
                      onDelete={() => {
                        if (!connectedRow) return;
                        if (window.confirm(t('pages:integrations.custom.deleteConfirm', { name: connectedRow.display_name }))) {
                          remove.mutate(connectedRow.provider);
                        }
                      }}
                    />
                  );
                })}
              </div>
            ) : (
              <div className="card py-12 text-center text-sm text-text-muted">
                {t('pages:integrations.noResults')}
              </div>
            )}
          </section>
        </>
      )}

      <CustomIntegrationModal
        open={modalOpen}
        integration={editing}
        preset={preset}
        saving={save.isPending}
        onClose={() => {
          setModalOpen(false);
          setEditing(null);
          setPreset(null);
        }}
        onSave={(payload) => save.mutate(payload)}
      />
    </div>
  );
}

function Stat({ value, label, className }: { value: string; label: string; className?: string }) {
  return (
    <div className={cn('rounded-2xl border border-white/50 bg-white/60 px-4 py-3 backdrop-blur dark:border-white/10 dark:bg-white/5', className)}>
      <strong className="block text-xl font-extrabold text-primary">{value}</strong>
      <span className="text-xs text-text-muted">{label}</span>
    </div>
  );
}

function SectionHeading({
  icon: Icon,
  title,
  subtitle,
}: {
  icon: LucideIcon;
  title: string;
  subtitle: string;
}) {
  return (
    <div className="flex items-start gap-3">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-primary-light text-primary">
        <Icon className="h-4 w-4" />
      </span>
      <div>
        <h3 className="font-bold text-text-main">{title}</h3>
        <p className="mt-0.5 text-xs text-text-muted">{subtitle}</p>
      </div>
    </div>
  );
}
