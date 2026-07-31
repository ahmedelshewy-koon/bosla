import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link2, Plus, Zap, type LucideIcon } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { extractError } from '@/api/client';
import { integrationsApi } from '@/api/endpoints';
import { ErrorState } from '@/components/common/States';
import { toast } from '@/components/common/Toast';
import { CustomIntegrationCard } from '@/components/integrations/CustomIntegrationCard';
import { CustomIntegrationModal } from '@/components/integrations/CustomIntegrationModal';
import { Ga4Card } from '@/components/integrations/Ga4Card';
import { cn } from '@/lib/utils';
import { useAuthStore } from '@/stores/auth';
import { useSelectedTenant } from '@/stores/tenantContext';
import type { CustomIntegrationPayload, IntegrationRow } from '@/types';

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
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<IntegrationRow | null>(null);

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

  const customRows = (query.data ?? []).filter((row) => row.custom);

  const openBlank = () => {
    setEditing(null);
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

        <div className="relative mt-6 grid grid-cols-2 gap-3">
          <Stat value={String(customRows.length + (ga4Query.data?.enabled ? 1 : 0))} label={t('pages:integrations.stats.connected')} />
          <Stat value={String(customRows.length)} label={t('pages:integrations.stats.custom')} />
        </div>
      </section>

      {!externalConnectorsEnabled && (
        <div className="rounded-2xl border border-warning/30 bg-warning/10 p-4 text-sm text-text-main">
          <strong>{t('pages:integrations.comingSoonHint')}</strong>
        </div>
      )}

      {(query.isLoading || ga4Query.isLoading) && (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 3 }).map((_, index) => (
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
      )}

      <CustomIntegrationModal
        open={modalOpen}
        integration={editing}
        preset={null}
        saving={save.isPending}
        onClose={() => {
          setModalOpen(false);
          setEditing(null);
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
