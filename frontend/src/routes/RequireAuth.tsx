import { Navigate, useLocation } from 'react-router-dom';

import { PageSkeleton } from '@/components/common/States';
import { useAuthStore } from '@/stores/auth';

export function RequireAuth({ children }: { children: React.ReactNode }) {
  const status = useAuthStore((s) => s.status);
  const location = useLocation();

  // Don't bounce to /login while the boot-time cookie refresh is in flight.
  if (status === 'restoring') return <PageSkeleton />;

  if (status !== 'authenticated') {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }
  return <>{children}</>;
}
