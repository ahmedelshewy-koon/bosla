import { CreditCard, Globe, Package, Store, Users } from 'lucide-react';
import type { ComponentType } from 'react';
import { useTranslation } from 'react-i18next';
import { NavLink, Navigate, useParams } from 'react-router-dom';

import { cn } from '@/lib/utils';
import CountriesPage from '@/pages/CountriesPage';
import CustomersPage from '@/pages/CustomersPage';
import PaymentsPage from '@/pages/PaymentsPage';
import ProductsPage from '@/pages/ProductsPage';
import VendorsPage from '@/pages/VendorsPage';

const TABS: { key: string; icon: typeof Users; Component: ComponentType }[] = [
  { key: 'customers', icon: Users, Component: CustomersPage },
  { key: 'vendors', icon: Store, Component: VendorsPage },
  { key: 'products', icon: Package, Component: ProductsPage },
  { key: 'payments', icon: CreditCard, Component: PaymentsPage },
  { key: 'countries', icon: Globe, Component: CountriesPage },
];

export default function AnalyticsPage() {
  const { t } = useTranslation('common');
  const { tab } = useParams();
  const active = TABS.find((x) => x.key === tab);

  if (!active) return <Navigate to={`/analytics/${TABS[0].key}`} replace />;

  const Active = active.Component;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-1 overflow-x-auto border-b border-card-border">
        {TABS.map(({ key, icon: Icon }) => (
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
            <span>{t(`nav.${key}`)}</span>
          </NavLink>
        ))}
      </div>

      <Active />
    </div>
  );
}
