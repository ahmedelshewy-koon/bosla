import {
  BarChart3,
  Clock,
  CreditCard,
  Globe,
  Package,
  ShieldCheck,
  Sparkles,
  Store,
  Users,
} from 'lucide-react';
import { type ComponentType, lazy, Suspense } from 'react';
import { useTranslation } from 'react-i18next';
import { NavLink, Navigate, useParams } from 'react-router-dom';

import { KpiSkeleton, TableSkeleton } from '@/components/common/States';
import { cn } from '@/lib/utils';

// Each analytics tab is a separate lazy chunk. Because only the active tab is
// rendered below, navigating to (say) Customers downloads ONLY the Customers
// chunk — the Vendors/Products/Payments/Countries bundles are never fetched
// until their route is opened, and inactive tabs are never mounted in the DOM.
const CustomersPage = lazy(() => import('@/pages/CustomersPage'));
const VendorsPage = lazy(() => import('@/pages/VendorsPage'));
const ProductsPage = lazy(() => import('@/pages/ProductsPage'));
const PaymentsPage = lazy(() => import('@/pages/PaymentsPage'));
const CountriesPage = lazy(() => import('@/pages/CountriesPage'));
const EmployeesPage = lazy(() => import('@/pages/EmployeesPage'));
const SiteAnalyticsPage = lazy(() => import('@/pages/SiteAnalyticsPage'));
const DataQualityPage = lazy(() => import('@/pages/DataQualityPage'));
const SuggestionsPage = lazy(() => import('@/pages/SuggestionsPage'));

const TABS: { key: string; labelKey: string; icon: typeof Users; Component: ComponentType }[] = [
  { key: 'customers', labelKey: 'customers', icon: Users, Component: CustomersPage },
  { key: 'vendors', labelKey: 'vendors', icon: Store, Component: VendorsPage },
  { key: 'products', labelKey: 'products', icon: Package, Component: ProductsPage },
  { key: 'payments', labelKey: 'payments', icon: CreditCard, Component: PaymentsPage },
  { key: 'countries', labelKey: 'countries', icon: Globe, Component: CountriesPage },
  { key: 'employees', labelKey: 'employees', icon: Clock, Component: EmployeesPage },
  { key: 'site', labelKey: 'site', icon: BarChart3, Component: SiteAnalyticsPage },
  { key: 'data-quality', labelKey: 'dataQuality', icon: ShieldCheck, Component: DataQualityPage },
  { key: 'suggestions', labelKey: 'suggestions', icon: Sparkles, Component: SuggestionsPage },
];

/** Route-level skeleton shown while a tab's chunk loads. */
function TabSkeleton() {
  return (
    <div className="space-y-4">
      <KpiSkeleton count={4} />
      <TableSkeleton rows={6} />
    </div>
  );
}

export default function AnalyticsPage() {
  const { t } = useTranslation('common');
  const { tab } = useParams();
  const active = TABS.find((x) => x.key === tab);

  if (!active) return <Navigate to={`/analytics/${TABS[0].key}`} replace />;

  const Active = active.Component;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-1 overflow-x-auto border-b border-card-border">
        {TABS.map(({ key, labelKey, icon: Icon }) => (
          <NavLink
            key={key}
            to={`/analytics/${key}`}
            className={({ isActive }) =>
              cn(
                '-mb-px flex items-center gap-2 whitespace-nowrap border-b-2 px-4 py-2.5 text-sm font-medium transition-colors',
                isActive
                  ? 'border-primary text-primary'
                  : 'border-transparent text-text-muted hover:text-primary',
              )
            }
          >
            <Icon className="h-4 w-4 shrink-0" />
            <span>{t(`nav.${labelKey}`)}</span>
          </NavLink>
        ))}
      </div>

      <Suspense fallback={<TabSkeleton />}>
        <Active />
      </Suspense>
    </div>
  );
}
