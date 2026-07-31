import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Copy, Plus, RefreshCw, ShieldCheck, UsersRound, XCircle } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { extractError } from '@/api/client';
import { organizationUsersApi, type OrganizationUserRow, type StoreGrantInput } from '@/api/endpoints';
import { DataTable, Pagination, type Column } from '@/components/common/DataTable';
import { Modal } from '@/components/common/Modal';
import { useAuthStore } from '@/stores/auth';
import { useSelectedTenant } from '@/stores/tenantContext';

const storeRoles = ['viewer', 'analyst', 'admin'] as const;

export default function UsersPage() {
  const { i18n } = useTranslation();
  const ar = i18n.language.startsWith('ar');
  const devMode = import.meta.env.DEV;
  const user = useAuthStore((s) => s.user);
  const selection = useSelectedTenant(user);
  const organization = user?.organizations?.find((item) => item.id === selection?.organizationId);
  const canManage = user?.role === 'admin' || organization?.membership_role === 'admin';
  const qc = useQueryClient();
  const [page, setPage] = useState(1);
  const [q, setQ] = useState('');
  const [status, setStatus] = useState('');
  const [storeId, setStoreId] = useState('');
  const [dialog, setDialog] = useState<OrganizationUserRow | 'new' | null>(null);
  const [notice, setNotice] = useState<{ text: string; link?: string } | null>(null);

  const query = useQuery({
    queryKey: ['organization-users', organization?.id, page, q, status, storeId],
    enabled: !!organization && canManage,
    queryFn: () => organizationUsersApi.list(organization!.id, {
      page, page_size: 25, q: q || undefined, status: status || undefined,
      store_id: storeId ? Number(storeId) : undefined,
    }),
  });

  const resendMutation = useMutation({
    mutationFn: (invitationId: number) =>
      organizationUsersApi.resendInvitation(organization!.id, invitationId),
    onSuccess: (res) => {
      const fullLink = devMode && res.activation_link ? `${window.location.origin}${res.activation_link}` : undefined;
      setNotice({
        text: ar ? 'تم إعادة إرسال الدعوة بنجاح.' : 'Invitation re-sent successfully.',
        link: fullLink,
      });
      void qc.invalidateQueries({ queryKey: ['organization-users'] });
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (invitationId: number) =>
      organizationUsersApi.cancelInvitation(organization!.id, invitationId),
    onSuccess: () => {
      setNotice({ text: ar ? 'تم إلغاء الدعوة بنجاح.' : 'Invitation cancelled.' });
      void qc.invalidateQueries({ queryKey: ['organization-users'] });
    },
  });

  if (!organization) return <Empty text={ar ? 'اختر منظمة ومتجرًا أولًا.' : 'Select an organization and store first.'} />;
  if (!canManage) return <Empty text={ar ? 'هذه الصفحة متاحة لمدير المنظمة فقط.' : 'This page is available to organization administrators only.'} />;

  const getInviteBadge = (row: OrganizationUserRow) => {
    switch (row.invite_status) {
      case 'accepted':
        return <span className="rounded-full bg-emerald-500/10 px-2 py-0.5 text-xs font-semibold text-emerald-600">{ar ? 'مقبولة (مفعّل)' : 'Accepted'}</span>;
      case 'pending':
        return <span className="rounded-full bg-amber-500/10 px-2 py-0.5 text-xs font-semibold text-amber-600">{ar ? 'معلقة (Pending)' : 'Pending'}</span>;
      case 'expired':
        return <span className="rounded-full bg-rose-500/10 px-2 py-0.5 text-xs font-semibold text-rose-600">{ar ? 'منتهية الصلاحية' : 'Expired'}</span>;
      case 'cancelled':
        return <span className="rounded-full bg-slate-500/10 px-2 py-0.5 text-xs font-semibold text-slate-600">{ar ? 'ملغاة' : 'Cancelled'}</span>;
      case 'delivery_failed':
        return <span className="rounded-full bg-red-500/10 px-2 py-0.5 text-xs font-semibold text-red-600">{ar ? 'فشل التسليم' : 'Delivery failed'}</span>;
      case 'not_created':
        return <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-text-muted">{ar ? 'لم تُنشأ' : 'Not created'}</span>;
      default:
        return <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-text-muted">{row.invite_status}</span>;
    }
  };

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
    { key: 'invite_status', header: ar ? 'الدعوة' : 'Invite', render: (row) => getInviteBadge(row) },
    {
      key: 'actions',
      header: '',
      render: (row) => (
        <div className="flex items-center gap-1.5">
          <button className="btn-outline py-1 text-xs" onClick={() => setDialog(row)}>
            {ar ? 'إدارة الصلاحيات' : 'Manage permissions'}
          </button>
          {row.invitation_id && (row.invite_status === 'pending' || row.invite_status === 'expired' || row.invite_status === 'delivery_failed') && (
            <button
              className="btn-outline py-1 text-xs text-amber-600 hover:bg-amber-50"
              title={ar ? 'إعادة إرسال الدعوة' : 'Resend invitation'}
              onClick={() => resendMutation.mutate(row.invitation_id!)}
              disabled={resendMutation.isPending}
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          )}
          {row.invitation_id && row.invite_status === 'pending' && (
            <button
              className="btn-outline py-1 text-xs text-rose-600 hover:bg-rose-50"
              title={ar ? 'إلغاء الدعوة' : 'Cancel invitation'}
              onClick={() => cancelMutation.mutate(row.invitation_id!)}
              disabled={cancelMutation.isPending}
            >
              <XCircle className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-extrabold">{ar ? 'مستخدمو المنظمة والدعوات' : 'Organization Users & Invitations'}</h2>
          <p className="text-sm text-text-muted">{organization.name} · {ar ? 'صلاحيات متاجر ودعوات أمنة' : 'Secure invitations & store permissions'}</p>
        </div>
        <button className="btn-primary" onClick={() => setDialog('new')}>
          <Plus className="h-4 w-4" />{ar ? 'دعوة مستخدم' : 'Invite user'}
        </button>
      </div>

      {notice && (
        <div role="status" className="rounded-xl border border-primary/20 bg-primary/5 p-4 text-sm space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-primary">{notice.text}</span>
            <button className="text-xs text-text-muted underline" onClick={() => setNotice(null)}>
              {ar ? 'إغلاق' : 'Close'}
            </button>
          </div>
          {notice.link && (
            <div className="flex items-center gap-2 rounded-lg bg-card p-2 border border-border">
              <input readOnly value={notice.link} className="input text-xs w-full bg-transparent border-0" dir="ltr" />
              <button
                className="btn-outline py-1 text-xs flex items-center gap-1"
                onClick={() => {
                  navigator.clipboard.writeText(notice.link!);
                }}
              >
                <Copy className="h-3.5 w-3.5" />
                {ar ? 'نسخ' : 'Copy'}
              </button>
            </div>
          )}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <input className="input" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} placeholder={ar ? 'بحث بالاسم أو البريد' : 'Search name or email'} />
        <select className="input" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">{ar ? 'كل الحالات' : 'All statuses'}</option>
          <option value="active">{ar ? 'نشط' : 'Active'}</option>
          <option value="inactive">{ar ? 'غير نشط' : 'Inactive'}</option>
        </select>
        <select className="input" value={storeId} onChange={(e) => setStoreId(e.target.value)}>
          <option value="">{ar ? 'كل المتاجر' : 'All stores'}</option>
          {organization.stores?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
      </div>

      <DataTable columns={columns} rows={query.data?.items ?? []} loading={query.isLoading} />
      <Pagination page={page} pages={query.data?.pages ?? 1} total={query.data?.total ?? 0} onPage={setPage} />

      {dialog && (
        <UserDialog
          organizationId={organization.id}
          stores={organization.stores ?? []}
          user={dialog === 'new' ? null : dialog}
          ar={ar}
          onClose={() => setDialog(null)}
          onSaved={(msg, link) => {
            setDialog(null);
            setNotice({ text: msg, link });
            void qc.invalidateQueries({ queryKey: ['organization-users'] });
            void qc.invalidateQueries({ queryKey: ['auth'] });
          }}
        />
      )}
    </div>
  );
}

function UserDialog({ organizationId, stores, user, ar, onClose, onSaved }: {
  organizationId: number; stores: { id: number; name: string }[]; user: OrganizationUserRow | null;
  ar: boolean; onClose: () => void; onSaved: (message: string, link?: string) => void;
}) {
  const [name, setName] = useState(user?.name ?? '');
  const [email, setEmail] = useState(user?.email ?? '');
  const [organizationRole, setOrganizationRole] = useState<string>(user?.organization_role ?? 'viewer');
  const [active, setActive] = useState(user?.status !== 'inactive');
  const [quickStoreId, setQuickStoreId] = useState<number | ''>(stores[0]?.id ?? '');
  const [quickRole, setQuickRole] = useState<typeof storeRoles[number]>('viewer');
  const [grants, setGrants] = useState<Record<number, string>>(
    Object.fromEntries((user?.stores ?? []).filter((s) => s.is_active).map((s) => [s.store_id, s.role])),
  );
  const [error, setError] = useState('');
  const devMode = import.meta.env.DEV;

  type SaveResult = Awaited<ReturnType<typeof organizationUsersApi.create>>
    | Awaited<ReturnType<typeof organizationUsersApi.update>>;
  const save = useMutation<SaveResult, unknown, void>({
    mutationFn: () => {
      const storesPayload: StoreGrantInput[] = Object.entries(grants).filter(([, role]) => role).map(([id, role]) => ({ store_id: Number(id), role }));
      return user
        ? organizationUsersApi.update(organizationId, user.id, { organization_role: organizationRole, is_active: active, stores: storesPayload })
        : organizationUsersApi.create(organizationId, { name, email, organization_role: organizationRole, stores: storesPayload });
    },
    onSuccess: (result) => {
      if (!user) {
        const res = result as { activation_link?: string; invite_status?: string };
        const fullLink = devMode && res.activation_link ? `${window.location.origin}${res.activation_link}` : undefined;
        onSaved(
          ar ? 'تم إنشاء الدعوة وحفظ بيانات المستخدم بنجاح.' : 'User invited and permissions saved.',
          fullLink,
        );
      } else {
        onSaved(ar ? 'حُفظت الصلاحيات وإلغاء الجلسات المتأثرة.' : 'Permissions saved and affected sessions revoked.');
      }
    },
    onError: (e) => setError(extractError(e)),
  });

  return (
    <Modal open title={user ? (ar ? 'إدارة الصلاحيات' : 'Manage permissions') : (ar ? 'دعوة مستخدم جديد' : 'Invite new user')} onClose={onClose}>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        {!user && (
          <>
            <div>
              <label className="block text-xs font-semibold text-text-muted mb-1">{ar ? 'الاسم' : 'Name'}</label>
              <input required className="input w-full" value={name} onChange={(e) => setName(e.target.value)} placeholder={ar ? 'اسم المستخدم' : 'User name'} />
            </div>
            <div>
              <label className="block text-xs font-semibold text-text-muted mb-1">{ar ? 'البريد الإلكتروني' : 'Email'}</label>
              <input required type="email" dir="ltr" className="input w-full" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="user@example.com" />
            </div>
            <p className="text-xs text-text-muted italic bg-muted/30 p-2 rounded-lg">
              {ar ? 'سيصل رابط تفعيل آمن للمستخدم لضبط كلمة المرور الخاصة به دون حاجة لمعرفتها من قبل المدير.' : 'A secure activation link will be sent to the user to set their password.'}
            </p>
          </>
        )}

        <div>
          <label className="block text-xs font-semibold text-text-muted mb-1">{ar ? 'دور المنظمة' : 'Organization role'}</label>
          <select className="input w-full" value={organizationRole} onChange={(e) => setOrganizationRole(e.target.value)}>
            <option value="viewer">{ar ? 'عضو (Viewer)' : 'Member (Viewer)'}</option>
            <option value="admin">{ar ? 'مدير منظمة (Organization Admin)' : 'Organization Admin'}</option>
          </select>
        </div>

        <div className="space-y-2 border-t border-border pt-3">
          <div className="flex items-center justify-between gap-2">
            <b className="text-xs font-bold text-text-muted">{ar ? 'صلاحيات المتاجر' : 'Store permissions'}</b>
            {stores.length > 0 && (
              <button type="button" className="btn-outline py-1 text-xs" onClick={() => {
                if (quickStoreId) setGrants((current) => ({ ...current, [Number(quickStoreId)]: quickRole }));
              }}>
                {ar ? 'تعيين سريع' : 'Quick assign'}
              </button>
            )}
          </div>
          {stores.length > 0 && (
            <div className="flex flex-wrap gap-2 rounded-xl border border-border bg-surface/50 p-2">
              <select className="input py-1 text-xs" value={quickStoreId} onChange={(event) => setQuickStoreId(event.target.value ? Number(event.target.value) : '')}>
                <option value="">{ar ? 'اختر متجر' : 'Select store'}</option>
                {stores.map((store) => <option key={store.id} value={store.id}>{store.name}</option>)}
              </select>
              <select className="input py-1 text-xs" value={quickRole} onChange={(event) => setQuickRole(event.target.value as typeof storeRoles[number])}>
                {storeRoles.map((role) => <option key={role} value={role}>{role}</option>)}
              </select>
            </div>
          )}
          {stores.map((store) => (
            <label className="flex items-center justify-between gap-3 text-sm py-1" key={store.id}>
              <span>{store.name}</span>
              <select className="input py-1 text-xs" value={grants[store.id] ?? ''} onChange={(e) => setGrants({ ...grants, [store.id]: e.target.value })}>
                <option value="">{ar ? 'بدون وصول' : 'No access'}</option>
                {storeRoles.map((role) => <option key={role} value={role}>{role}</option>)}
              </select>
            </label>
          ))}
        </div>

        {user && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} />
            {ar ? 'عضوية نشطة' : 'Active membership'}
          </label>
        )}

        {error && <p className="text-xs font-medium text-danger">{error}</p>}

        <div className="flex justify-end gap-2 pt-2">
          <button type="button" className="btn-outline" onClick={onClose}>{ar ? 'إلغاء' : 'Cancel'}</button>
          <button className="btn-primary" disabled={save.isPending}>{ar ? 'حفظ وإرسال الدعوة' : 'Save & Invite'}</button>
        </div>
      </form>
    </Modal>
  );
}

function Empty({ text }: { text: string }) {
  return <div className="grid min-h-64 place-items-center text-center text-text-muted"><div><UsersRound className="mx-auto mb-3 h-10 w-10" /><ShieldCheck className="hidden" />{text}</div></div>;
}
