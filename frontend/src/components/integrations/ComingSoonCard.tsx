import { useTranslation } from 'react-i18next';

import { IntegrationCardShell } from '@/components/integrations/IntegrationCardShell';
import type { IntegrationProvider, IntegrationRow } from '@/types';

/** Google Search Console / WhatsApp: display only — no actions, no fake
 * connection state. Phase 1 explicitly excludes implementing these. */
export function ComingSoonCard({ row, icon }: { row: IntegrationRow; icon: React.ReactNode }) {
  const { t } = useTranslation(['pages', 'domain']);
  const provider = row.provider as Exclude<IntegrationProvider, 'ga4'>;

  return (
    <IntegrationCardShell
      icon={icon}
      name={t(`pages:integrations.providers.${provider}.name`)}
      description={t(`pages:integrations.providers.${provider}.description`)}
      category={t(`pages:integrations.categories.${row.category}`)}
      statusLabel={t('domain:integrationStatus.coming_soon')}
      statusClassName="bg-info/10 text-info"
      footer={<p className="text-xs text-text-muted">{t('pages:integrations.comingSoonHint')}</p>}
    />
  );
}
