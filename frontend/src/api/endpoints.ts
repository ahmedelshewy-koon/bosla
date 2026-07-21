import { del, get, patch, post, postBlob } from '@/api/client';
import type {
  CountryRow,
  CustomerRow,
  DashboardKpis,
  Filters,
  GrowthMetric,
  ImportRow,
  IssueRow,
  OrderRow,
  Paginated,
  PaymentRow,
  ProductRow,
  StatusRow,
  SuggestionRow,
  SuggestionStatus,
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
    post<{ tokens: { access_token: string; refresh_token: string }; user: User }>('/auth/login', { email, password }),
  refresh: (refresh_token: string) => post<{ access_token: string; refresh_token: string }>('/auth/refresh', { refresh_token }),
  me: () => get<User>('/auth/me'),
  logout: () => post('/auth/logout'),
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
  alerts: (f: Filters) => get<DashboardAlerts>('/dashboard/alerts', clean(f)),
};

export interface DashboardAlerts {
  incomplete: Record<string, number | string | null>;
  data_quality: Record<string, number>;
  insights: { type: string; message_ar: string; message_en: string; value: number }[];
}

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
export const customersApi = {
  list: (f: Filters, segment?: string, inactivity_days?: number) => get<CustomerRow[]>('/customers', clean({ ...f, segment, inactivity_days })),
  rankings: (f: Filters, tab: string, limit?: number) => get<CustomerRow[]>('/customers/rankings', clean({ ...f, tab, limit })),
  detail: (key: string, f: Filters) => get<Record<string, unknown>>(`/customers/${encodeURIComponent(key)}`, clean(f)),
};

// ---- Vendors / Products / Payments ----
export const vendorsApi = {
  list: (f: Filters, limit?: number) => get<VendorRow[]>('/vendors', clean({ ...f, limit })),
  detail: (name: string, f: Filters) => get<Record<string, unknown>>(`/vendors/${encodeURIComponent(name)}`, clean(f)),
};
export const productsApi = {
  list: (f: Filters, limit?: number, order_by?: string) => get<ProductRow[]>('/products', clean({ ...f, limit, order_by })),
  detail: (name: string, f: Filters) => get<Record<string, unknown>>(`/products/${encodeURIComponent(name)}`, clean(f)),
};
export const paymentsApi = {
  summary: (f: Filters) => get<{ methods: PaymentRow[]; types: PaymentRow[]; brands: PaymentRow[] }>('/payments/summary', clean(f)),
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
};

// ---- Exports ----
export const exportsApi = {
  download: (path: string, f: Filters) => postBlob(`/exports/${path}`, clean(f)),
};

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
