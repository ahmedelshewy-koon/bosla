import { useQuery } from '@tanstack/react-query';
import {
  FileText,
  LayoutDashboard,
  LayoutGrid,
  Plug,
  ScrollText,
  Settings,
  ShieldAlert,
  ShoppingCart,
  Store,
  Upload,
  Users,
  X,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { NavLink } from 'react-router-dom';

import { securityAlertsApi } from '@/api/endpoints';
import { useAuditAccess } from '@/hooks/useAuditAccess';
import { cn } from '@/lib/utils';
import { useAuthStore } from '@/stores/auth';
import { useSelectedTenant } from '@/stores/tenantContext';

const NAV = [
  { to: '/dashboard', key: 'dashboard', icon: LayoutDashboard },
  { to: '/stores', key: 'stores', icon: Store },
  { to: '/upload', key: 'upload', icon: Upload, permission: 'write' },
  { to: '/orders', key: 'orders', icon: ShoppingCart },
  { to: '/analytics', key: 'analytics', icon: LayoutGrid },
  { to: '/reports', key: 'reports', icon: FileText },
  // Admin-only; visibility is a convenience — the route and API enforce it.
  { to: '/settings/users', key: 'users', icon: Users, permission: 'manageUsers' },
  { to: '/settings/audit-trail', key: 'auditTrail', icon: ScrollText, permission: 'auditAccess' },
  { to: '/settings/security-alerts', key: 'securityAlerts', icon: ShieldAlert, permission: 'auditAccess' },
  { to: '/settings', key: 'settings', icon: Settings },
  { to: '/settings/integrations', key: 'integrations', icon: Plug },
] as const;

export function Sidebar({
  collapsed,
  mobileOpen,
  onCloseMobile,
}: {
  collapsed: boolean;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}) {
  const { t } = useTranslation();
  const user = useAuthStore((s) => s.user);
  const selection = useSelectedTenant(user);
  const organization = user?.organizations?.find((item) => item.id === selection?.organizationId);
  const store = organization?.stores?.find((item) => item.id === selection?.storeId);
  const isGlobal = user?.role === 'admin';
  const isOrganizationAdmin = organization?.membership_role === 'admin';
  const { hasAccess: hasAuditAccess } = useAuditAccess();
  const isStoreAdmin = store?.access_role === 'admin';
  const nav = NAV.filter((item) => {
    if (item.to === '/stores') return isGlobal || isOrganizationAdmin;
    if (item.to === '/settings') return isGlobal || isOrganizationAdmin || isStoreAdmin;
    if (item.to === '/settings/integrations') return isGlobal || isOrganizationAdmin || isStoreAdmin;
    if ('permission' in item) {
      if (item.permission === 'manageUsers') return isGlobal || isOrganizationAdmin;
      if (item.permission === 'auditAccess') return isGlobal || isOrganizationAdmin;
    }
    return isGlobal || isOrganizationAdmin || store?.access_role === 'admin' || store?.access_role === 'analyst';
  });

  const openAlertsQuery = useQuery({
    queryKey: ['security-alerts-open-count'],
    queryFn: () => securityAlertsApi.openCount(),
    enabled: hasAuditAccess,
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
  const openAlerts = openAlertsQuery.data?.open_count ?? 0;

  return (
    <>
      {mobileOpen && (
        <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={onCloseMobile} aria-hidden />
      )}
      <aside
        className={cn(
          'fixed inset-y-0 right-0 z-40 flex w-64 flex-col transition-all duration-300',
          // Desktop: a floating, pinned liquid-glass panel
          'lg:sticky lg:top-3 lg:z-auto lg:m-3 lg:h-[calc(100vh-1.5rem)] lg:self-start lg:rounded-[1.75rem] lg:border',
          collapsed ? 'lg:w-20' : 'lg:w-64',
          // Frosted-glass material — translucent surface, blur, bright edge highlight
          'border-l border-white/50 bg-white/55 backdrop-blur-2xl',
          'shadow-[0_10px_40px_-12px_rgba(76,29,149,0.28),inset_0_1px_0_0_rgba(255,255,255,0.6)]',
          'dark:border-white/10 dark:bg-white/[0.05]',
          'dark:shadow-[0_10px_40px_-12px_rgba(0,0,0,0.75),inset_0_1px_0_0_rgba(255,255,255,0.08)]',
          mobileOpen ? 'translate-x-0' : 'translate-x-full lg:translate-x-0',
        )}
      >
        <div className="flex h-16 items-center justify-between gap-2 border-b border-white/40 px-4 dark:border-white/10">
          <div className="flex items-center gap-3">
            {collapsed ? (
              <img src="/logo-mark.png" alt="بوصلة" className="h-9 w-9 shrink-0 object-contain" />
            ) : (
              <img src="/logo.png" alt="بوصلة | Bawsala" className="h-9 w-auto shrink-0 object-contain" />
            )}
          </div>
          <button className="text-text-muted lg:hidden" onClick={onCloseMobile}>
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto p-3">
          {nav.map(({ to, key, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/settings'}
              onClick={onCloseMobile}
              className={({ isActive }) =>
                cn(
                  'group flex items-center gap-3 rounded-2xl px-3 py-2.5 text-sm font-medium transition-all duration-200',
                  isActive
                    ? 'bg-gradient-to-b from-primary to-primary-hover text-white ring-1 ring-white/20 shadow-[0_8px_20px_-6px_rgba(109,40,217,0.55),inset_0_1px_0_0_rgba(255,255,255,0.35)]'
                    : 'text-text-muted hover:bg-white/60 hover:text-accent hover:shadow-[0_2px_10px_-4px_rgba(76,29,149,0.25)] dark:hover:bg-white/10',
                  collapsed && 'lg:justify-center',
                )
              }
              title={t(`nav.${key}`)}
            >
              <span className="relative shrink-0">
                <Icon className="h-5 w-5" />
                {key === 'securityAlerts' && openAlerts > 0 && (
                  <span
                    className="absolute -end-1.5 -top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[10px] font-bold leading-none text-white"
                    aria-label={`${openAlerts} ${t('nav.securityAlerts')}`}
                  >
                    {openAlerts > 99 ? '99+' : openAlerts}
                  </span>
                )}
              </span>
              {!collapsed && (
                <span className="flex flex-1 items-center justify-between gap-2">
                  {t(`nav.${key}`)}
                  {key === 'securityAlerts' && openAlerts > 0 && (
                    <span className="rounded-full bg-danger/90 px-1.5 py-0.5 text-[10px] font-bold leading-none text-white">
                      {openAlerts > 99 ? '99+' : openAlerts}
                    </span>
                  )}
                </span>
              )}
            </NavLink>
          ))}
        </nav>

        {!collapsed && (
          <div className="border-t border-white/40 p-4 text-[11px] text-text-muted dark:border-white/10">
            بوصلة | Bawsala · v1.0.0
          </div>
        )}
      </aside>
    </>
  );
}
