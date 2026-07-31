import { del, get, getBlob, patch, post, postBlob, put } from '@/api/client';
import type {
  AuditEventDetail,
  AuditEventFilters,
  AuditEventRow,
  AuditSummary,
  CountryRow,
  CustomIntegrationPayload,
  CustomIntegrationTestPayload,
  CustomIntegrationTestResult,
  CustomerRow,
  DashboardKpis,
  EmployeeRow,
  Filters,
  FunnelStep,
  Ga4Property,
  Ga4Row,
  Ga4Status,
  Ga4TestResult,
  GrowthMetric,
  ImportRow,
  IntegrationRow,
  IssueRow,
  OrderRow,
  Paginated,
  PaymentRow,
  ProductRow,
  ShiftBrandRow,
  ShiftDailyRow,
  ShiftFilters,
  ShiftOrderRow,
  SiteAnalyticsFilters,
  SiteOverview,
  SitePurchasesRevenue,
  SiteReconciliation,
  SecurityAlertFilters,
  SecurityAlertRow,
  SiteRealtime,
  StatusRow,
  SuggestionRow,
  SuggestionStatus,
  TenantMembership,
  TenantOrganization,
  TenantStore,
  TrendPoint,
  User,
  VendorRow,
} from '@/types';

// Strip undefined so axios doesn't send empty params.
function clean(params: object): Record<string, unknown> {
  return Object.fromEntries(
    Object.entries(params as Record<string, unknown>).filter(([, v]) => v !== undefined && v !== '' && v !== null),
  );
}

// ---- Auth ----
export const authApi = {
  login: (email: string, password: string) =>
    post<{ tokens: { access_token: string }; user: User }>('/auth/login', { email, password }),
  // The refresh token is an HttpOnly cookie — nothing to send from JS.
  refresh: () => post<{ access_token: string; user: User }>('/auth/refresh'),
  me: () => get<User>('/auth/me'),
  logout: () => post('/auth/logout'),
  logoutAll: () => post<{ revoked_sessions: number }>('/auth/logout-all'),
};

// ---- Dashboard ----
export const dashboardApi = {
  summary: (f: Filters) => get<{ kpis: DashboardKpis; comparison: Record<string, GrowthMetric> | null }>('/dashboard/summary', clean(f)),
  trends: (f: Filters, group_by: string) => get<{ group_by: string; series: TrendPoint[] }>('/dashboard/trends', clean({ ...f, group_by })),
  vendors: (f: Filters, limit?: number) => get<VendorRow[]>('/dashboard/vendors', clean({ ...f, limit })),
  products: (f: Filters, limit?: number, order_by?: string) => get<ProductRow[]>('/dashboard/products', clean({ ...f, limit, order_by })),
  payments: (f: Filters, dimension: string) => get<PaymentRow[]>('/dashboard/payments', clean({ ...f, dimension })),
  customers: (f: Filters, rank_by?: string) => get<CustomerRow[]>('/dashboard/customers', clean({ ...f, rank_by })),
  statuses: (f: Filters) => get<StatusRow[]>('/dashboard/statuses', clean(f)),
  countries: (f: Filters) => get<CountryRow[]>('/dashboard/countries', clean(f)),
};

// ---- Orders ----
export const ordersApi = {
  list: (f: Filters, opts: { search?: string; sort_by?: string; sort_dir?: string; page?: number; page_size?: number }) =>
    get<Paginated<OrderRow>>('/orders', clean({ ...f, ...opts })),
  incomplete: (f: Filters, opts: Record<string, unknown>) =>
    get<{ summary: Record<string, number | string | null>; list: Paginated<OrderRow & { age_hours: number | null }> }>('/orders/incomplete', clean({ ...f, ...opts })),
  detail: (id: number) => get<OrderDetail>(`/orders/${id}`),
};

export interface OrderDetail {
  summary: OrderRow;
  calculation: Record<string, string | null>;
  status: { original: string | null; normalized: string };
  items: Record<string, unknown>[];
  source_rows: { excel_row_number: number; sheet_name: string | null; raw_data: Record<string, unknown> }[];
  issues: Record<string, unknown>[];
}

// ---- Customers ----
export interface CustomerListPage {
  items: CustomerRow[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export const customersApi = {
  list: (f: Filters, segment?: string, page = 1, page_size = 25, inactivity_days?: number) =>
    get<CustomerListPage>('/customers', clean({ ...f, segment, inactivity_days, page, page_size })),
  rankings: (f: Filters, tab: string, limit?: number) => get<CustomerRow[]>('/customers/rankings', clean({ ...f, tab, limit })),
  detail: (key: string, f: Filters) => get<Record<string, unknown>>(`/customers/${encodeURIComponent(key)}`, clean(f)),
  lifecycleSummary: (f: Filters, opts: LifecycleOpts) =>
    get<LifecycleSummary>('/customers/lifecycle/summary', clean({ ...f, ...opts })),
  lifecycleTrends: (f: Filters, opts: LifecycleOpts, group_by: 'month' | 'week' = 'month') =>
    get<{ group_by: string; buckets: LifecycleBucket[] }>('/customers/lifecycle/trends', clean({ ...f, ...opts, group_by })),
  lifecycleMovements: (f: Filters, segment: string, opts: LifecycleOpts, page = 1, q?: string) =>
    get<LifecycleMovements>('/customers/lifecycle/movements', clean({ ...f, ...opts, segment, page, q })),
};

export interface LifecycleOpts {
  reactivation_gap_days?: number;
  inactivity_days?: number;
  cohort_scope?: 'global' | 'filtered';
}

interface LifecycleSegmentStat {
  count: number;
  revenue?: number;
  percentage: number | null;
  previous_count?: number | null;
  growth_pct?: number | null;
  revenue_at_risk?: number;
}

export interface LifecycleSummary {
  period: { start: string | null; end: string | null };
  comparison_period: { start: string | null; end: string | null };
  business_timezone: string;
  cohort_scope: string;
  reactivation_gap_days: number;
  inactivity_days: number;
  data_version: number;
  segments: {
    new: LifecycleSegmentStat;
    existing: LifecycleSegmentStat;
    reactivated: LifecycleSegmentStat;
    retained: LifecycleSegmentStat;
    lost: LifecycleSegmentStat;
  };
  active: { count: number };
  inactive: { count: number };
  totals: {
    customers_in_period: number;
    customers_in_comparison: number;
    retention_rate: number | null;
    churn_rate: number | null;
  };
}

export interface LifecycleBucket {
  bucket: string;
  new: number;
  existing: number;
  reactivated: number;
  customers: number;
  revenue: number;
  retained: number | null;
  lost: number | null;
  retention_rate: number | null;
  churn_rate: number | null;
}

export interface LifecycleMovementItem {
  customer_key: string;
  display_name: string;
  mobile: string | null;
  orders: number;
  revenue: number;
  first_purchase: string | null;
  last_purchase: string | null;
  previous_last_purchase_at: string | null;
  reactivated_at: string | null;
  gap_days: number | null;
  revenue_at_risk: number | null;
  brands?: string[];
  products?: string[];
}

export interface LifecycleMovements {
  segment: string;
  items: LifecycleMovementItem[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

// ---- Vendors / Products / Payments ----
export const vendorsApi = {
  list: (f: Filters, limit?: number) => get<VendorRow[]>('/vendors', clean({ ...f, limit })),
  detail: (name: string, f: Filters) => get<Record<string, unknown>>(`/vendors/${encodeURIComponent(name)}`, clean(f)),
};
export const productsApi = {
  list: (f: Filters, limit?: number, order_by?: string) => get<ProductRow[]>('/products', clean({ ...f, limit, order_by })),
  detail: (name: string, f: Filters) => get<Record<string, unknown>>(`/products/${encodeURIComponent(name)}`, clean(f)),
  brands: () => get<string[]>('/products/brands'),
};
export const paymentsApi = {
  summary: (f: Filters) => get<{ methods: PaymentRow[]; types: PaymentRow[]; brands: PaymentRow[] }>('/payments/summary', clean(f)),
};

// ---- Shifts (analytics 'Employees' tab: day + time-of-day window, per brand) ----
export const shiftsApi = {
  get: (f: ShiftFilters, opts: { page?: number; page_size?: number }) =>
    get<{ brands: ShiftBrandRow[]; daily: ShiftDailyRow[]; orders: Paginated<ShiftOrderRow> }>('/shifts', clean({ ...f, ...opts })),
  brands: () => get<string[]>('/shifts/brands'),
  employees: () => get<string[]>('/shifts/employees'),
};

// ---- Suggestions ----
export const suggestionsApi = {
  list: (f: Filters, include_handled?: boolean, limit?: number) =>
    get<SuggestionRow[]>('/suggestions', clean({ ...f, include_handled, limit })),
  act: (productName: string, status: SuggestionStatus, note?: string) =>
    post(`/suggestions/${encodeURIComponent(productName)}/action`, { status, note }),
};

// ---- Data quality ----
export const dataQualityApi = {
  summary: (f: Filters) => get<{ kpis: Record<string, number>; charts: Record<string, { field?: string; severity?: string; file?: string; count: number }[]> }>('/data-quality/summary', clean(f)),
  issues: (f: Filters, opts: Record<string, unknown>) => get<Paginated<IssueRow>>('/data-quality/issues', clean({ ...f, ...opts })),
  updateIssue: (id: number, body: { is_resolved?: boolean; resolution_note?: string }) => patch(`/data-quality/issues/${id}`, body),
};

// ---- Imports ----
export const importsApi = {
  upload: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return post<UploadResult>('/imports/upload', form);
  },
  preview: (id: number, body: { sheet_name?: string; header_row?: number; limit?: number }) => post<PreviewResult>(`/imports/${id}/preview`, body),
  mapColumns: (id: number, body: { mapping: Record<string, string>; sheet_name?: string; header_row?: number; settings?: Record<string, unknown> }) =>
    post(`/imports/${id}/map-columns`, body),
  validate: (id: number) => post<ValidationSummary>(`/imports/${id}/validate`),
  confirm: (id: number, duplicate_action?: string) => post<Record<string, unknown>>(`/imports/${id}/confirm`, { duplicate_action }),
  reprocess: (id: number) => post(`/imports/${id}/reprocess`),
  list: (page = 1) => get<Paginated<ImportRow>>('/imports', { page }),
  detail: (id: number) => get<ImportRow & { mapping: Record<string, string> | null; progress: number }>(`/imports/${id}`),
  remove: (id: number) => del(`/imports/${id}`),
};

export interface UploadResult {
  import_id: number;
  filename: string;
  file_size: number;
  file_type: string;
  sheets: { name: string; rows: number; cols: number }[];
  duplicate: { import_id: number; filename: string; imported_at: string; order_count: number } | null;
}

export interface MappingSuggestion {
  source_column: string;
  normalized: string;
  system_field: string | null;
  confidence: number;
  status: string;
  required: boolean;
  sample_values: string[];
}

export interface PreviewResult {
  sheet_name: string;
  header_row_excel: number;
  headers: string[];
  rows: Record<string, unknown>[];
  excel_row_numbers: number[];
  total_data_rows: number;
  samples: Record<string, string[]>;
  header_detection: { recognized: number; non_empty: number; unique_values: number; score: number };
  mapping: { suggestions: MappingSuggestion[]; duplicates: Record<string, string[]>; missing_required: string[] };
}

export interface ValidationSummary {
  total_rows: number;
  valid_rows: number;
  distinct_orders: number;
  order_items: number;
  customers: number;
  issues_total: number;
  issues_by_severity: Record<string, number>;
  date_from: string | null;
  date_to: string | null;
}

// ---- Settings ----
export const settingsApi = {
  get: () => get<Record<string, unknown>>('/settings'),
  statusMappings: () => get<{ id: number; original_value: string; normalized_status: string }[]>('/settings/status-mappings'),
  upsertStatusMapping: (body: { original_value: string; normalized_status: string }) => post('/settings/status-mappings', body),
  deleteStatusMapping: (id: number) => del(`/settings/status-mappings/${id}`),
  mappingTemplates: () => get<{ id: number; name: string; column_mapping: Record<string, string> }[]>('/settings/mapping-templates'),
  saveTemplate: (body: { name: string; column_mapping: Record<string, string> }) => post('/settings/mapping-templates', body),
  employees: () => get<EmployeeRow[]>('/settings/employees'),
  addEmployee: (name: string) => post<EmployeeRow>('/settings/employees', { name }),
  deleteEmployee: (id: number) => del(`/settings/employees/${id}`),
};

// ---- Tenant foundation ----
export const tenantsApi = {
  organizations: () => get<TenantOrganization[]>('/organizations'),
  createOrganization: (body: { name: string; slug: string }) =>
    post<TenantOrganization>('/organizations', body),
  updateOrganization: (id: number, body: { name?: string; slug?: string; is_active?: boolean }) =>
    patch<TenantOrganization>(`/organizations/${id}`, body),
  stores: (organizationId: number) =>
    get<TenantStore[]>(`/organizations/${organizationId}/stores`),
  createStore: (
    organizationId: number,
    body: {
      name: string;
      slug: string;
      domain?: string | null;
      company_name?: string | null;
      image_url?: string | null;
      api_url?: string | null;
      member_user_ids?: number[];
      platform?: TenantStore['platform'];
      country?: string;
      timezone: string;
      currency: string;
    },
  ) => post<TenantStore>(`/organizations/${organizationId}/stores`, body),
  updateStore: (
    organizationId: number,
    storeId: number,
    body: Partial<Pick<TenantStore, 'name' | 'slug' | 'domain' | 'company_name' | 'image_url' | 'api_url' | 'platform' | 'country' | 'timezone' | 'currency' | 'is_active'>>,
  ) => patch<TenantStore>(`/organizations/${organizationId}/stores/${storeId}`, body),
  memberships: (organizationId: number) =>
    get<TenantMembership[]>(`/organizations/${organizationId}/memberships`),
  addMembership: (
    organizationId: number,
    body: { user_id: number; role: 'admin' | 'viewer'; is_active?: boolean },
  ) => post<TenantMembership>(`/organizations/${organizationId}/memberships`, body),
  updateMembership: (
    organizationId: number,
    membershipId: number,
    body: { role?: 'admin' | 'viewer'; is_active?: boolean },
  ) => patch<TenantMembership>(`/organizations/${organizationId}/memberships/${membershipId}`, body),
};

// ---- Users (admin) ----
export interface AdminUserRow {
  id: number;
  name: string;
  email: string;
  role: 'admin' | 'analyst' | 'viewer';
  is_active: boolean;
  created_at: string | null;
}

export interface UserSessionRow {
  id: number;
  family_id: string;
  created_at: string;
  expires_at: string;
  revoked_at: string | null;
  last_used_at: string | null;
  ip: string | null;
  user_agent: string | null;
  active: boolean;
}

export type UsersListResponse = Paginated<AdminUserRow> & {
  active_total: number;
  admin_total: number;
};

export const usersApi = {
  list: (opts: { page?: number; page_size?: number; q?: string; role?: string; is_active?: boolean }) =>
    get<UsersListResponse>('/users', clean(opts)),
  create: (body: { name: string; email: string; role: string; password: string; is_active?: boolean }) =>
    post<AdminUserRow>('/users', body),
  update: (id: number, body: { name?: string; email?: string; role?: string; is_active?: boolean }) =>
    patch<AdminUserRow>(`/users/${id}`, body),
  resetPassword: (id: number, password: string) =>
    post<{ reset: boolean; revoked_sessions: number }>(`/users/${id}/reset-password`, { password }),
  revokeSessions: (id: number) => post<{ revoked_sessions: number }>(`/users/${id}/revoke-sessions`),
  sessions: (id: number) => get<{ user_id: number; sessions: UserSessionRow[] }>(`/users/${id}/sessions`),
};

export interface StoreGrantInput { store_id: number; role: string }
export interface OrganizationUserRow {
  membership_id: number; id: number; name: string; email: string;
  status: 'active' | 'inactive'; admin_type: 'global' | 'organization' | 'none';
  organization_role: 'admin' | 'viewer';
  stores: { store_id: number; store_name: string; role: string; is_active: boolean }[];
  last_login_at: string | null; created_at: string; added_by: string | null;
  invite_status: string; invitation_id?: number | null;
}
export const organizationUsersApi = {
  list: (organizationId: number, opts: { page?: number; page_size?: number; q?: string; status?: string; store_id?: number }) =>
    get<Paginated<OrganizationUserRow>>(`/organizations/${organizationId}/users`, clean(opts)),
  create: (organizationId: number, body: { name: string; email: string; organization_role: string; stores: StoreGrantInput[] }) =>
    post<{ id: number; created: boolean; invite_status: string; invitation_id?: number; activation_link?: string }>(`/organizations/${organizationId}/users`, body),
  update: (organizationId: number, userId: number, body: { organization_role?: string; is_active?: boolean; stores?: StoreGrantInput[] }) =>
    put<{ updated: boolean; sessions_revoked: boolean }>(`/organizations/${organizationId}/users/${userId}`, body),
  resendInvitation: (organizationId: number, invitationId: number) =>
    post<{ invitation_id: number; status: string; activation_link: string }>(`/organizations/${organizationId}/users/invitations/${invitationId}/resend`),
  cancelInvitation: (organizationId: number, invitationId: number) =>
    post<{ invitation_id: number; status: string }>(`/organizations/${organizationId}/users/invitations/${invitationId}/cancel`),
};

export interface InvitationCheckResult {
  is_valid: boolean;
  email?: string;
  user_name?: string;
  organization_name?: string;
  expires_at?: string;
  reason?: string;
  message_ar?: string;
  message_en?: string;
}

export const invitationsApi = {
  checkToken: (token: string) => get<InvitationCheckResult>(`/auth/invitations/${token}`),
  accept: (token: string, body: { password: string; password_confirmation?: string }) =>
    post<{ activated: boolean; email: string; message_ar: string; message_en: string }>(`/auth/invitations/${token}/accept`, body),
};


// ---- Integrations ----
export const integrationsApi = {
  list: () => get<IntegrationRow[]>('/integrations'),
  get: (provider: string) => get<IntegrationRow>(`/integrations/${provider}`),
  createCustom: (body: CustomIntegrationPayload) =>
    post<IntegrationRow>('/integrations/custom', body),
  updateCustom: (provider: string, body: Partial<CustomIntegrationPayload>) =>
    patch<IntegrationRow>(`/integrations/custom/${provider}`, body),
  deleteCustom: (provider: string) =>
    del<{ deleted: boolean }>(`/integrations/custom/${provider}`),
  testCustom: (body: CustomIntegrationTestPayload) =>
    post<CustomIntegrationTestResult>('/integrations/custom/test', body),
  ga4Status: () => get<Ga4Status>('/integrations/ga4/status'),
  startGa4Oauth: () => post<{ authorize_url: string }>('/integrations/ga4/oauth/start'),
  ga4Properties: () => get<Ga4Property[]>('/integrations/ga4/properties'),
  selectGa4Property: (body: { account_id: string; property_id: string }) =>
    put<Ga4Status>('/integrations/ga4/property', body),
  testGa4: () => post<Ga4TestResult>('/integrations/ga4/test'),
  disconnectGa4: () => post<Ga4Status>('/integrations/ga4/disconnect'),
};

// ---- Site Analytics (GA4 Data API reports for the Ish7an property) ----
export const siteAnalyticsApi = {
  overview: (f: SiteAnalyticsFilters) => get<SiteOverview>('/site-analytics/overview', clean(f)),
  realtime: () => get<SiteRealtime>('/site-analytics/realtime'),
  acquisition: (f: SiteAnalyticsFilters) => get<Ga4Row[]>('/site-analytics/acquisition', clean(f)),
  campaigns: (f: SiteAnalyticsFilters) => get<Ga4Row[]>('/site-analytics/campaigns', clean(f)),
  geo: (f: SiteAnalyticsFilters) => get<Ga4Row[]>('/site-analytics/geo', clean(f)),
  devices: (f: SiteAnalyticsFilters) => get<Ga4Row[]>('/site-analytics/devices', clean(f)),
  pages: (f: SiteAnalyticsFilters) => get<Ga4Row[]>('/site-analytics/pages', clean(f)),
  dailyTrend: (f: SiteAnalyticsFilters) => get<Ga4Row[]>('/site-analytics/daily-trend', clean(f)),
  landingPages: (f: SiteAnalyticsFilters) => get<Ga4Row[]>('/site-analytics/landing-pages', clean(f)),
  transactions: (f: SiteAnalyticsFilters) => get<Ga4Row[]>('/site-analytics/transactions', clean(f)),
  products: (f: SiteAnalyticsFilters) => get<Ga4Row[]>('/site-analytics/products', clean(f)),
  ecommerceFunnel: (f: SiteAnalyticsFilters) => get<FunnelStep[]>('/site-analytics/ecommerce-funnel', clean(f)),
  purchases: (f: SiteAnalyticsFilters) => get<SitePurchasesRevenue>('/site-analytics/purchases', clean(f)),
  reconciliation: (f: SiteAnalyticsFilters) => get<SiteReconciliation>('/site-analytics/reconciliation', clean(f)),
};

// ---- Exports ----
export const exportsApi = {
  download: (path: string, f: Filters) => postBlob(`/exports/${path}`, clean(f)),
  downloadShift: (f: ShiftFilters) => postBlob('/exports/shifts/excel', clean(f)),
};

// ---- Background jobs (Track E) ----
export interface JobRow {
  id: string;
  type: string;
  kind: string | null;
  import_id: number | null;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
  progress: number;
  progress_stage: string | null;
  created_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  error: { code: string; message_ar: string; message_en: string } | null;
  output: { filename: string; media_type: string; size: number } | null;
  attempts: number;
}

export const jobsApi = {
  createExport: (kind: string, f: Filters, customerKey?: string) =>
    post<JobRow & { deduplicated: boolean }>(`/jobs/exports/${kind}`, undefined, clean({ ...f, customer_key: customerKey })),
  get: (id: string) => get<JobRow>(`/jobs/${id}`),
  list: (limit = 20) => get<JobRow[]>('/jobs', { limit }),
  retry: (id: string) => post<JobRow>(`/jobs/${id}/retry`),
  cancel: (id: string) => post<JobRow>(`/jobs/${id}/cancel`),
  download: (id: string) => getBlob(`/jobs/${id}/download`),
};

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

// ---- Phase 7: Audit Trail ----
export interface AuditEventListResponse {
  items: AuditEventRow[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export const auditEventsApi = {
  list: (f: AuditEventFilters) => get<AuditEventListResponse>('/audit-events', clean(f)),
  detail: (id: number) => get<AuditEventDetail>(`/audit-events/${id}`),
  summary: (f: AuditEventFilters) => get<AuditSummary>('/audit-events/summary', clean(f)),
  exportExcel: (f: AuditEventFilters) => getBlob('/audit-events/export.xlsx', clean(f)),
  exportPdf: (f: AuditEventFilters) => getBlob('/audit-events/export.pdf', clean(f)),
};

// ---- Phase 7: Security Alerts ----
export interface SecurityAlertListResponse {
  items: SecurityAlertRow[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export const securityAlertsApi = {
  list: (f: SecurityAlertFilters) => get<SecurityAlertListResponse>('/security-alerts', clean(f)),
  detail: (id: number) => get<SecurityAlertRow>(`/security-alerts/${id}`),
  openCount: () => get<{ open_count: number }>('/security-alerts/open-count'),
  acknowledge: (id: number) => post<{ id: number; status: string }>(`/security-alerts/${id}/acknowledge`),
  resolve: (id: number) => post<{ id: number; status: string }>(`/security-alerts/${id}/resolve`),
  dismiss: (id: number) => post<{ id: number; status: string }>(`/security-alerts/${id}/dismiss`),
};
