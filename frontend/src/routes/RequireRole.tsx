import { Navigate } from 'react-router-dom';

import { useAuthStore } from '@/stores/auth';

/** Renders children only when the signed-in user has one of the given roles. */
export function RequireRole({
  roles,
  children,
}: {
  roles: ('admin' | 'analyst' | 'viewer')[];
  children: React.ReactNode;
}) {
  const role = useAuthStore((s) => s.user?.role);
  if (!role || !roles.includes(role)) {
    return <Navigate to="/dashboard" replace />;
  }
  return <>{children}</>;
}
