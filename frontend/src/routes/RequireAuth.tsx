import { useEffect } from 'react';
import { Navigate, useLocation } from 'react-router-dom';

import { useAuthStore } from '@/stores/auth';

export function RequireAuth({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, accessToken, loadMe } = useAuthStore();
  const location = useLocation();

  useEffect(() => {
    if (accessToken) void loadMe();
  }, [accessToken, loadMe]);

  if (!accessToken || !isAuthenticated) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }
  return <>{children}</>;
}
