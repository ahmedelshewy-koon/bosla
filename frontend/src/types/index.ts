// Shared TypeScript types mirroring the backend API contract.

export type OrderStatus =
  | 'COMPLETED'
  | 'PENDING'
  | 'PROCESSING'
  | 'FAILED'
  | 'CANCELLED'
  | 'REFUNDED'
  | 'UNKNOWN';

export type Severity = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';

export interface ApiError {
  success: false;
  error: { code: string; message_ar: string; message_en: string; details: Record<string, unknown> };
}

export interface User {
  id: number;
  name: string;
  email: string;
  role: 'admin' | 'analyst' | 'viewer';
  is_active: boolean;
  organizations?: TenantOrganization[];
  default_organization_id?: number | null;
  default_store_id?: number | null;
}

export type TenantRole = 'global_admin' | 'admin' | 'viewer';

export interface TenantStore {
  id: number;
  organization_id: number;
  name: string;
  slug: string;
  domain: string | null;
  company_name?: string | null;
  image_url?: string | null;
  api_url?: string | null;
  platform?: 'ish7an' | 'salla' | 'zid' | 'shopify' | 'woocommerce' | 'custom';
  country?: string;
  timezone: string;
  currency: string;
  is_active: boolean;
  access_role?: 'admin' | 'analyst' | 'viewer';
  created_at: string;
  updated_at: string;
  connection_status?: 'not_connected';
  data_source?: 'MANUAL_UPLOAD';
  order_count?: number;
  customer_count?: number;
  last_import_at?: string | null;
  last_import_status?: string | null;
}

export interface TenantOrganization {
  id: number;
  name: string;
  slug: string;
  is_active: boolean;
  membership_role: TenantRole;
  created_at: string;
  updated_at: string;
  stores?: TenantStore[];
}

export interface TenantMembership {
  id: number;
  organization_id: number;
  user_id: number;
  user_name: string;
  user_email: string;
  role: TenantRole;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface DashboardKpis {
  total_sales: number;
  distinct_orders: number;
  average_order_value: number;
  total_profit: number;
  profit_margin: number;
  distinct_customers: number;
  new_customers: number;
  returning_customers: number;
  completed_order_rate: number;
  incomplete_order_rate: number;
  cancellation_rate: number;
  data_quality_issue_count: number;
  incomplete_order_value: number;
  total_quantity: number;
  total_cost: number;
  completed_orders: number;
  incomplete_orders: number;
  sales_status_scope: string;
}

export interface GrowthMetric {
  current: number;
  previous: number;
  difference: number;
  growth_pct: number | null;
}

export interface TrendPoint {
  period: string;
  sales: number;
  orders: number;
  profit: number;
  customers: number;
  quantity: number;
  completed: number;
  incomplete: number;
  average_order_value: number;
}

export interface VendorRow {
  vendor_name: string;
  total_sales: number;
  distinct_orders: number;
  customers: number;
  quantity: number;
  total_cost: number;
  total_profit: number;
  profit_margin: number;
  product_count: number;
  average_order_value: number;
  sales_share: number;
  completion_rate: number;
}

export interface ProductRow {
  product_name: string;
  product_id: string | null;
  vendor_name: string | null;
  total_sales: number;
  distinct_orders: number;
  quantity: number;
  average_price: number;
  total_cost: number;
  total_profit: number;
  profit_margin: number;
  sales_share: number;
}

export interface PaymentRow {
  value: string;
  total_sales: number;
  orders: number;
  profit: number;
  share: number;
  average_order_value: number;
  completion_rate: number;
  incomplete_rate: number;
}

export interface StatusRow {
  status: OrderStatus;
  orders: number;
  value: number;
  share: number;
}

export interface CountryRow {
  country_code: string;
  country_ar: string;
  country_en: string;
  dial_code: string;
  flag: string;
  customers: number;
  distinct_orders: number;
  completed_orders: number;
  total_sales: number;
  total_profit: number;
  quantity: number;
  average_order_value: number;
  profit_margin: number;
  sales_share: number;
}

export interface OrderRow {
  id: number;
  order_number: string | null;
  reference_number: string | null;
  created_at: string | null;
  customer_key: string | null;
  vendors: string[];
  products: string[];
  item_count: number;
  quantity: number;
  order_total: number;
  total_cost: number;
  profit: number;
  status_original: string | null;
  status_normalized: OrderStatus;
  payment_method: string | null;
  payment_type: string | null;
  payment_brand: string | null;
  source_file: string | null;
}

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface CustomerRow {
  customer_key: string;
  display_name: string;
  mobile: string | null;
  orders: number;
  total_purchases: number;
  average_order: number;
  total_profit: number;
  first_purchase: string | null;
  last_purchase: string | null;
  segment: string;
}

export type SuggestionReasonType = 'declining_sales' | 'high_margin_low_volume' | 'top_seller_momentum';
export type SuggestionStatus = 'pending' | 'applied' | 'dismissed';

interface SuggestionReason {
  type: SuggestionReasonType;
  message_ar: string;
  message_en: string;
  metric: number;
}

interface SuggestedOffer {
  current_price: number;
  suggested_price: number;
  discount_pct: number;
  margin_after_discount: number;
}

export interface SuggestionRow extends ProductRow {
  growth_pct: number | null;
  reasons: SuggestionReason[];
  status: SuggestionStatus;
  score: number;
  offer: SuggestedOffer;
}

export interface IssueRow {
  id: number;
  severity: Severity;
  order_number: string | null;
  order_date: string | null;
  reference_number: string | null;
  excel_row_number: number | null;
  field_name: string | null;
  original_value: string | null;
  issue_type: string;
  message_ar: string;
  message_en: string;
  source_file: string | null;
  sheet_name: string | null;
  is_resolved: boolean;
  resolution_note: string | null;
}

export interface ImportRow {
  id: number;
  original_filename: string;
  file_size: number;
  file_hash: string;
  file_type: string;
  sheet_name: string | null;
  row_count: number;
  valid_row_count: number;
  issue_count: number;
  order_count: number;
  total_sales: number;
  date_from: string | null;
  date_to: string | null;
  status: string;
  duplicate_action: string | null;
  created_at: string;
}

export interface ShiftBrandRow {
  brand_name: string;
  total_orders: number;
  total_coins: number;
}

export interface ShiftDailyRow {
  day: string;
  total_orders: number;
  total_coins: number;
}

export interface ShiftOrderRow {
  id: number;
  order_number: string | null;
  created_at: string | null;
  brands: string[];
  total_coins: number;
  item_count: number;
  order_total: number;
  status_normalized: OrderStatus;
  payment_brand: string | null;
}

export interface ShiftFilters {
  date_from: string;
  date_to: string;
  time_from: string;
  time_to: string;
  import_id?: number;
  brand_name?: string;
  user_name?: string;
}

export interface EmployeeRow {
  id: number;
  name: string;
}

type IntegrationProvider = string;
type IntegrationStatus =
  | 'connected'
  | 'not_connected'
  | 'needs_setup'
  | 'needs_property_selection'
  | 'coming_soon';

export interface IntegrationRow {
  provider: IntegrationProvider;
  display_name: string;
  category: string;
  implemented: boolean;
  custom: boolean;
  status: IntegrationStatus;
  enabled: boolean;
  description: string | null;
  base_url: string | null;
  auth_type: 'none' | 'bearer' | 'api_key' | null;
  auth_header: string | null;
  method?: HttpMethod;
  endpoint_path?: string;
  query_params?: Record<string, string>;
  headers?: Record<string, string>;
  body?: unknown | null;
  has_secret: boolean;
  preset: string | null;
  account_identifier: string | null;
  last_tested_at: string | null;
  last_success_at: string | null;
  last_error: string | null;
  updated_at: string | null;
}

export interface CustomIntegrationPayload {
  display_name: string;
  description?: string;
  base_url: string;
  category: string;
  auth_type: 'none' | 'bearer' | 'api_key';
  auth_header?: string;
  secret?: string;
  preset?: string;
  method: HttpMethod;
  endpoint_path: string;
  query_params: Record<string, string>;
  headers: Record<string, string>;
  body: unknown | null;
}

type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';

export interface CustomIntegrationTestPayload extends CustomIntegrationPayload {
  provider?: string;
}

export interface CustomIntegrationTestResult {
  ok: boolean;
  status_code: number | null;
  duration_ms: number;
  content_type: string | null;
  body_preview: unknown | null;
  truncated: boolean;
  error: string | null;
}

// ---- GA4 OAuth reporting integration ----
export interface Ga4Status {
  provider: 'ga4';
  status: IntegrationStatus;
  enabled: boolean;
  google_subject_id: string | null;
  google_account_email: string | null;
  ga4_account_id: string | null;
  ga4_property_id: string | null;
  ga4_property_name: string | null;
  site_domain: string | null;
  last_tested_at: string | null;
  last_success_at: string | null;
  last_sync_at: string | null;
  last_error: string | null;
  updated_at: string | null;
}

export interface Ga4Property {
  account_id: string;
  account_name: string;
  property_id: string;
  property_name: string;
  site_domain: string | null;
  suggested: boolean;
}

export interface Ga4TestResult {
  provider: 'ga4';
  ok: boolean;
  status: IntegrationStatus;
  tested_at: string;
  message_code: 'connection_ok' | 'connection_failed';
}

// ---- Site Analytics (GA4 Data API reports) ----
export interface SiteAnalyticsFilters {
  date_from: string;
  date_to: string;
  compare?: boolean;
}

export interface MetricComparison {
  current: number;
  previous: number | null;
  difference: number | null;
  growth_pct: number | null;
}

export interface SiteOverview {
  date_from: string;
  date_to: string;
  compare: boolean;
  users: MetricComparison;
  new_users: MetricComparison;
  sessions: MetricComparison;
  engagement_rate: MetricComparison;
  views: MetricComparison;
}

export interface SiteRealtime {
  active_users: number;
}

export interface Ga4Row {
  dimensions: Record<string, string>;
  metrics: Record<string, number>;
}

export interface FunnelStep {
  name: string;
  event_name: string;
  count: number;
  drop_off_pct: number | null;
}

export interface SitePurchasesRevenue {
  date_from: string;
  date_to: string;
  compare: boolean;
  transactions: MetricComparison;
  revenue: MetricComparison;
  average_revenue: MetricComparison;
}

interface ReconciledOrder {
  order_number: string;
  bosla_total: number | null;
  ga4_revenue: number | null;
  difference: number | null;
  source_medium: string | null;
}

export interface SiteReconciliation {
  date_from: string;
  date_to: string;
  matched_count: number;
  missing_from_ga4_count: number;
  missing_from_bosla_count: number;
  revenue_diff_count: number;
  matched: ReconciledOrder[];
  missing_from_ga4: ReconciledOrder[];
  missing_from_bosla: ReconciledOrder[];
  conversion_by_source: Ga4Row[];
}

export interface Filters {
  date_from?: string;
  date_to?: string;
  customer_key?: string;
  vendor_name?: string;
  brand_name?: string;
  product_name?: string;
  order_status?: string;
  payment_method?: string;
  payment_type?: string;
  payment_brand?: string;
  country_code?: string;
  import_id?: number;
  sales_status_scope?: 'completed_only' | 'all';
}

// ---- Phase 7: Audit Trail & Security Alerts ----
export type AuditSeverity = 'info' | 'warning' | 'critical';
export type AuditResult = 'success' | 'failure' | 'blocked';

export interface AuditActorSummary {
  id: number;
  name: string;
  email: string;
}

export interface AuditOrgOrStoreSummary {
  id: number;
  name: string;
}

export interface AuditEventRow {
  id: number;
  event_type: string;
  category: string | null;
  severity: AuditSeverity;
  result: AuditResult | null;
  actor: AuditActorSummary | null;
  target: AuditActorSummary | null;
  organization: AuditOrgOrStoreSummary | null;
  store: AuditOrgOrStoreSummary | null;
  entity_type: string;
  entity_id: number | null;
  ip_address: string | null;
  request_id: string | null;
  created_at: string;
  metadata_preview: Record<string, unknown> | null;
}

export interface AuditEventDetail extends Omit<AuditEventRow, 'metadata_preview'> {
  user_agent: string | null;
  session_id: string | null;
  metadata: Record<string, unknown> | null;
  related_by_request_id: { id: number; event_type: string; created_at: string }[];
  related_by_entity: { id: number; event_type: string; created_at: string }[];
}

export interface AuditEventFilters {
  date_from?: string;
  date_to?: string;
  event_type?: string;
  category?: string;
  severity?: string;
  result?: string;
  actor_user_id?: number;
  target_user_id?: number;
  organization_id?: number;
  store_id?: number;
  entity_type?: string;
  entity_id?: number;
  request_id?: string;
  search?: string;
  page?: number;
  page_size?: number;
  sort_by?: string;
  sort_order?: 'asc' | 'desc';
}

export interface AuditSummary {
  total_events: number;
  critical_events: number;
  blocked_actions: number;
  failed_logins: number;
  permission_changes: number;
  data_exports: number;
  admin_store_access: number;
  top_event_types: { event_type: string; count: number }[];
  top_actors: { user_id: number; name: string | null; count: number }[];
  daily_trend: { day: string; count: number }[];
}

export type SecurityAlertStatus = 'open' | 'acknowledged' | 'resolved' | 'dismissed';

export interface SecurityAlertRow {
  id: number;
  alert_type: string;
  severity: AuditSeverity;
  status: SecurityAlertStatus;
  organization_id: number | null;
  store_id: number | null;
  actor: AuditActorSummary | null;
  related_audit_event_id: number | null;
  title: string;
  description: string;
  metadata: Record<string, unknown> | null;
  detected_at: string;
  last_activity_at: string;
  event_count: number;
  acknowledged_at: string | null;
  acknowledged_by_id: number | null;
  resolved_at: string | null;
  resolved_by_id: number | null;
  dismissed_at: string | null;
  dismissed_by_id: number | null;
  created_at: string;
}

export interface SecurityAlertFilters {
  status?: string;
  severity?: string;
  alert_type?: string;
  organization_id?: number;
  store_id?: number;
  page?: number;
  page_size?: number;
}
