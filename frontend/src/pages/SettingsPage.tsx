import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { settingsApi } from '@/api/endpoints';
import { SectionCard } from '@/components/common/Card';
import { toast } from '@/components/common/Toast';
import { TenantSettings } from '@/components/settings/TenantSettings';
import { useAuthStore } from '@/stores/auth';
import { useSelectedTenant } from '@/stores/tenantContext';

const STATUSES = ['COMPLETED', 'PENDING', 'PROCESSING', 'FAILED', 'CANCELLED', 'REFUNDED', 'UNKNOWN'];

export default function SettingsPage() {
  const { t } = useTranslation(['pages', 'domain', 'common']);
  const qc = useQueryClient();
  const user = useAuthStore((state) => state.user);
  const selection = useSelectedTenant(user);
  const organization = user?.organizations?.find((o) => o.id === selection?.organizationId);
  const store = organization?.stores?.find((s) => s.id === selection?.storeId);
  const isAdmin = user?.role === 'admin' || organization?.membership_role === 'admin' || store?.access_role === 'admin';

  const general = useQuery({ queryKey: ['settings'], queryFn: () => settingsApi.get() });
  const mappings = useQuery({ queryKey: ['status-mappings'], queryFn: () => settingsApi.statusMappings() });
  const templates = useQuery({ queryKey: ['mapping-templates'], queryFn: () => settingsApi.mappingTemplates() });
  const employees = useQuery({ queryKey: ['employees'], queryFn: () => settingsApi.employees() });

  const [original, setOriginal] = useState('');
  const [normalized, setNormalized] = useState('COMPLETED');
  const [employeeName, setEmployeeName] = useState('');

  const upsert = useMutation({
    mutationFn: () => settingsApi.upsertStatusMapping({ original_value: original, normalized_status: normalized }),
    onSuccess: () => { toast.success('تم الحفظ'); setOriginal(''); void qc.invalidateQueries({ queryKey: ['status-mappings'] }); },
  });
  const del = useMutation({
    mutationFn: (id: number) => settingsApi.deleteStatusMapping(id),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['status-mappings'] }),
  });
  const addEmployee = useMutation({
    mutationFn: () => settingsApi.addEmployee(employeeName),
    onSuccess: () => { toast.success('تم الحفظ'); setEmployeeName(''); void qc.invalidateQueries({ queryKey: ['employees'] }); },
  });
  const delEmployee = useMutation({
    mutationFn: (id: number) => settingsApi.deleteEmployee(id),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['employees'] }),
  });

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-extrabold text-text-main">{t('pages:settings.title')}</h2>
      {!isAdmin && (
        <div className="rounded-xl border border-primary/20 bg-primary-light/30 px-4 py-3 text-sm text-text-muted">
          {t('pages:users.readOnlyNotice')}
        </div>
      )}

      <TenantSettings />

      <SectionCard title={t('pages:settings.title')}>
        <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
          <Info label={t('pages:settings.currency')} value={String(general.data?.currency ?? 'SAR')} />
          <Info label={t('pages:settings.timezone')} value={String(general.data?.timezone ?? 'Asia/Riyadh')} />
          <Info label="Locale" value={String(general.data?.locale ?? 'ar')} />
        </div>
      </SectionCard>

      <SectionCard title={t('pages:settings.statusMapping')}>
        {isAdmin && <div className="mb-4 flex flex-wrap items-end gap-2">
          <div className="flex flex-col">
            <label className="mb-1 text-[11px] text-text-muted">{t('pages:settings.originalValue')}</label>
            <input className="input w-56 py-1.5" value={original} onChange={(e) => setOriginal(e.target.value)} placeholder="e.g. paid" />
          </div>
          <div className="flex flex-col">
            <label className="mb-1 text-[11px] text-text-muted">{t('pages:settings.normalizedStatus')}</label>
            <select className="input w-44 py-1.5" value={normalized} onChange={(e) => setNormalized(e.target.value)}>
              {STATUSES.map((s) => <option key={s} value={s}>{t(`domain:status.${s}`)}</option>)}
            </select>
          </div>
          <button className="btn-primary" disabled={!original || upsert.isPending} onClick={() => upsert.mutate()}>
            <Plus className="h-4 w-4" /> {t('pages:settings.addMapping')}
          </button>
        </div>}

        <div className="max-h-80 overflow-y-auto rounded-xl border border-card-border">
          <table className="w-full text-right text-sm">
            <thead className="sticky top-0 bg-primary-light/60">
              <tr>
                <th className="px-3 py-2 text-primary">{t('pages:settings.originalValue')}</th>
                <th className="px-3 py-2 text-primary">{t('pages:settings.normalizedStatus')}</th>
                {isAdmin && <th className="px-3 py-2"></th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-card-border">
              {(mappings.data ?? []).map((m) => (
                <tr key={m.id}>
                  <td className="px-3 py-2 text-text-main">{m.original_value}</td>
                  <td className="px-3 py-2 text-text-muted">{t(`domain:status.${m.normalized_status}`, { defaultValue: m.normalized_status })}</td>
                  {isAdmin && <td className="px-3 py-2 text-left">
                    <button className="btn-ghost p-1 text-danger" onClick={() => del.mutate(m.id)}><Trash2 className="h-4 w-4" /></button>
                  </td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SectionCard>

      <SectionCard title={t('pages:settings.mappingTemplates')}>
        {templates.data && templates.data.length > 0 ? (
          <ul className="space-y-2">
            {templates.data.map((tpl) => (
              <li key={tpl.id} className="flex items-center justify-between rounded-lg border border-card-border px-3 py-2 text-sm">
                <span className="font-medium text-text-main">{tpl.name}</span>
                <span className="text-xs text-text-muted">{Object.keys(tpl.column_mapping).length} عمود</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-text-muted">{t('common:states.empty')}</p>
        )}
      </SectionCard>

      <SectionCard title={t('pages:settings.employees')}>
        {isAdmin && <div className="mb-4 flex flex-wrap items-end gap-2">
          <div className="flex flex-col">
            <label className="mb-1 text-[11px] text-text-muted">{t('pages:settings.employeeName')}</label>
            <input className="input w-56 py-1.5" value={employeeName} onChange={(e) => setEmployeeName(e.target.value)} placeholder={t('pages:settings.employeeName')} />
          </div>
          <button className="btn-primary" disabled={!employeeName || addEmployee.isPending} onClick={() => addEmployee.mutate()}>
            <Plus className="h-4 w-4" /> {t('pages:settings.addEmployee')}
          </button>
        </div>}

        {employees.data && employees.data.length > 0 ? (
          <div className="max-h-80 overflow-y-auto rounded-xl border border-card-border">
            <table className="w-full text-right text-sm">
              <thead className="sticky top-0 bg-primary-light/60">
                <tr>
                  <th className="px-3 py-2 text-primary">{t('pages:settings.employeeName')}</th>
                  {isAdmin && <th className="px-3 py-2"></th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-card-border">
                {employees.data.map((e) => (
                  <tr key={e.id}>
                    <td className="px-3 py-2 text-text-main">{e.name}</td>
                    {isAdmin && <td className="px-3 py-2 text-left">
                      <button className="btn-ghost p-1 text-danger" onClick={() => delEmployee.mutate(e.id)}><Trash2 className="h-4 w-4" /></button>
                    </td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-sm text-text-muted">{t('common:states.empty')}</p>
        )}
      </SectionCard>
    </div>
  );
}

function Info({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-card-border p-3">
      <div className="text-xs text-text-muted">{label}</div>
      <div className="mt-1 font-semibold text-text-main">{value}</div>
    </div>
  );
}
