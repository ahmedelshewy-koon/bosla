import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BarChart3, CheckCircle2 } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router-dom';

import { extractError } from '@/api/client';
import { integrationsApi } from '@/api/endpoints';
import { toast } from '@/components/common/Toast';
import { IntegrationCardShell } from '@/components/integrations/IntegrationCardShell';
import { cn, formatDate } from '@/lib/utils';
import type { Ga4Property, Ga4Status } from '@/types';

const STATUS_STYLES: Record<string, string> = {
  connected: 'bg-success/10 text-success',
  not_connected: 'bg-zinc-400/15 text-zinc-500',
  needs_setup: 'bg-warning/10 text-warning',
  needs_property_selection: 'bg-warning/10 text-warning',
};

export function Ga4Card({ status, isAdmin }: { status: Ga4Status; isAdmin: boolean }) {
  const { t } = useTranslation(['pages', 'domain', 'common']);
  const qc = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const [selected, setSelected] = useState<{ account_id: string; property_id: string } | null>(null);
  const [changingProperty, setChangingProperty] = useState(false);

  const invalidate = () => qc.invalidateQueries({ queryKey: ['ga4-status'] });

  // Handle the ?ga4=connected|error&reason=... query string left behind by
  // the backend's OAuth callback redirect — toast once, then strip the URL.
  useEffect(() => {
    const ga4Param = searchParams.get('ga4');
    if (!ga4Param) return;
    if (ga4Param === 'connected') {
      toast.success(t('pages:integrations.ga4.connectedSuccess'));
    } else if (ga4Param === 'error') {
      const reason = searchParams.get('reason');
      toast.error(
        t(`domain:ga4Errors.${reason}`, { defaultValue: t('pages:integrations.ga4.connectError') }),
      );
    }
    void invalidate();
    const next = new URLSearchParams(searchParams);
    next.delete('ga4');
    next.delete('reason');
    setSearchParams(next, { replace: true });
    // Runs once on mount only — intentionally not re-triggered afterwards.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const connect = useMutation({
    mutationFn: () => integrationsApi.startGa4Oauth(),
    onSuccess: (data) => {
      window.location.href = data.authorize_url;
    },
    onError: (err) => toast.error(extractError(err)),
  });

  const propertiesQuery = useQuery({
    queryKey: ['ga4-properties'],
    queryFn: () => integrationsApi.ga4Properties(),
    enabled: isAdmin && (status.status === 'needs_property_selection' || changingProperty),
  });

  const selectProperty = useMutation({
    mutationFn: () => {
      if (!selected) return Promise.reject(new Error('no property selected'));
      return integrationsApi.selectGa4Property(selected);
    },
    onSuccess: () => {
      toast.success(t('pages:integrations.ga4.propertySelectedSuccess'));
      setChangingProperty(false);
      void invalidate();
    },
    onError: (err) => toast.error(extractError(err)),
  });

  const test = useMutation({
    mutationFn: () => integrationsApi.testGa4(),
    onSuccess: (data) => {
      if (data.ok) toast.success(t('pages:integrations.ga4.testMessages.connection_ok'));
      else toast.error(t('pages:integrations.ga4.testMessages.connection_failed'));
      void invalidate();
    },
    onError: (err) => toast.error(extractError(err)),
  });

  const disconnect = useMutation({
    mutationFn: () => integrationsApi.disconnectGa4(),
    onSuccess: () => {
      toast.success(t('pages:integrations.ga4.disconnectedSuccess'));
      setSelected(null);
      void invalidate();
    },
    onError: (err) => toast.error(extractError(err)),
  });

  const connected = status.status === 'connected';
  const needsProperty = status.status === 'needs_property_selection';
  const needsReconnect = status.status === 'needs_setup';

  const rows = connected
    ? [
        { label: t('pages:integrations.ga4.googleAccount'), value: status.google_account_email ?? t('common:states.notAvailable') },
        { label: t('pages:integrations.ga4.siteDomain'), value: status.site_domain ?? t('common:states.notAvailable') },
        { label: t('pages:integrations.ga4.propertyName'), value: status.ga4_property_name ?? t('common:states.notAvailable') },
        { label: t('pages:integrations.ga4.propertyId'), value: status.ga4_property_id ?? t('common:states.notAvailable') },
        {
          label: t('pages:integrations.lastTested'),
          value: status.last_tested_at ? formatDate(status.last_tested_at, true) : t('common:states.notAvailable'),
        },
        {
          label: t('pages:integrations.ga4.lastSync'),
          value: status.last_sync_at ? formatDate(status.last_sync_at, true) : t('common:states.notAvailable'),
        },
        ...(status.last_error
          ? [{ label: t('pages:integrations.lastError'), value: t(`domain:ga4Errors.${status.last_error}`, { defaultValue: status.last_error }) }]
          : []),
      ]
    : [];

  const hasConnection = status.status !== 'not_connected';

  return (
    <IntegrationCardShell
      icon={<BarChart3 className="h-5 w-5" />}
      name={t('pages:integrations.providers.ga4.name')}
      description={t('pages:integrations.providers.ga4.description')}
      category={t('pages:integrations.categories.analytics')}
      statusLabel={t(`domain:integrationStatus.${status.status}`)}
      statusClassName={STATUS_STYLES[status.status] ?? STATUS_STYLES.not_connected}
      rows={rows}
      onDelete={isAdmin && hasConnection && !disconnect.isPending ? () => {
        if (window.confirm(t('pages:integrations.ga4.disconnectConfirm'))) {
          disconnect.mutate();
        }
      } : undefined}
      deleteLabel={t('pages:integrations.actions.disconnect')}
      footer={
        isAdmin ? (
          <>
            {!connected && !needsProperty && (
              <button className="btn-primary text-xs" disabled={connect.isPending} onClick={() => connect.mutate()}>
                {connect.isPending
                  ? t('common:states.loading')
                  : needsReconnect
                    ? t('pages:integrations.ga4.reconnect')
                    : t('pages:integrations.ga4.connect')}
              </button>
            )}
            {connected && (
              <>
                <button className="btn-outline text-xs" disabled={connect.isPending} onClick={() => connect.mutate()}>
                  {t('pages:integrations.ga4.reconnect')}
                </button>
                <button className="btn-outline text-xs" onClick={() => setChangingProperty(true)}>
                  {t('pages:integrations.ga4.changeProperty')}
                </button>
                <button className="btn-outline text-xs" disabled={test.isPending} onClick={() => test.mutate()}>
                  {test.isPending ? t('common:states.loading') : t('pages:integrations.actions.test')}
                </button>
              </>
            )}
          </>
        ) : (
          <p className="text-xs text-text-muted">{t('pages:integrations.viewOnlyHint')}</p>
        )
      }
    >
      {(needsProperty || changingProperty) && isAdmin && (
        <div className="space-y-3">
          <p className="rounded-lg bg-primary-light/40 px-3 py-2 text-[11px] text-text-muted">
            {t('pages:integrations.ga4.selectPropertyHint')}
          </p>
          {propertiesQuery.isLoading && <p className="text-xs text-text-muted">{t('common:states.loading')}</p>}
          {propertiesQuery.isError && (
            <p className="text-xs text-danger">{extractError(propertiesQuery.error)}</p>
          )}
          {propertiesQuery.data && propertiesQuery.data.length === 0 && (
            <p className="text-xs text-text-muted">{t('pages:integrations.ga4.noProperties')}</p>
          )}
          {propertiesQuery.data && propertiesQuery.data.length > 0 && (
            <div className="max-h-48 space-y-1.5 overflow-y-auto">
              {propertiesQuery.data.map((p: Ga4Property) => {
                const isSelected = selected?.property_id === p.property_id && selected?.account_id === p.account_id;
                return (
                  <button
                    key={`${p.account_id}:${p.property_id}`}
                    type="button"
                    onClick={() => setSelected({ account_id: p.account_id, property_id: p.property_id })}
                    className={cn(
                      'flex w-full items-center justify-between gap-2 rounded-lg border px-3 py-2 text-start text-xs transition-colors',
                      isSelected ? 'border-primary bg-primary-light/50' : 'border-card-border hover:bg-primary-light/20',
                    )}
                  >
                    <span className="min-w-0">
                      <span className="block truncate font-medium text-text-main">
                        {p.property_name} — {p.account_name}
                      </span>
                      <span className="block truncate text-text-muted" dir="ltr">
                        {p.site_domain ?? t('common:states.notAvailable')}
                      </span>
                    </span>
                    {p.suggested && (
                      <span className="flex shrink-0 items-center gap-1 text-success">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        {t('pages:integrations.ga4.suggested')}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          )}
          <button
            className="btn-primary text-xs"
            disabled={!selected || selectProperty.isPending}
            onClick={() => selectProperty.mutate()}
          >
            {selectProperty.isPending ? t('common:states.loading') : t('pages:integrations.ga4.confirmProperty')}
          </button>
        </div>
      )}
    </IntegrationCardShell>
  );
}
