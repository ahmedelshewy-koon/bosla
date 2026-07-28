import { useQuery } from '@tanstack/react-query';
import { MessageCircle, Search } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { integrationsApi } from '@/api/endpoints';
import { ComingSoonCard } from '@/components/integrations/ComingSoonCard';
import { Ga4Card } from '@/components/integrations/Ga4Card';
import { ErrorState } from '@/components/common/States';
import { useAuthStore } from '@/stores/auth';

export default function IntegrationsPage() {
  const { t } = useTranslation(['pages']);
  const role = useAuthStore((s) => s.user?.role);
  const isAdmin = role === 'admin';

  const query = useQuery({ queryKey: ['integrations'], queryFn: () => integrationsApi.list() });
  const ga4Query = useQuery({ queryKey: ['ga4-status'], queryFn: () => integrationsApi.ga4Status() });

  const gsc = query.data?.find((r) => r.provider === 'google_search_console');
  const whatsapp = query.data?.find((r) => r.provider === 'whatsapp');

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-extrabold text-text-main">{t('pages:integrations.title')}</h2>
        <p className="mt-1 text-sm text-text-muted">{t('pages:integrations.subtitle')}</p>
      </div>

      {(query.isLoading || ga4Query.isLoading) && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <div key={i} className="skeleton h-64" />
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
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          <Ga4Card status={ga4Query.data} isAdmin={isAdmin} />
          {gsc && <ComingSoonCard row={gsc} icon={<Search className="h-5 w-5" />} />}
          {whatsapp && <ComingSoonCard row={whatsapp} icon={<MessageCircle className="h-5 w-5" />} />}
        </div>
      )}
    </div>
  );
}
