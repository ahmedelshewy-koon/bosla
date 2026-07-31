import { useAuthStore } from '@/stores/auth';

/**
 * Convenience-only visibility hint for the sidebar/routes — the real
 * authorization decision always happens server-side (AuditContext). Hiding
 * a link here is UX, not security.
 */
export function useAuditAccess() {
  const user = useAuthStore((s) => s.user);
  const isGlobalAdmin = user?.role === 'admin';
  const isOrganizationAdmin = !!user?.organizations?.some((o) => o.membership_role === 'admin');
  const isStoreAdmin = !!user?.organizations?.some((o) => o.stores?.some((s) => s.access_role === 'admin'));
  const hasAccess = isGlobalAdmin || isOrganizationAdmin;
  return { hasAccess, isGlobalAdmin, isOrganizationAdmin, isStoreAdmin };
}
