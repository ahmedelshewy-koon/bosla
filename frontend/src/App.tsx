import { Suspense, lazy } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';

import { AppLayout } from '@/layouts/AppLayout';
import { RequireAuth } from '@/routes/RequireAuth';
import { RequireRole } from '@/routes/RequireRole';
import { PageSkeleton } from '@/components/common/States';

const LoginPage = lazy(() => import('@/pages/LoginPage'));
const DashboardPage = lazy(() => import('@/pages/DashboardPage'));
const UploadPage = lazy(() => import('@/pages/UploadPage'));
const OrdersPage = lazy(() => import('@/pages/OrdersPage'));
const OrderDetailPage = lazy(() => import('@/pages/OrderDetailPage'));
const AnalyticsPage = lazy(() => import('@/pages/AnalyticsPage'));
const ReportsPage = lazy(() => import('@/pages/ReportsPage'));
const SettingsPage = lazy(() => import('@/pages/SettingsPage'));
const UsersPage = lazy(() => import('@/pages/UsersPage'));
const IntegrationsPage = lazy(() => import('@/pages/IntegrationsPage'));
const MyStoresPage = lazy(() => import('@/pages/MyStoresPage'));

/** Redirect a legacy top-level route to its analytics tab, preserving any query string. */
function LegacyTabRedirect({ tab }: { tab: string }) {
  const { search } = useLocation();
  return <Navigate to={`/analytics/${tab}${search}`} replace />;
}

export default function App() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          element={
            <RequireAuth>
              <AppLayout />
            </RequireAuth>
          }
        >
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/stores" element={<MyStoresPage />} />
          <Route
            path="/upload"
            element={
              <RequireRole roles={['admin']}>
                <UploadPage />
              </RequireRole>
            }
          />
          <Route path="/orders" element={<OrdersPage />} />
          <Route path="/orders/incomplete" element={<OrdersPage />} />
          <Route path="/orders/:id" element={<OrderDetailPage />} />
          <Route path="/incomplete" element={<Navigate to="/orders/incomplete" replace />} />
          {/* Analytics sections are grouped as tabs on one page. */}
          <Route path="/analytics" element={<Navigate to="/analytics/customers" replace />} />
          <Route path="/analytics/:tab" element={<AnalyticsPage />} />
          {/* Keep old links (and dashboard drill-downs with query params) working. */}
          <Route path="/customers" element={<LegacyTabRedirect tab="customers" />} />
          <Route path="/vendors" element={<LegacyTabRedirect tab="vendors" />} />
          <Route path="/products" element={<LegacyTabRedirect tab="products" />} />
          <Route path="/payments" element={<LegacyTabRedirect tab="payments" />} />
          <Route path="/countries" element={<LegacyTabRedirect tab="countries" />} />
          <Route path="/suggestions" element={<LegacyTabRedirect tab="suggestions" />} />
          <Route path="/data-quality" element={<LegacyTabRedirect tab="data-quality" />} />
          {/* «سجل الملفات» is now merged into the upload page — keep old links working. */}
          <Route path="/imports" element={<Navigate to="/upload" replace />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route
            path="/users"
            element={
              <RequireRole roles={['admin']}>
                <UsersPage />
              </RequireRole>
            }
          />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/settings/integrations" element={<IntegrationsPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </Suspense>
  );
}
