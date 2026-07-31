import { useQuery, useQueries, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, Search, ShoppingCart, Link2, Store } from 'lucide-react';
import { useState, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';

import { ordersApi, tenantsApi } from '@/api/endpoints';
import { SectionCard } from '@/components/common/Card';
import { DataTable, Pagination } from '@/components/common/DataTable';
import { ExportButtons } from '@/components/common/ExportButtons';
import { FilterBar } from '@/components/common/FilterBar';
import { StatusBadge } from '@/components/common/StatusBadge';
import { cn, formatCurrency, formatDate } from '@/lib/utils';
import IncompleteOrdersTab from '@/pages/IncompletePage';
import { useFilterStore } from '@/stores/filters';
import { useAuthStore } from '@/stores/auth';
import { useTenantContextStore } from '@/stores/tenantContext';
import type { TenantOrganization, TenantStore } from '@/types';
import type { OrderRow } from '@/types';

export default function OrdersPage() {
  const { t } = useTranslation(['common']);
  const { pathname } = useLocation();
  const incompleteActive = pathname === '/orders/incomplete';
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const selection = useTenantContextStore((s) => user ? s.selectionsByUser[user.id] : undefined);
  const selectStore = useTenantContextStore((s) => s.select);
  const organizations = (user?.organizations ?? []).filter((o) => o.is_active);
  const storeQueries = useQueries({ queries: organizations.map((organization) => ({
    queryKey: ['my-stores', organization.id],
    queryFn: () => tenantsApi.stores(organization.id),
  })) });
  const storeRows = useMemo(() => organizations.flatMap((organization, index) => (storeQueries[index]?.data ?? []).map((store) => ({ organization, store }))), [organizations, storeQueries]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-xl font-extrabold text-text-main">{t('common:nav.orders')}</h2>
        <ExportButtons
          excelPath={incompleteActive ? 'incomplete-orders/excel' : 'orders/excel'}
          baseName={incompleteActive ? 'bawsala-incomplete' : 'bawsala-orders'}
        />
      </div>

      <div className="flex flex-wrap gap-1 overflow-x-auto border-b border-card-border">
        <OrdersTab to="/orders" end icon={ShoppingCart} label={t('common:nav.orders')} />
        <OrdersTab
          to="/orders/incomplete"
          icon={AlertCircle}
          label={t('common:nav.incomplete')}
        />
        {storeRows.length > 0 && (
          <div className="flex items-center gap-2 px-2">
            {selection ? storeRows.map(({ organization, store }) => (
              <button key={`${organization.id}:${store.id}`} className={cn('-mb-px rounded-t-md px-4 py-2.5 text-sm font-medium', selection.storeId === store.id ? 'border-b-2 border-primary text-primary' : 'text-text-muted hover:text-primary')} onClick={() => { if (user) selectStore(user.id, { organizationId: organization.id, storeId: store.id }); }}>
                <Store className="h-4 w-4 inline-block mr-2" />
                <span className="align-middle">{store.name}</span>
              </button>
            )) : (
              <div className="flex gap-3">
                {storeRows.map(({ organization, store }) => (
                  <article key={`${organization.id}:${store.id}`} className="card p-4 w-64">
                    <div className="flex items-center justify-between">
                      <div>
                        <h4 className="font-bold">{store.name}</h4>
                        <p className="text-xs text-text-muted">{store.domain ?? '—'}</p>
                      </div>
                      <div className="flex flex-col gap-2">
                        <button className="btn-primary" onClick={() => { if (user) { selectStore(user.id, { organizationId: organization.id, storeId: store.id }); navigate('/orders'); } }}>{t('common:actions.select')}</button>
                        <button className="btn-outline" onClick={() => navigate(`/integrations?organization=${organization.id}&store=${store.id}`)}><Link2 className="h-4 w-4" />{t('common:actions.link')}</button>
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      <FilterBar />
      {incompleteActive ? <IncompleteOrdersTab /> : <AllOrdersTab />}
    </div>
  );
}

function OrdersTab({
  to,
  label,
  icon: Icon,
  end = false,
}: {
  to: string;
  label: string;
  icon: typeof ShoppingCart;
  end?: boolean;
}) {
  return (
    <NavLink
      to={to}
      end={end}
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
      <span>{label}</span>
    </NavLink>
  );
}

function AllOrdersTab() {
  const { t } = useTranslation(['domain', 'common']);
  const navigate = useNavigate();
  const applied = useFilterStore((s) => s.applied);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [query, setQuery] = useState('');

  const { data, isLoading } = useQuery({
    queryKey: ['orders', applied, page, query],
    queryFn: () => ordersApi.list(applied, { page, page_size: 25, search: query }),
  });

  return (
    <SectionCard
      title={t('common:nav.orders')}
      action={
        <form
          className="flex gap-2"
          onSubmit={(event) => { event.preventDefault(); setPage(1); setQuery(search); }}
        >
          <input className="input w-56 py-1.5" placeholder={t('common:actions.search')} value={search} onChange={(event) => setSearch(event.target.value)} />
          <button className="btn-outline px-3"><Search className="h-4 w-4" /></button>
        </form>
      }
    >
      <DataTable<OrderRow & { id: number }>
        columns={[
          { key: 'order_number', header: t('domain:order.orderNumber'), render: (row) => row.order_number ?? t('common:states.notAvailable') },
          { key: 'created_at', header: t('domain:order.date'), render: (row) => formatDate(row.created_at) },
          { key: 'vendors', header: t('domain:order.vendors'), render: (row) => row.vendors.join('، ') || '—' },
          { key: 'item_count', header: t('domain:order.itemCount'), align: 'center' },
          { key: 'order_total', header: t('domain:order.total'), align: 'end', render: (row) => formatCurrency(row.order_total) },
          { key: 'profit', header: t('domain:order.profit'), align: 'end', render: (row) => formatCurrency(row.profit) },
          { key: 'status_normalized', header: t('domain:order.statusNormalized'), align: 'center', render: (row) => <StatusBadge status={row.status_normalized} /> },
          { key: 'payment_brand', header: t('domain:order.paymentBrand'), render: (row) => row.payment_brand ?? '—' },
        ]}
        rows={(data?.items ?? []) as (OrderRow & { id: number })[]}
        loading={isLoading}
        onRowClick={(row) => navigate(`/orders/${row.id}`)}
      />
      {data && <Pagination page={data.page} pages={data.pages} total={data.total} onPage={setPage} />}
    </SectionCard>
  );
}
