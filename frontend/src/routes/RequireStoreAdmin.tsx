import { Navigate } from 'react-router-dom';

import { useAuthStore } from '@/stores/auth';
import { useSelectedTenant } from '@/stores/tenantContext';

/** Allows global admins, organization admins (store owners), and store-level
 * admins of the currently selected store — the same scope the backend grants
 * via `require_store_admin` for store-scoped settings and integrations. */
export function RequireStoreAdmin({ children }: { children: React.ReactNode }) {
  const user = useAuthStore((s) => s.user);
  const selection = useSelectedTenant(user);
  const organization = user?.organizations?.find((o) => o.id === selection?.organizationId);
  const store = organization?.stores?.find((s) => s.id === selection?.storeId);
  const isGlobalAdmin = user?.role === 'admin';
  const isOrganizationAdmin = organization?.membership_role === 'admin';
  const isStoreAdmin = store?.access_role === 'admin';

  if (!user || (!isGlobalAdmin && !isOrganizationAdmin && !isStoreAdmin)) {
    return <Navigate to="/dashboard" replace />;
  }

  return <>{children}</>;
}
