import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Building2, Pencil, Plus, Power, Shield, Store as StoreIcon } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { tenantsApi } from '@/api/endpoints';
import { SectionCard } from '@/components/common/Card';
import { useAuthStore } from '@/stores/auth';
import type { TenantMembership, TenantOrganization, TenantStore } from '@/types';

export function TenantSettings() {
  const { t } = useTranslation('pages');
  const queryClient = useQueryClient();
  const user = useAuthStore((state) => state.user);
  const organizations = useQuery({
    queryKey: ['tenant-organizations'],
    queryFn: tenantsApi.organizations,
  });
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const selected = organizations.data?.find((organization) => organization.id === selectedId) ?? null;

  useEffect(() => {
    if (!selectedId && organizations.data?.length) {
      setSelectedId(organizations.data[0].id);
    }
  }, [organizations.data, selectedId]);

  const refreshOrganizations = () => queryClient.invalidateQueries({ queryKey: ['tenant-organizations'] });
  const updateOrganization = useMutation({
    mutationFn: ({ id, body }: { id: number; body: { name?: string; slug?: string; is_active?: boolean } }) =>
      tenantsApi.updateOrganization(id, body),
    onSuccess: refreshOrganizations,
  });

  const editOrganization = (organization: TenantOrganization) => {
    const name = window.prompt(t('settings.tenants.organizationName'), organization.name);
    if (name === null) return;
    const slug = window.prompt(t('settings.tenants.slug'), organization.slug);
    if (slug === null) return;
    updateOrganization.mutate({ id: organization.id, body: { name, slug } });
  };

  const toggleOrganization = (organization: TenantOrganization) => {
    if (organization.is_active && !window.confirm(t('settings.tenants.confirmDeactivateOrganization'))) return;
    updateOrganization.mutate({ id: organization.id, body: { is_active: !organization.is_active } });
  };

  return (
    <SectionCard title={t('settings.tenants.title')}>
      <div className="space-y-5" data-testid="tenant-settings">
        <p className="text-sm text-text-muted">{t('settings.tenants.subtitle')}</p>
        {user?.role === 'admin' && <OrganizationCreateForm onCreated={refreshOrganizations} />}

        {organizations.isLoading && <StateText>{t('settings.tenants.loading')}</StateText>}
        {organizations.isError && <StateText tone="error">{t('settings.tenants.error')}</StateText>}
        {!organizations.isLoading && !organizations.isError && organizations.data?.length === 0 && (
          <StateText>{t('settings.tenants.emptyOrganizations')}</StateText>
        )}

        {!!organizations.data?.length && (
          <div className="grid gap-4 lg:grid-cols-[280px_1fr]">
            <div className="space-y-2">
              {organizations.data.map((organization) => {
                const canManage = user?.role === 'admin' || organization.membership_role === 'admin';
                return (
                  <div
                    key={organization.id}
                    className={`w-full rounded-xl border p-3 ${selectedId === organization.id ? 'border-primary bg-primary-light/30' : 'border-card-border'}`}
                  >
                    <button type="button" onClick={() => setSelectedId(organization.id)} className="w-full text-start">
                      <span className="flex items-center gap-2 font-semibold text-text-main">
                        <Building2 className="h-4 w-4" /> {organization.name}
                      </span>
                      <span className="mt-1 block text-xs text-text-muted">
                        {organization.slug} · {t(`settings.tenants.roles.${organization.membership_role}`)}
                      </span>
                      <span className={`mt-2 inline-block text-xs ${organization.is_active ? 'text-success' : 'text-danger'}`}>
                        {t(`settings.tenants.${organization.is_active ? 'active' : 'inactive'}`)}
                      </span>
                    </button>
                    {canManage && (
                      <div className="mt-2 flex gap-2">
                        <ActionButton label={t('settings.tenants.edit')} onClick={() => editOrganization(organization)} icon={<Pencil className="h-3.5 w-3.5" />} />
                        <ActionButton label={t(`settings.tenants.${organization.is_active ? 'deactivate' : 'activate'}`)} onClick={() => toggleOrganization(organization)} icon={<Power className="h-3.5 w-3.5" />} />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            {selected && (
              <div className="space-y-5">
                <StoreManagement organization={selected} />
                <MembershipManagement organization={selected} currentUserId={user?.id ?? 0} />
              </div>
            )}
          </div>
        )}
      </div>
    </SectionCard>
  );
}

function OrganizationCreateForm({ onCreated }: { onCreated: () => void }) {
  const { t } = useTranslation('pages');
  const [name, setName] = useState('');
  const [slug, setSlug] = useState('');
  const create = useMutation({
    mutationFn: () => tenantsApi.createOrganization({ name, slug }),
    onSuccess: () => {
      setName('');
      setSlug('');
      onCreated();
    },
  });
  return (
    <div className="flex flex-wrap items-end gap-2 rounded-xl border border-card-border p-3">
      <TenantInput label={t('settings.tenants.organizationName')} value={name} onChange={setName} />
      <TenantInput label={t('settings.tenants.slug')} value={slug} onChange={setSlug} dir="ltr" />
      <button className="btn-primary" disabled={!name || !slug || create.isPending} onClick={() => create.mutate()}>
        <Plus className="h-4 w-4" /> {t('settings.tenants.createOrganization')}
      </button>
      {create.isError && <span className="text-xs text-danger">{t('settings.tenants.saveError')}</span>}
    </div>
  );
}

function StoreManagement({ organization }: { organization: TenantOrganization }) {
  const { t } = useTranslation('pages');
  const queryClient = useQueryClient();
  const isGlobalAdmin = useAuthStore((state) => state.user?.role === 'admin');
  const canManage = isGlobalAdmin || organization.membership_role === 'admin';
  const enabled = organization.is_active;
  const stores = useQuery({
    queryKey: ['tenant-stores', organization.id],
    queryFn: () => tenantsApi.stores(organization.id),
    enabled,
  });
  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['tenant-stores', organization.id] });
  const update = useMutation({
    mutationFn: ({ storeId, body }: { storeId: number; body: Partial<TenantStore> }) =>
      tenantsApi.updateStore(organization.id, storeId, body),
    onSuccess: invalidate,
  });
  const edit = (store: TenantStore) => {
    const name = window.prompt(t('settings.tenants.storeName'), store.name);
    if (name === null) return;
    const slug = window.prompt(t('settings.tenants.slug'), store.slug);
    if (slug === null) return;
    update.mutate({ storeId: store.id, body: { name, slug } });
  };
  const toggle = (store: TenantStore) => {
    if (store.is_active && !window.confirm(t('settings.tenants.confirmDeactivateStore'))) return;
    update.mutate({ storeId: store.id, body: { is_active: !store.is_active } });
  };

  return (
    <div>
      <h3 className="mb-2 flex items-center gap-2 font-bold text-text-main"><StoreIcon className="h-4 w-4" />{t('settings.tenants.stores')}</h3>
      {!enabled && <StateText>{t('settings.tenants.inactiveOrganizationNotice')}</StateText>}
      {enabled && canManage && <StoreCreateForm organizationId={organization.id} onCreated={invalidate} />}
      {stores.isLoading && <StateText>{t('settings.tenants.loading')}</StateText>}
      {stores.isError && <StateText tone="error">{t('settings.tenants.error')}</StateText>}
      {enabled && !stores.isLoading && stores.data?.length === 0 && <StateText>{t('settings.tenants.emptyStores')}</StateText>}
      <div className="mt-2 space-y-2">
        {stores.data?.map((store) => (
          <div key={store.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-card-border p-3 text-sm">
            <div>
              <div className="font-semibold text-text-main">{store.name}</div>
              <div className="text-xs text-text-muted" dir="ltr">{store.slug} · {store.timezone} · {store.currency}</div>
            </div>
            <div className="flex items-center gap-2">
              <span className={store.is_active ? 'text-success' : 'text-danger'}>{t(`settings.tenants.${store.is_active ? 'active' : 'inactive'}`)}</span>
              {canManage && <>
                <ActionButton label={t('settings.tenants.edit')} onClick={() => edit(store)} icon={<Pencil className="h-3.5 w-3.5" />} />
                <ActionButton label={t(`settings.tenants.${store.is_active ? 'deactivate' : 'activate'}`)} onClick={() => toggle(store)} icon={<Power className="h-3.5 w-3.5" />} />
              </>}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function StoreCreateForm({ organizationId, onCreated }: { organizationId: number; onCreated: () => void }) {
  const { t } = useTranslation('pages');
  const [name, setName] = useState('');
  const [slug, setSlug] = useState('');
  const [domain, setDomain] = useState('');
  const [timezone, setTimezone] = useState('Africa/Cairo');
  const [currency, setCurrency] = useState('EGP');
  const create = useMutation({
    mutationFn: () => tenantsApi.createStore(organizationId, { name, slug, domain: domain || null, timezone, currency }),
    onSuccess: () => {
      setName('');
      setSlug('');
      setDomain('');
      onCreated();
    },
  });
  return (
    <div className="mb-3 grid gap-2 rounded-xl border border-card-border p-3 sm:grid-cols-2 xl:grid-cols-3">
      <TenantInput label={t('settings.tenants.storeName')} value={name} onChange={setName} />
      <TenantInput label={t('settings.tenants.slug')} value={slug} onChange={setSlug} dir="ltr" />
      <TenantInput label={t('settings.tenants.domain')} value={domain} onChange={setDomain} dir="ltr" />
      <TenantInput label={t('settings.tenants.timezone')} value={timezone} onChange={setTimezone} dir="ltr" />
      <TenantInput label={t('settings.tenants.currency')} value={currency} onChange={setCurrency} dir="ltr" />
      <button className="btn-primary self-end" disabled={!name || !slug || !timezone || !currency || create.isPending} onClick={() => create.mutate()}>
        <Plus className="h-4 w-4" /> {t('settings.tenants.createStore')}
      </button>
      {create.isError && <span className="text-xs text-danger">{t('settings.tenants.saveError')}</span>}
    </div>
  );
}

function MembershipManagement({ organization, currentUserId }: { organization: TenantOrganization; currentUserId: number }) {
  const { t } = useTranslation('pages');
  const queryClient = useQueryClient();
  const isGlobalAdmin = useAuthStore((state) => state.user?.role === 'admin');
  const canManage = (isGlobalAdmin || organization.membership_role === 'admin') && organization.is_active;
  const memberships = useQuery({
    queryKey: ['tenant-memberships', organization.id],
    queryFn: () => tenantsApi.memberships(organization.id),
    enabled: canManage,
  });
  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['tenant-memberships', organization.id] });
  const update = useMutation({
    mutationFn: ({ membership, body }: { membership: TenantMembership; body: { role?: 'admin' | 'viewer'; is_active?: boolean } }) =>
      tenantsApi.updateMembership(organization.id, membership.id, body),
    onSuccess: invalidate,
  });
  if (!canManage) return null;
  return (
    <div>
      <h3 className="mb-2 flex items-center gap-2 font-bold text-text-main"><Shield className="h-4 w-4" />{t('settings.tenants.memberships')}</h3>
      <MembershipCreateForm organizationId={organization.id} onCreated={invalidate} />
      {memberships.isLoading && <StateText>{t('settings.tenants.loading')}</StateText>}
      {memberships.isError && <StateText tone="error">{t('settings.tenants.error')}</StateText>}
      {!memberships.isLoading && memberships.data?.length === 0 && <StateText>{t('settings.tenants.emptyMemberships')}</StateText>}
      <div className="mt-2 space-y-2">
        {memberships.data?.map((membership) => (
          <div key={membership.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-card-border p-3 text-sm">
            <div>
              <div className="font-semibold text-text-main">{membership.user_name}</div>
              <div className="text-xs text-text-muted" dir="ltr">{membership.user_email}</div>
            </div>
            <div className="flex items-center gap-2">
              <select
                aria-label={t('settings.tenants.role')}
                className="input py-1"
                value={membership.role}
                disabled={membership.user_id === currentUserId || update.isPending}
                onChange={(event) => update.mutate({ membership, body: { role: event.target.value as 'admin' | 'viewer' } })}
              >
                <option value="admin">{t('settings.tenants.roles.admin')}</option>
                <option value="viewer">{t('settings.tenants.roles.viewer')}</option>
              </select>
              <ActionButton
                label={t(`settings.tenants.${membership.is_active ? 'deactivate' : 'activate'}`)}
                onClick={() => {
                  if (membership.is_active && !window.confirm(t('settings.tenants.confirmDeactivateMembership'))) return;
                  update.mutate({ membership, body: { is_active: !membership.is_active } });
                }}
                icon={<Power className="h-3.5 w-3.5" />}
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function MembershipCreateForm({ organizationId, onCreated }: { organizationId: number; onCreated: () => void }) {
  const { t } = useTranslation('pages');
  const [userId, setUserId] = useState('');
  const [role, setRole] = useState<'admin' | 'viewer'>('viewer');
  const create = useMutation({
    mutationFn: () => tenantsApi.addMembership(organizationId, { user_id: Number(userId), role }),
    onSuccess: () => {
      setUserId('');
      setRole('viewer');
      onCreated();
    },
  });
  return (
    <div className="flex flex-wrap items-end gap-2 rounded-xl border border-card-border p-3">
      <TenantInput label={t('settings.tenants.userId')} value={userId} onChange={setUserId} dir="ltr" />
      <label className="flex flex-col text-xs text-text-muted">
        {t('settings.tenants.role')}
        <select className="input mt-1 py-1.5" value={role} onChange={(event) => setRole(event.target.value as 'admin' | 'viewer')}>
          <option value="viewer">{t('settings.tenants.roles.viewer')}</option>
          <option value="admin">{t('settings.tenants.roles.admin')}</option>
        </select>
      </label>
      <button className="btn-primary" disabled={!userId || create.isPending} onClick={() => create.mutate()}>
        <Plus className="h-4 w-4" /> {t('settings.tenants.addMembership')}
      </button>
      {create.isError && <span className="text-xs text-danger">{t('settings.tenants.saveError')}</span>}
    </div>
  );
}

function TenantInput({ label, value, onChange, dir }: { label: string; value: string; onChange: (value: string) => void; dir?: 'ltr' | 'rtl' }) {
  return (
    <label className="flex flex-col text-xs text-text-muted">
      {label}
      <input className="input mt-1 py-1.5" value={value} dir={dir} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

function ActionButton({ label, onClick, icon }: { label: string; onClick: () => void; icon: React.ReactNode }) {
  return <button type="button" className="btn-ghost inline-flex items-center gap-1 px-2 py-1 text-xs" onClick={onClick}>{icon}{label}</button>;
}

function StateText({ children, tone }: { children: React.ReactNode; tone?: 'error' }) {
  return <p className={`rounded-lg border border-card-border p-3 text-sm ${tone === 'error' ? 'text-danger' : 'text-text-muted'}`}>{children}</p>;
}
