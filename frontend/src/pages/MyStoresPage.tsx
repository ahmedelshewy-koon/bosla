import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, Building2, Check, Pencil, Plus, Power, Store, Upload, Link2 } from 'lucide-react';
import { FormEvent, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';

import { extractError } from '@/api/client';
import { organizationUsersApi, tenantsApi } from '@/api/endpoints';
import { EmptyState, ErrorState } from '@/components/common/States';
import { toast } from '@/components/common/Toast';
import { cn } from '@/lib/utils';
import { useAuthStore } from '@/stores/auth';
import { useTenantContextStore } from '@/stores/tenantContext';
import type { TenantOrganization, TenantStore } from '@/types';

const PLATFORMS = ['ish7an', 'salla', 'zid', 'shopify', 'woocommerce', 'custom'] as const;
const COUNTRIES = ['SA', 'AE', 'EG', 'KW', 'QA', 'BH', 'OM', 'JO', 'MA'] as const;

type StoreForm = {
  name: string;
  slug: string;
  domain: string;
  platform: NonNullable<TenantStore['platform']>;
  country: string;
  currency: string;
  timezone: string;
  company_name: string;
  image_url: string;
  api_url: string;
};

const EMPTY_FORM: StoreForm = {
  name: '',
  slug: '',
  domain: '',
  platform: 'custom',
  country: 'SA',
  currency: 'SAR',
  timezone: 'Asia/Riyadh',
  company_name: '',
  image_url: '',
  api_url: '',
};

export default function MyStoresPage() {
  const { i18n } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const user = useAuthStore((state) => state.user);
  const refreshUser = useAuthStore((state) => state.refreshUser);
  const selectStore = useTenantContextStore((state) => state.select);
  const selection = useTenantContextStore((state) => user ? state.selectionsByUser[user.id] : undefined);
  const organizations = (user?.organizations ?? []).filter((organization) => organization.is_active);
  const storeQueries = useQueries({
    queries: organizations.map((organization) => ({
      queryKey: ['my-stores', organization.id],
      queryFn: () => tenantsApi.stores(organization.id),
    })),
  });
  const [editor, setEditor] = useState<{ organization: TenantOrganization; store?: TenantStore } | null>(null);
  const isGlobalAdmin = user?.role === 'admin';

  const rows = useMemo(
    () => organizations.flatMap((organization, index) =>
      (storeQueries[index]?.data ?? []).map((store) => ({ organization, store }))),
    [organizations, storeQueries],
  );
  const loading = storeQueries.some((query) => query.isLoading);
  const failed = storeQueries.some((query) => query.isError);

  const update = useMutation({
    mutationFn: ({ organizationId, storeId, body }: {
      organizationId: number;
      storeId: number;
      body: Parameters<typeof tenantsApi.updateStore>[2];
    }) => tenantsApi.updateStore(organizationId, storeId, body),
    onSuccess: async () => {
      await refreshUser();
      await queryClient.invalidateQueries({ queryKey: ['my-stores'] });
      toast.success(i18n.language.startsWith('ar') ? 'تم تحديث المتجر.' : 'Store updated.');
    },
    onError: (error) => toast.error(extractError(error)),
  });

  function choose(organization: TenantOrganization, store: TenantStore, destination = '/dashboard') {
    if (!user || !store.is_active) return;
    selectStore(user.id, { organizationId: organization.id, storeId: store.id });
    void queryClient.cancelQueries();
    void queryClient.resetQueries();
    navigate(destination);
  }

  const arabic = (i18n.language ?? 'en').startsWith('ar');
  return (
    <div className="space-y-5" dir={arabic ? 'rtl' : 'ltr'}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-extrabold text-text-main">{arabic ? 'متاجري' : 'My Stores'}</h2>
          <p className="mt-1 text-sm text-text-muted">
            {arabic ? 'أنشئ مساحات متاجر محلية وارفع ملفات Excel/CSV لكل متجر بشكل معزول.' : 'Create local store workspaces and upload isolated Excel/CSV data.'}
          </p>
        </div>
        {(isGlobalAdmin || organizations.some((organization) => organization.membership_role === 'admin')) && (
          <button className="btn-primary" onClick={() => {
            const organization = organizations.find((item) => item.id === selection?.organizationId)
              ?? organizations.find((item) => item.membership_role === 'admin')
              ?? (isGlobalAdmin ? organizations[0] : undefined);
            if (organization) setEditor({ organization });
          }}>
            <Plus className="h-4 w-4" /> {arabic ? 'إضافة متجر' : 'Add store'}
          </button>
        )}
      </div>

      <div className="rounded-2xl border border-primary/20 bg-primary/5 p-4 text-sm text-text-main">
        <strong>{arabic ? 'مصدر البيانات الحالي: Excel/CSV' : 'Current data source: Excel/CSV'}</strong>
        <span className="mx-2 text-text-muted">·</span>
        {arabic ? 'غير مربوط — الربط الخارجي سيكون متاحًا لاحقًا.' : 'Not connected — external connections will be available later.'}
      </div>

      {loading && <StoreSkeletons />}
      {failed && <ErrorState onRetry={() => void queryClient.invalidateQueries({ queryKey: ['my-stores'] })} />}
      {!loading && !failed && rows.length === 0 && (
        <EmptyState message={arabic ? 'لا توجد متاجر متاحة.' : 'No stores are available.'} icon={<Building2 className="h-10 w-10" />} />
      )}
      {!loading && !failed && rows.length > 0 && (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {rows.map(({ organization, store }) => {
            const isSelected = selection?.organizationId === organization.id && selection.storeId === store.id;
            const canManage = isGlobalAdmin || organization.membership_role === 'admin';
            return (
              <article key={`${organization.id}:${store.id}`} className={cn('card relative space-y-4 p-5', isSelected && 'border-primary ring-2 ring-primary/15', !store.is_active && 'opacity-70')}>
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary-light text-lg font-extrabold text-primary">
                      {store.name.trim().slice(0, 2).toUpperCase() || <Store />}
                    </div>
                    <div>
                      <h3 className="font-bold text-text-main">{store.name}</h3>
                      <p className="text-xs text-text-muted">{store.domain ?? (arabic ? 'بدون دومين' : 'No domain')}</p>
                    </div>
                  </div>
                  {isSelected && <span className="badge bg-success/10 text-success"><Check className="h-3 w-3" />{arabic ? 'محدد' : 'Selected'}</span>}
                </div>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <Datum label={arabic ? 'المنصة' : 'Platform'} value={store.platform ?? 'custom'} />
                  <Datum label={arabic ? 'الدولة والعملـة' : 'Country / currency'} value={`${store.country} · ${store.currency}`} />
                  <Datum label={arabic ? 'المنطقة الزمنية' : 'Timezone'} value={store.timezone} />
                  <Datum label={arabic ? 'الحالة' : 'Status'} value={store.is_active ? (arabic ? 'نشط' : 'Active') : (arabic ? 'غير نشط' : 'Inactive')} />
                  <Datum label={arabic ? 'الطلبات' : 'Orders'} value={String(store.order_count ?? 0)} />
                  <Datum label={arabic ? 'العملاء' : 'Customers'} value={String(store.customer_count ?? 0)} />
                  <Datum label={arabic ? 'آخر استيراد' : 'Last import'} value={store.last_import_at ? new Date(store.last_import_at).toLocaleDateString() : (arabic ? 'لم يتم الرفع بعد' : 'No upload yet')} />
                  <Datum label={arabic ? 'حالة الاستيراد' : 'Import status'} value={store.last_import_status ?? '—'} />
                </div>
                {!store.is_active && (
                  <p className="flex items-center gap-2 rounded-xl bg-warning/10 p-2 text-xs text-warning">
                    <AlertTriangle className="h-4 w-4" />{arabic ? 'المتجر غير نشط ولا يمكن اختياره أو رفع بيانات له.' : 'Inactive stores cannot be selected or receive uploads.'}
                  </p>
                )}
                <div className="flex flex-wrap gap-2">
                  <button className="btn-outline" disabled={!store.is_active || update.isPending} onClick={() => choose(organization, store)}>
                    <Check className="h-4 w-4" />{arabic ? 'اختيار المتجر' : 'Select'}
                  </button>
                  <button className="btn-outline" disabled={!store.is_active} onClick={() => navigate(`/integrations?organization=${organization.id}&store=${store.id}`)}>
                    <Link2 className="h-4 w-4" />{arabic ? 'ربط' : 'Link'}
                  </button>
                  <button className="btn-primary" disabled={!store.is_active || update.isPending} onClick={() => choose(organization, store, '/upload')}>
                    <Upload className="h-4 w-4" />{arabic ? 'رفع ملف' : 'Upload file'}
                  </button>
                  {canManage && (
                    <>
                      <button className="btn-outline" disabled={update.isPending} onClick={() => setEditor({ organization, store })}>
                        <Pencil className="h-4 w-4" />{arabic ? 'تعديل' : 'Edit'}
                      </button>
                      <button className="btn-outline" disabled={update.isPending} onClick={() => update.mutate({
                        organizationId: organization.id,
                        storeId: store.id,
                        body: { is_active: !store.is_active },
                      })}>
                        <Power className="h-4 w-4" />{store.is_active ? (arabic ? 'تعطيل' : 'Deactivate') : (arabic ? 'تفعيل' : 'Activate')}
                      </button>
                    </>
                  )}
                </div>
                {!canManage && <p className="text-xs text-text-muted">{arabic ? 'لا تملك صلاحية إدارة هذا المتجر.' : 'You do not have permission to manage this store.'}</p>}
              </article>
            );
          })}
        </div>
      )}

      {editor && <StoreEditor currentUserId={user?.id} context={editor} onClose={() => setEditor(null)} onSaved={async () => {
        setEditor(null);
        await refreshUser();
        await queryClient.invalidateQueries({ queryKey: ['my-stores'] });
      }} />}
    </div>
  );
}

function StoreEditor({ currentUserId, context, onClose, onSaved }: {
  currentUserId?: number;
  context: { organization: TenantOrganization; store?: TenantStore };
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const { i18n } = useTranslation();
  const arabic = (i18n.language ?? 'en').startsWith('ar');
  const existing = context.store;
  const [form, setForm] = useState<StoreForm>(existing ? {
    name: existing.name,
    slug: existing.slug,
    domain: existing.domain ?? '',
    platform: existing.platform ?? 'custom',
    country: existing.country ?? 'SA',
    currency: existing.currency,
    timezone: existing.timezone,
    company_name: (existing as any).company_name ?? '',
    image_url: (existing as any).image_url ?? '',
    api_url: (existing as any).api_url ?? '',
  } : EMPTY_FORM);
  const navigate = useNavigate();
  const [configureAfterSave, setConfigureAfterSave] = useState(false);
  const [memberUserIds, setMemberUserIds] = useState<number[]>([]);
  const memberQuery = useQuery({
    queryKey: ['organization-members', context.organization.id],
    enabled: !existing && !!context.organization.id,
    queryFn: () => organizationUsersApi.list(context.organization.id, { page: 1, page_size: 100 }),
  });
  const memberOptions = (memberQuery.data?.items ?? []).filter((item) => item.id !== currentUserId && item.status === 'active');

  const save = useMutation({
    mutationFn: () => existing
      ? tenantsApi.updateStore(context.organization.id, existing.id, { ...form, domain: form.domain || null, company_name: form.company_name || null, image_url: form.image_url || null, api_url: form.api_url || null })
      : tenantsApi.createStore(context.organization.id, { ...form, domain: form.domain || null, company_name: form.company_name || null, image_url: form.image_url || null, api_url: form.api_url || null, member_user_ids: memberUserIds }),
    onSuccess: async () => {
      toast.success(arabic ? 'تم حفظ المتجر.' : 'Store saved.');
      await onSaved();
    },
    onError: (error) => toast.error(extractError(error)),
  });
  function set<K extends keyof StoreForm>(key: K, value: StoreForm[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      const result = await save.mutateAsync();
      await onSaved();
      if (configureAfterSave && result && 'id' in result) {
        navigate(`/integrations?organization=${context.organization.id}&store=${(result as any).id}&provider=${form.platform}`);
      }
    } catch (e) {
      // errors are handled by mutation onError
    }
  }
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/50 p-4" role="dialog" aria-modal="true">
      <form className="card max-h-[90vh] w-full max-w-2xl space-y-4 overflow-auto p-6" onSubmit={submit}>
        <h3 className="text-xl font-bold text-text-main">{existing ? (arabic ? 'تعديل المتجر' : 'Edit store') : (arabic ? 'إضافة متجر' : 'Add store')}</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={arabic ? 'اسم المتجر' : 'Store name'} value={form.name} onChange={(value) => {
            set('name', value);
            if (!existing) set('slug', value.trim().toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''));
          }} />
          <Field label={arabic ? 'المعرّف' : 'Slug'} value={form.slug} onChange={(value) => set('slug', value)} dir="ltr" />
          <Field label={arabic ? 'الدومين' : 'Domain'} value={form.domain} onChange={(value) => set('domain', value)} dir="ltr" placeholder="shop.example.com" />
          <Select label={arabic ? 'المنصة' : 'Platform'} value={form.platform} options={PLATFORMS} onChange={(value) => set('platform', value as StoreForm['platform'])} />
          <Select label={arabic ? 'الدولة' : 'Country'} value={form.country} options={COUNTRIES} onChange={(value) => set('country', value)} />
          <Field label={arabic ? 'العملة (ISO)' : 'Currency (ISO)'} value={form.currency} onChange={(value) => set('currency', value.toUpperCase())} dir="ltr" />
          <Field label={arabic ? 'المنطقة الزمنية (IANA)' : 'Timezone (IANA)'} value={form.timezone} onChange={(value) => set('timezone', value)} dir="ltr" />
          <Field label={arabic ? 'اسم الشركة' : 'Company name'} value={form.company_name} onChange={(value) => set('company_name', value)} />
          <Field label={arabic ? 'رابط الصورة' : 'Image URL'} value={form.image_url} onChange={(value) => set('image_url', value)} dir="ltr" placeholder="https://..." />
          <Field label={arabic ? 'رابط API' : 'API URL'} value={form.api_url} onChange={(value) => set('api_url', value)} dir="ltr" placeholder="https://api.example.com" />
        </div>
        {!existing && (
          <div className="rounded-2xl border border-border bg-surface/60 p-3 space-y-3">
            <div>
              <p className="font-semibold text-text-main">{arabic ? 'إضافة مستخدمين لهذا المتجر' : 'Add users to this store'}</p>
              <p className="text-xs text-text-muted">{arabic ? 'اختر من المستخدمين الموجودين في المنظمة وسيتم منحهم وصولًا مباشرًا لهذا المتجر.' : 'Choose existing organization members and grant them direct access to this store.'}</p>
            </div>
            {memberQuery.isLoading ? (
              <p className="text-sm text-text-muted">{arabic ? 'جارٍ تحميل المستخدمين…' : 'Loading members…'}</p>
            ) : memberOptions.length === 0 ? (
              <p className="text-sm text-text-muted">{arabic ? 'لا توجد أعضاء متاحون في المنظمة حالياً.' : 'No organization members are available right now.'}</p>
            ) : (
              <div className="grid gap-2 sm:grid-cols-2">
                {memberOptions.map((member) => (
                  <label key={member.id} className="flex items-center gap-2 rounded-xl border border-border bg-white/70 px-2.5 py-2 text-sm">
                    <input type="checkbox" checked={memberUserIds.includes(member.id)} onChange={() => setMemberUserIds((current) => current.includes(member.id) ? current.filter((id) => id !== member.id) : [...current, member.id])} />
                    <span>{member.name}</span>
                  </label>
                ))}
              </div>
            )}
          </div>
        )}
        <p className="text-xs text-text-muted">{arabic ? 'يُنشئ هذا النموذج مساحة متجر محلية فقط، ولا يطلب أي مفاتيح أو بيانات اتصال.' : 'This creates a local workspace only. No keys, tokens, or connection details are requested.'}</p>
        <div className="flex items-center justify-between gap-4">
          <label className="flex items-center gap-2 text-sm text-text-muted">
            <input type="checkbox" className="form-checkbox" checked={configureAfterSave} onChange={(e) => setConfigureAfterSave(e.target.checked)} />
            <span>{arabic ? 'فتح صفحة التكامل بعد الحفظ' : 'Open Integrations after save'}</span>
          </label>
          <div className="flex justify-end gap-2">
            <button type="button" className="btn-outline" disabled={save.isPending} onClick={onClose}>{arabic ? 'إلغاء' : 'Cancel'}</button>
            <button type="submit" className="btn-primary" disabled={save.isPending || !form.name || !form.slug || !form.currency || !form.timezone}>{save.isPending ? (arabic ? 'جارٍ الحفظ…' : 'Saving…') : (arabic ? 'حفظ' : 'Save')}</button>
          </div>
        </div>
      </form>
    </div>
  );
}

function Field({ label, value, onChange, dir, placeholder }: { label: string; value: string; onChange: (value: string) => void; dir?: string; placeholder?: string }) {
  return <label className="space-y-1 text-sm text-text-muted"><span>{label}</span><input required className="input" value={value} dir={dir} placeholder={placeholder} onChange={(event) => onChange(event.target.value)} /></label>;
}

function Select({ label, value, options, onChange }: { label: string; value: string; options: readonly string[]; onChange: (value: string) => void }) {
  return <label className="space-y-1 text-sm text-text-muted"><span>{label}</span><select className="input" value={value} onChange={(event) => onChange(event.target.value)}>{options.map((option) => <option key={option} value={option}>{option}</option>)}</select></label>;
}

function Datum({ label, value }: { label: string; value: string }) {
  return <div className="rounded-xl bg-surface p-2"><span className="block text-text-muted">{label}</span><strong className="mt-0.5 block truncate text-text-main">{value}</strong></div>;
}

function StoreSkeletons() {
  return <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{Array.from({ length: 3 }).map((_, index) => <div key={index} className="skeleton h-80" />)}</div>;
}
