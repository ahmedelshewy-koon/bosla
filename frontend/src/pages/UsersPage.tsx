import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, ShieldCheck, UsersRound } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { organizationUsersApi, type OrganizationUserRow, type StoreGrantInput } from '@/api/endpoints';
import { extractError } from '@/api/client';
import { DataTable, Pagination, type Column } from '@/components/common/DataTable';
import { Modal } from '@/components/common/Modal';
import { useAuthStore } from '@/stores/auth';
import { selectedTenantFor } from '@/stores/tenantContext';

const storeRoles = ['viewer', 'analyst', 'admin'] as const;

export default function UsersPage() {
  const { i18n } = useTranslation();
  const ar = i18n.language.startsWith('ar');
  const user = useAuthStore((s) => s.user);
  const selection = selectedTenantFor(user);
  const organization = user?.organizations?.find((item) => item.id === selection?.organizationId);
  const canManage = user?.role === 'admin' || organization?.membership_role === 'admin';
  const qc = useQueryClient();
  const [page, setPage] = useState(1);
  const [q, setQ] = useState('');
  const [status, setStatus] = useState('');
  const [storeId, setStoreId] = useState('');
  const [dialog, setDialog] = useState<OrganizationUserRow | 'new' | null>(null);
  const [notice, setNotice] = useState('');

  const query = useQuery({
    queryKey: ['organization-users', organization?.id, page, q, status, storeId],
    enabled: !!organization && canManage,
    queryFn: () => organizationUsersApi.list(organization!.id, {
      page, page_size: 25, q: q || undefined, status: status || undefined,
      store_id: storeId ? Number(storeId) : undefined,
    }),
  });

  if (!organization) return <Empty text={ar ? 'اختر منظمة ومتجرًا أولًا.' : 'Select an organization and store first.'} />;
  if (!canManage) return <Empty text={ar ? 'هذه الصفحة متاحة لمدير المنظمة فقط.' : 'This page is available to organization administrators only.'} />;

  const columns: Column<OrganizationUserRow>[] = [
    { key: 'name', header: ar ? 'الاسم' : 'Name', render: (row) => <b>{row.name}</b> },
    { key: 'email', header: ar ? 'البريد الإلكتروني' : 'Email', render: (row) => <span dir="ltr">{row.email}</span> },
    { key: 'status', header: ar ? 'الحالة' : 'Status', render: (row) => row.status === 'active' ? (ar ? 'نشط' : 'Active') : (ar ? 'غير نشط' : 'Inactive') },
    { key: 'admin_type', header: ar ? 'نوع الإدارة' : 'Admin type', render: (row) => row.admin_type.replace('_', ' ') },
    { key: 'stores', header: ar ? 'المتاجر والأدوار' : 'Stores & roles', render: (row) => (
      <div className="flex max-w-sm flex-wrap gap-1">
        {row.stores.filter((s) => s.is_active).map((s) => <span className="rounded-full bg-primary/10 px-2 py-1 text-xs" key={s.store_id}>{s.store_name}: {s.role}</span>)}
      </div>
    ) },
    { key: 'last_login_at', header: ar ? 'آخر دخول' : 'Last login', render: (row) => row.last_login_at ? new Date(row.last_login_at).toLocaleDateString(ar ? 'ar-EG' : 'en-GB') : '—' },
    { key: 'created_at', header: ar ? 'تاريخ الإضافة' : 'Created', render: (row) => new Date(row.created_at).toLocaleDateString(ar ? 'ar-EG' : 'en-GB') },
    { key: 'added_by', header: ar ? 'أضيف بواسطة' : 'Added by', render: (row) => row.added_by ?? '—' },
    { key: 'invite_status', header: ar ? 'الدعوة' : 'Invite', render: (row) => row.invite_status },
    { key: 'actions', header: '', render: (row) => <button className="btn-outline py-1" onClick={() => setDialog(row)}>{ar ? 'إدارة الصلاحيات' : 'Manage permissions'}</button> },
  ];

  return <div className="space-y-4">
    <div className="flex items-center justify-between">
      <div><h2 className="text-xl font-extrabold">{ar ? 'مستخدمو المنظمة' : 'Organization users'}</h2>
        <p className="text-sm text-text-muted">{organization.name} · {ar ? 'صلاحيات منفصلة لكل متجر' : 'Per-store access control'}</p></div>
      <button className="btn-primary" onClick={() => setDialog('new')}><Plus className="h-4 w-4" />{ar ? 'إضافة مستخدم' : 'Add user'}</button>
    </div>
    {notice && <div role="status" className="rounded-lg bg-primary/10 p-3 text-sm">{notice}</div>}
    <div className="flex flex-wrap gap-2">
      <input className="input" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} placeholder={ar ? 'بحث بالاسم أو البريد' : 'Search name or email'} />
      <select className="input" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">{ar ? 'كل الحالات' : 'All statuses'}</option><option value="active">{ar ? 'نشط' : 'Active'}</option><option value="inactive">{ar ? 'غير نشط' : 'Inactive'}</option></select>
      <select className="input" value={storeId} onChange={(e) => setStoreId(e.target.value)}><option value="">{ar ? 'كل المتاجر' : 'All stores'}</option>{organization.stores?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select>
    </div>
    <DataTable columns={columns} rows={query.data?.items ?? []} loading={query.isLoading} />
    <Pagination page={page} pages={query.data?.pages ?? 1} total={query.data?.total ?? 0} onPage={setPage} />
    {dialog && <UserDialog organizationId={organization.id} stores={organization.stores ?? []} user={dialog === 'new' ? null : dialog} ar={ar}
      onClose={() => setDialog(null)} onSaved={(message) => { setDialog(null); setNotice(message); void qc.invalidateQueries({ queryKey: ['organization-users'] }); void qc.invalidateQueries({ queryKey: ['auth'] }); }} />}
  </div>;
}

function UserDialog({ organizationId, stores, user, ar, onClose, onSaved }: {
  organizationId: number; stores: { id: number; name: string }[]; user: OrganizationUserRow | null;
  ar: boolean; onClose: () => void; onSaved: (message: string) => void;
}) {
  const [name, setName] = useState(user?.name ?? '');
  const [email, setEmail] = useState(user?.email ?? '');
  const [organizationRole, setOrganizationRole] = useState<string>(user?.organization_role ?? 'viewer');
  const [active, setActive] = useState(user?.status !== 'inactive');
  const [grants, setGrants] = useState<Record<number, string>>(
    Object.fromEntries((user?.stores ?? []).filter((s) => s.is_active).map((s) => [s.store_id, s.role])),
  );
  const [error, setError] = useState('');
  const save = useMutation<unknown, unknown, void>({
    mutationFn: () => {
      const storesPayload: StoreGrantInput[] = Object.entries(grants).filter(([, role]) => role).map(([id, role]) => ({ store_id: Number(id), role }));
      return user
        ? organizationUsersApi.update(organizationId, user.id, { organization_role: organizationRole, is_active: active, stores: storesPayload })
        : organizationUsersApi.create(organizationId, { name, email, organization_role: organizationRole, stores: storesPayload });
    },
    onSuccess: (result) => onSaved(!user && (result as { invite_status?: string }).invite_status === 'not_created'
      ? (ar ? 'أضيف حساب داخلي موقوف. لم تُنشأ دعوة ولم يُرسل بريد خارجي.' : 'Inactive internal account added. No invitation or external email was created.')
      : (ar ? 'حُفظت الصلاحيات وأُلغيت الجلسات القديمة.' : 'Permissions saved and prior sessions revoked.')),
    onError: (e) => setError(extractError(e)),
  });
  return <Modal open title={user ? (ar ? 'إدارة الصلاحيات' : 'Manage permissions') : (ar ? 'إضافة مستخدم' : 'Add user')} onClose={onClose}>
    <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      {!user && <><input required className="input w-full" value={name} onChange={(e) => setName(e.target.value)} placeholder={ar ? 'الاسم' : 'Name'} />
        <input required type="email" dir="ltr" className="input w-full" value={email} onChange={(e) => setEmail(e.target.value)} placeholder={ar ? 'البريد الإلكتروني' : 'Email'} /></>}
      <label className="block text-sm">{ar ? 'دور المنظمة' : 'Organization role'}<select className="input mt-1 w-full" value={organizationRole} onChange={(e) => setOrganizationRole(e.target.value)}><option value="viewer">{ar ? 'عضو' : 'Member'}</option><option value="admin">{ar ? 'مدير منظمة' : 'Organization admin'}</option></select></label>
      <div className="space-y-2"><b className="text-sm">{ar ? 'صلاحيات المتاجر' : 'Store permissions'}</b>{stores.map((store) => <label className="flex items-center justify-between gap-3" key={store.id}><span>{store.name}</span><select className="input py-1" value={grants[store.id] ?? ''} onChange={(e) => setGrants({ ...grants, [store.id]: e.target.value })}><option value="">{ar ? 'بدون وصول' : 'No access'}</option>{storeRoles.map((role) => <option key={role} value={role}>{role}</option>)}</select></label>)}</div>
      {user && <label className="flex gap-2"><input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} />{ar ? 'عضوية نشطة' : 'Active membership'}</label>}
      {error && <p className="text-sm text-danger">{error}</p>}
      <div className="flex justify-end gap-2"><button type="button" className="btn-outline" onClick={onClose}>{ar ? 'إلغاء' : 'Cancel'}</button><button className="btn-primary" disabled={save.isPending}>{ar ? 'حفظ' : 'Save'}</button></div>
    </form>
  </Modal>;
}

function Empty({ text }: { text: string }) {
  return <div className="grid min-h-64 place-items-center text-center text-text-muted"><div><UsersRound className="mx-auto mb-3 h-10 w-10" /><ShieldCheck className="hidden" />{text}</div></div>;
}
