import { Navigate } from 'react-router-dom';

import { useAuthStore } from '@/stores/auth';

export function RequireOrganizationAdmin({ children }: { children: React.ReactNode }) {
  const user = useAuthStore((s) => s.user);
  const isGlobalAdmin = user?.role === 'admin';
  const isOrganizationAdmin = !!user?.organizations?.some((o) => o.membership_role === 'admin');

  if (!user || (!isGlobalAdmin && !isOrganizationAdmin)) {
    return <Navigate to="/dashboard" replace />;
  }

  return <>{children}</>;
}
