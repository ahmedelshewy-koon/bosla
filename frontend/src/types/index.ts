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

export interface ApiSuccess<T> {
  success: true;
  data: T;
}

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

export interface SuggestionReason {
  type: SuggestionReasonType;
  message_ar: string;
  message_en: string;
  metric: number;
}

export interface SuggestedOffer {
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

export interface Filters {
  date_from?: string;
  date_to?: string;
  customer_key?: string;
  vendor_name?: string;
  product_name?: string;
  order_status?: string;
  payment_method?: string;
  payment_type?: string;
  payment_brand?: string;
  country_code?: string;
  import_id?: number;
  sales_status_scope?: 'completed_only' | 'all';
}
