/** Maps a pathname to a safe i18n key for the header title / analytics page title. */
const TITLES: Record<string, string> = {
  '/dashboard': 'nav.dashboard',
  '/upload': 'nav.upload',
  '/orders': 'nav.orders',
  '/incomplete': 'nav.incomplete',
  '/data-quality': 'nav.dataQuality',
  '/reports': 'nav.reports',
  '/settings': 'nav.settings',
  '/settings/integrations': 'nav.integrations',
};

const ANALYTICS_TABS = new Set(['customers', 'vendors', 'products', 'payments', 'countries', 'site']);

export function resolveTitleKey(pathname: string): string {
  if (TITLES[pathname]) return TITLES[pathname];
  if (pathname.startsWith('/orders/')) return 'nav.orders';
  if (pathname.startsWith('/analytics')) {
    const tab = pathname.split('/')[2];
    return ANALYTICS_TABS.has(tab) ? `nav.${tab}` : 'nav.analytics';
  }
  return 'nav.dashboard';
}
