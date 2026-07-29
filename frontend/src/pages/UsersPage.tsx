import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Eye, KeyRound, Pencil, Plus, ShieldCheck, ShieldOff, UserCheck, UserX, UsersRound } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { usersApi, type AdminUserRow } from '@/api/endpoints';
import { extractError } from '@/api/client';
import { SectionCard } from '@/components/common/Card';
import { DataTable, Pagination, type Column } from '@/components/common/DataTable';
import { Modal } from '@/components/common/Modal';
import { useAuthStore } from '@/stores/auth';

const ROLES = ['admin', 'viewer'] as const;

type DialogState =
  | { kind: 'create' }
  | { kind: 'edit'; user: AdminUserRow }
  | { kind: 'reset'; user: AdminUserRow }
  | { kind: 'toggle-active'; user: AdminUserRow }
  | null;

type Banner = { tone: 'success' | 'error'; text: string } | null;

export default function UsersPage() {
  const { t, i18n } = useTranslation(['pages', 'common']);
  const qc = useQueryClient();
  const me = useAuthStore((s) => s.user);

  const [page, setPage] = useState(1);
  const [q, setQ] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [dialog, setDialog] = useState<DialogState>(null);
  const [banner, setBanner] = useState<Banner>(null);

  const query = useQuery({
    queryKey: ['users', page, q, roleFilter, statusFilter],
    queryFn: () =>
      usersApi.list({
        page,
        page_size: 25,
        q: q || undefined,
        role: roleFilter || undefined,
        is_active: statusFilter === '' ? undefined : statusFilter === 'active',
      }),
  });

  function done(messageKey: string) {
    setDialog(null);
    setBanner({ tone: 'success', text: t(`pages:users.${messageKey}`) });
    void qc.invalidateQueries({ queryKey: ['users'] });
  }

  function fail(error: unknown) {
    setBanner({ tone: 'error', text: extractError(error) });
  }

  const toggleActive = useMutation({
    mutationFn: (user: AdminUserRow) => usersApi.update(user.id, { is_active: !user.is_active }),
    onSuccess: () => done('updatedSuccess'),
    onError: (e) => {
      setDialog(null);
      fail(e);
    },
  });

  const revokeSessions = useMutation({
    mutationFn: (id: number) => usersApi.revokeSessions(id),
    onSuccess: () => done('revokedSuccess'),
    onError: fail,
  });

  const dateLocale = i18n.language.startsWith('ar') ? 'ar-SA' : 'en-GB';
  const users = query.data?.items ?? [];
  const activeUsers = query.data?.active_total ?? users.filter((user) => user.is_active).length;
  const adminUsers = query.data?.admin_total ?? users.filter((user) => user.role === 'admin').length;

  const columns: Column<AdminUserRow>[] = [
    { key: 'name', header: t('pages:users.name'), render: (u) => <span className="font-medium text-text-main">{u.name}</span> },
    { key: 'email', header: t('pages:users.email'), render: (u) => <span dir="ltr">{u.email}</span> },
    {
      key: 'role',
      header: t('pages:users.role'),
      render: (u) => (
        <span
          className={
            u.role === 'admin'
              ? 'inline-flex items-center gap-1.5 rounded-full bg-primary/10 px-2.5 py-1 text-xs font-semibold text-primary'
              : 'inline-flex items-center gap-1.5 rounded-full bg-slate-500/10 px-2.5 py-1 text-xs font-semibold text-text-muted'
          }
        >
          {u.role === 'admin' ? <ShieldCheck className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
          {t(`pages:users.roles.${u.role}`, { defaultValue: t('pages:users.roles.viewer') })}
        </span>
      ),
    },
    {
      key: 'is_active',
      header: t('pages:users.status'),
      align: 'center',
      render: (u) =>
        u.is_active ? (
          <span className="rounded-full bg-success/10 px-2.5 py-0.5 text-xs font-medium text-success">
            {t('pages:users.active')}
          </span>
        ) : (
          <span className="rounded-full bg-danger/10 px-2.5 py-0.5 text-xs font-medium text-danger">
            {t('pages:users.inactive')}
          </span>
        ),
    },
    {
      key: 'created_at',
      header: t('pages:users.created'),
      render: (u) => (u.created_at ? new Date(u.created_at).toLocaleDateString(dateLocale) : '—'),
    },
    {
      key: 'actions',
      header: t('pages:users.actions'),
      align: 'end',
      render: (u) => (
        <div className="flex items-center justify-end gap-1">
          <IconButton title={t('common:actions.edit')} onClick={() => setDialog({ kind: 'edit', user: u })}>
            <Pencil className="h-4 w-4" />
          </IconButton>
          <IconButton title={t('pages:users.resetPassword')} onClick={() => setDialog({ kind: 'reset', user: u })}>
            <KeyRound className="h-4 w-4" />
          </IconButton>
          <IconButton
            title={t('pages:users.revokeSessions')}
            onClick={() => revokeSessions.mutate(u.id)}
            disabled={revokeSessions.isPending}
          >
            <ShieldOff className="h-4 w-4" />
          </IconButton>
          {u.is_active ? (
            <IconButton
              title={t('pages:users.deactivate')}
              danger
              disabled={u.id === me?.id}
              onClick={() => setDialog({ kind: 'toggle-active', user: u })}
            >
              <UserX className="h-4 w-4" />
            </IconButton>
          ) : (
            <IconButton title={t('pages:users.activate')} onClick={() => toggleActive.mutate(u)}>
              <UserCheck className="h-4 w-4" />
            </IconButton>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-extrabold text-text-main">{t('pages:users.title')}</h2>
        <p className="mt-1 text-sm text-text-muted">{t('pages:users.subtitle')}</p>
      </div>

      {banner && (
        <div
          className={
            banner.tone === 'success'
              ? 'rounded-lg bg-success/10 px-3 py-2 text-sm text-success'
              : 'rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger'
          }
          role="status"
        >
          {banner.text}
        </div>
      )}

      <div className="grid gap-3 sm:grid-cols-3">
        <SummaryCard icon={<UsersRound className="h-5 w-5" />} label={t('pages:users.totalUsers')} value={query.data?.total ?? 0} />
        <SummaryCard icon={<UserCheck className="h-5 w-5" />} label={t('pages:users.activeUsers')} value={activeUsers} tone="success" />
        <SummaryCard icon={<ShieldCheck className="h-5 w-5" />} label={t('pages:users.adminUsers')} value={adminUsers} tone="primary" />
      </div>

      <SectionCard
        title={t('pages:users.listTitle')}
        action={
          <button className="btn-primary" onClick={() => setDialog({ kind: 'create' })}>
            <Plus className="h-4 w-4" /> {t('pages:users.addUser')}
          </button>
        }
      >
        <div className="mb-4 flex flex-wrap items-end gap-2">
          <div className="flex flex-col">
            <label className="mb-1 text-[11px] text-text-muted">{t('common:actions.search')}</label>
            <input
              className="input w-56 py-1.5"
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setPage(1);
              }}
              placeholder={t('pages:users.searchPlaceholder')}
            />
          </div>
          <div className="flex flex-col">
            <label className="mb-1 text-[11px] text-text-muted">{t('pages:users.role')}</label>
            <select
              className="input w-40 py-1.5"
              value={roleFilter}
              onChange={(e) => {
                setRoleFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">{t('pages:users.allRoles')}</option>
              {ROLES.map((r) => (
                <option key={r} value={r}>
                  {t(`pages:users.roles.${r}`)}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col">
            <label className="mb-1 text-[11px] text-text-muted">{t('pages:users.status')}</label>
            <select
              className="input w-40 py-1.5"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">{t('pages:users.allStatuses')}</option>
              <option value="active">{t('pages:users.active')}</option>
              <option value="inactive">{t('pages:users.inactive')}</option>
            </select>
          </div>
        </div>

        <DataTable columns={columns} rows={users} loading={query.isLoading} />
        <Pagination
          page={query.data?.page ?? page}
          pages={query.data?.pages ?? 1}
          total={query.data?.total ?? 0}
          onPage={setPage}
        />
      </SectionCard>

      {(dialog?.kind === 'create' || dialog?.kind === 'edit') && (
        <UserFormDialog
          user={dialog.kind === 'edit' ? dialog.user : null}
          onClose={() => setDialog(null)}
          onSaved={() => done(dialog.kind === 'edit' ? 'updatedSuccess' : 'createdSuccess')}
        />
      )}

      {dialog?.kind === 'reset' && (
        <ResetPasswordDialog user={dialog.user} onClose={() => setDialog(null)} onSaved={() => done('resetSuccess')} />
      )}

      {dialog?.kind === 'toggle-active' && (
        <Modal open title={t('pages:users.deactivate')} onClose={() => setDialog(null)}>
          <p className="mb-4 text-sm text-text-main">
            {t('pages:users.confirmDeactivate', { name: dialog.user.name })}
          </p>
          <div className="flex justify-end gap-2">
            <button className="btn-outline" onClick={() => setDialog(null)}>
              {t('common:actions.cancel')}
            </button>
            <button
              className="btn-primary bg-danger hover:bg-danger/90"
              disabled={toggleActive.isPending}
              onClick={() => toggleActive.mutate(dialog.user)}
            >
              {t('pages:users.deactivate')}
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}

function SummaryCard({
  icon,
  label,
  value,
  tone = 'neutral',
}: {
  icon: React.ReactNode;
  label: string;
  value: number;
  tone?: 'neutral' | 'success' | 'primary';
}) {
  const toneClass =
    tone === 'success'
      ? 'bg-success/10 text-success'
      : tone === 'primary'
        ? 'bg-primary/10 text-primary'
        : 'bg-slate-500/10 text-text-muted';

  return (
    <div className="flex items-center gap-3 rounded-2xl border border-card-border bg-card-bg p-4 shadow-sm">
      <div className={`grid h-10 w-10 place-items-center rounded-xl ${toneClass}`}>{icon}</div>
      <div>
        <p className="text-xs text-text-muted">{label}</p>
        <p className="text-xl font-extrabold text-text-main">{value}</p>
      </div>
    </div>
  );
}

function IconButton({
  title,
  onClick,
  children,
  danger,
  disabled,
}: {
  title: string;
  onClick: () => void;
  children: React.ReactNode;
  danger?: boolean;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      title={title}
      aria-label={title}
      disabled={disabled}
      className={
        'rounded-lg p-1.5 transition-colors disabled:cursor-not-allowed disabled:opacity-40 ' +
        (danger
          ? 'text-danger hover:bg-danger/10'
          : 'text-text-muted hover:bg-primary-light/60 hover:text-text-main')
      }
      onClick={(e) => {
        e.stopPropagation();
        onClick();
      }}
    >
      {children}
    </button>
  );
}

function FieldLabel({ children }: { children: React.ReactNode }) {
  return <label className="mb-1 block text-xs font-medium text-text-muted">{children}</label>;
}

function UserFormDialog({
  user,
  onClose,
  onSaved,
}: {
  user: AdminUserRow | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const { t } = useTranslation(['pages', 'common']);
  const me = useAuthStore((s) => s.user);
  const [name, setName] = useState(user?.name ?? '');
  const [email, setEmail] = useState(user?.email ?? '');
  const [role, setRole] = useState<string>(user?.role ?? 'viewer');
  const [isActive, setIsActive] = useState(user?.is_active ?? true);
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');

  const save = useMutation({
    mutationFn: () =>
      user
        ? usersApi.update(user.id, { name, email, role, is_active: isActive })
        : usersApi.create({ name, email, role, password, is_active: isActive }),
    onSuccess: onSaved,
    onError: (e) => setError(extractError(e)),
  });

  return (
    <Modal open title={user ? t('pages:users.editUser') : t('pages:users.addUser')} onClose={onClose}>
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          setError('');
          save.mutate();
        }}
      >
        <div>
          <FieldLabel>{t('pages:users.name')}</FieldLabel>
          <input className="input w-full" value={name} onChange={(e) => setName(e.target.value)} required />
        </div>
        <div>
          <FieldLabel>{t('pages:users.email')}</FieldLabel>
          <input
            className="input w-full"
            type="email"
            dir="ltr"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </div>
        <div>
          <FieldLabel>{t('pages:users.role')}</FieldLabel>
          <select className="input w-full" value={role} onChange={(e) => setRole(e.target.value)}>
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {t(`pages:users.roles.${r}`)}
              </option>
            ))}
          </select>
          <p className="mt-1 text-[11px] text-text-muted">
            {t(role === 'admin' ? 'pages:users.adminRoleHint' : 'pages:users.viewerRoleHint')}
          </p>
        </div>
        {!user && (
          <div>
            <FieldLabel>{t('pages:users.password')}</FieldLabel>
            <input
              className="input w-full"
              type="password"
              dir="ltr"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={8}
            />
            <p className="mt-1 text-[11px] text-text-muted">{t('pages:users.passwordHint')}</p>
          </div>
        )}
        <label className="flex items-center gap-2 text-sm text-text-main">
          <input
            type="checkbox"
            checked={isActive}
            disabled={user != null && user.id === me?.id}
            onChange={(e) => setIsActive(e.target.checked)}
          />
          {t('pages:users.active')}
        </label>

        {error && <div className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">{error}</div>}

        <div className="flex justify-end gap-2 pt-1">
          <button type="button" className="btn-outline" onClick={onClose}>
            {t('common:actions.cancel')}
          </button>
          <button type="submit" className="btn-primary" disabled={save.isPending}>
            {t('common:actions.save')}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function ResetPasswordDialog({
  user,
  onClose,
  onSaved,
}: {
  user: AdminUserRow;
  onClose: () => void;
  onSaved: () => void;
}) {
  const { t } = useTranslation(['pages', 'common']);
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');

  const reset = useMutation({
    mutationFn: () => usersApi.resetPassword(user.id, password),
    onSuccess: onSaved,
    onError: (e) => setError(extractError(e)),
  });

  return (
    <Modal open title={t('pages:users.resetPassword')} onClose={onClose}>
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          setError('');
          reset.mutate();
        }}
      >
        <p className="text-sm text-text-muted">
          {t('pages:users.resetPasswordFor', { name: user.name })}
        </p>
        <div>
          <FieldLabel>{t('pages:users.newPassword')}</FieldLabel>
          <input
            className="input w-full"
            type="password"
            dir="ltr"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={8}
          />
          <p className="mt-1 text-[11px] text-text-muted">{t('pages:users.passwordHint')}</p>
        </div>
        {error && <div className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">{error}</div>}
        <div className="flex justify-end gap-2 pt-1">
          <button type="button" className="btn-outline" onClick={onClose}>
            {t('common:actions.cancel')}
          </button>
          <button type="submit" className="btn-primary" disabled={reset.isPending}>
            {t('common:actions.save')}
          </button>
        </div>
      </form>
    </Modal>
  );
}
