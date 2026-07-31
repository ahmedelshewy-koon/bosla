/** Maps a pathname to a safe i18n key for the header title / analytics page title. */
const TITLES: Record<string, string> = {
  '/dashboard': 'nav.dashboard',
  '/stores': 'nav.stores',
  '/upload': 'nav.upload',
  '/orders': 'nav.orders',
  '/reports': 'nav.reports',
  '/settings': 'nav.settings',
  '/settings/integrations': 'nav.integrations',
};

const ANALYTICS_TABS: Record<string, string> = {
  customers: 'customers',
  vendors: 'vendors',
  products: 'products',
  payments: 'payments',
  countries: 'countries',
  employees: 'employees',
  site: 'site',
  'data-quality': 'dataQuality',
  suggestions: 'suggestions',
};

export function resolveTitleKey(pathname: string): string {
  if (TITLES[pathname]) return TITLES[pathname];
  if (pathname.startsWith('/orders/')) return 'nav.orders';
  if (pathname.startsWith('/analytics')) {
    const tab = pathname.split('/')[2];
    return tab && ANALYTICS_TABS[tab] ? `nav.${ANALYTICS_TABS[tab]}` : 'nav.analytics';
  }
  return 'nav.dashboard';
}
