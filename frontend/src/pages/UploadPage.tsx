import { useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, FileSpreadsheet, Upload as UploadIcon } from 'lucide-react';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';

import { extractError } from '@/api/client';
import {
  importsApi,
  settingsApi,
  type MappingSuggestion,
  type PreviewResult,
  type UploadResult,
  type ValidationSummary,
} from '@/api/endpoints';
import { SectionCard } from '@/components/common/Card';
import { ImportsHistory } from '@/components/common/ImportsHistory';
import { SeverityBadge } from '@/components/common/StatusBadge';
import { toast } from '@/components/common/Toast';
import { cn } from '@/lib/utils';

const SYSTEM_FIELDS = [
  'created_at', 'order_number', 'order_status', 'user_name', 'vendor_name', 'product_name',
  'payment_method', 'payment_type', 'payment_brand', 'total', 'reference_number',
  'customer_id', 'customer_name', 'mobile', 'phone', 'brand_name', 'product_id',
  'coins_num', 'unit_price', 'cost_price', 'qty', 'cost_sold', 'profit',
];

const STEPS = ['file', 'sheet', 'preview', 'mapping', 'quality', 'confirm'] as const;
type Step = (typeof STEPS)[number];

export default function UploadPage() {
  const { t } = useTranslation(['pages', 'domain', 'common']);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);

  const [step, setStep] = useState<Step>('file');
  const [busy, setBusy] = useState(false);
  const [upload, setUpload] = useState<UploadResult | null>(null);
  const [sheet, setSheet] = useState<string>('');
  const [preview, setPreview] = useState<PreviewResult | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [totalMode, setTotalMode] = useState('auto');
  const [validation, setValidation] = useState<ValidationSummary | null>(null);

  async function handleFile(file: File) {
    setBusy(true);
    try {
      const res = await importsApi.upload(file);
      setUpload(res);
      if (res.sheets.length === 1) {
        setSheet(res.sheets[0].name);
        await loadPreview(res.import_id, res.sheets[0].name);
        setStep('preview');
      } else {
        setStep('sheet');
      }
    } catch (err) {
      toast.error(extractError(err));
    } finally {
      setBusy(false);
    }
  }

  async function loadPreview(importId: number, sheetName: string, headerRow?: number) {
    const res = await importsApi.preview(importId, { sheet_name: sheetName, header_row: headerRow, limit: 50 });
    setPreview(res);
    const auto: Record<string, string> = {};
    res.mapping.suggestions.forEach((s) => {
      if (s.system_field) auto[s.source_column] = s.system_field;
    });
    setMapping(auto);
  }

  async function runValidation() {
    if (!upload) return;
    setBusy(true);
    try {
      await importsApi.mapColumns(upload.import_id, {
        mapping, sheet_name: sheet, header_row: preview?.header_row_excel, settings: { total_calculation: totalMode },
      });
      const res = await importsApi.validate(upload.import_id);
      setValidation(res);
      setStep('quality');
    } catch (err) {
      toast.error(extractError(err));
    } finally {
      setBusy(false);
    }
  }

  async function confirm(action?: string) {
    if (!upload) return;
    setBusy(true);
    try {
      await importsApi.confirm(upload.import_id, action ?? (upload.duplicate ? 'force' : undefined));
      toast.success(t('pages:upload.success'));
      void qc.invalidateQueries({ queryKey: ['imports'] });
      setStep('confirm');
    } catch (err) {
      toast.error(extractError(err));
    } finally {
      setBusy(false);
    }
  }

  // Group selected fields → their source columns, to pinpoint duplicate mappings.
  const fieldToCols: Record<string, string[]> = {};
  for (const [col, field] of Object.entries(mapping)) {
    if (field && field !== '__ignore__') (fieldToCols[field] ??= []).push(col);
  }
  const duplicateGroups = Object.entries(fieldToCols).filter(([, cols]) => cols.length > 1);
  const duplicatedFieldSet = new Set(duplicateGroups.map(([field]) => field));

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <h2 className="text-xl font-extrabold text-text-main">{t('pages:upload.title')}</h2>

      <Stepper current={step} />

      {step === 'file' && (
        <SectionCard title={t('pages:upload.steps.file')}>
          <div
            className="flex cursor-pointer flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed border-card-border py-16 text-center hover:border-primary hover:bg-primary-light/30"
            onClick={() => fileInput.current?.click()}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              if (e.dataTransfer.files[0]) void handleFile(e.dataTransfer.files[0]);
            }}
          >
            <div className="rounded-full bg-primary-light p-4 text-primary">
              <UploadIcon className="h-8 w-8" />
            </div>
            <p className="font-medium text-text-main">{busy ? t('pages:upload.processing') : t('pages:upload.dropzone')}</p>
            <p className="text-xs text-text-muted">{t('pages:upload.accepted')}</p>
            <input
              ref={fileInput}
              type="file"
              accept=".xlsx,.xls,.csv"
              className="hidden"
              onChange={(e) => e.target.files?.[0] && handleFile(e.target.files[0])}
            />
          </div>
        </SectionCard>
      )}

      {step === 'sheet' && upload && (
        <SectionCard title={t('pages:upload.selectSheet')}>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {upload.sheets.map((s) => (
              <button
                key={s.name}
                className={cn('card flex items-center gap-3 p-4 text-right hover:border-primary', sheet === s.name && 'border-primary')}
                onClick={async () => {
                  setSheet(s.name);
                  setBusy(true);
                  await loadPreview(upload.import_id, s.name);
                  setBusy(false);
                  setStep('preview');
                }}
              >
                <FileSpreadsheet className="h-6 w-6 text-primary" />
                <div>
                  <div className="font-semibold text-text-main">{s.name}</div>
                  <div className="text-xs text-text-muted">{s.rows} صف · {s.cols} عمود</div>
                </div>
              </button>
            ))}
          </div>
        </SectionCard>
      )}

      {step === 'preview' && preview && (
        <SectionCard
          title={t('pages:upload.steps.preview')}
          action={<button className="btn-primary" onClick={() => setStep('mapping')}>{t('common:actions.next')}</button>}
        >
          <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
            <span className="badge bg-primary-light text-primary">
              {t('pages:upload.headerRow')}: {preview.header_row_excel}
            </span>
            <label className="flex items-center gap-2 text-xs text-text-muted">
              {t('pages:upload.changeHeaderRow')}:
              <input
                type="number"
                min={1}
                defaultValue={preview.header_row_excel}
                className="input w-20 py-1"
                onBlur={async (e) => {
                  if (upload) { setBusy(true); await loadPreview(upload.import_id, sheet, Number(e.target.value)); setBusy(false); }
                }}
              />
            </label>
            <span className="text-text-muted">إجمالي الصفوف: {preview.total_data_rows}</span>
          </div>
          <div className="max-h-96 overflow-auto rounded-xl border border-card-border">
            <table className="w-full text-right text-xs">
              <thead className="sticky top-0 bg-primary-light/60">
                <tr>
                  <th className="px-2 py-2 text-primary">#</th>
                  {preview.headers.map((h) => (
                    <th key={h} className="px-3 py-2 font-bold text-primary">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-card-border">
                {preview.rows.slice(0, 50).map((row, i) => (
                  <tr key={i}>
                    <td className="px-2 py-1.5 text-text-muted">{preview.excel_row_numbers[i]}</td>
                    {preview.headers.map((h) => (
                      <td key={h} className="px-3 py-1.5 text-text-main">{String(row[h] ?? '')}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </SectionCard>
      )}

      {step === 'mapping' && preview && (
        <SectionCard
          title={t('pages:upload.steps.mapping')}
          action={
            <button className="btn-primary" disabled={busy || duplicateGroups.length > 0} onClick={runValidation}>
              {t('pages:upload.runValidation')}
            </button>
          }
        >
          {duplicateGroups.length > 0 && (
            <div className="mb-3 rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">
              <p className="font-semibold">{t('pages:upload.duplicateWarning')}</p>
              <ul className="mt-1 list-disc pe-5">
                {duplicateGroups.map(([field, cols]) => (
                  <li key={field}>
                    <span className="font-medium">{t(`domain:fields.${field}`, { defaultValue: field })}</span>
                    {' → '}
                    {cols.join('، ')}
                  </li>
                ))}
              </ul>
              <p className="mt-1 text-xs">{t('pages:upload.duplicateFix')}</p>
            </div>
          )}
          <div className="mb-3 flex items-center gap-3 text-sm">
            <span className="text-text-muted">{t('domain:order.calculationMethod')}:</span>
            <select className="input w-56 py-1.5" value={totalMode} onChange={(e) => setTotalMode(e.target.value)}>
              <option value="auto">تلقائي</option>
              <option value="total_per_order">إجمالي لكل طلب</option>
              <option value="per_row">إجمالي لكل صف</option>
            </select>
          </div>
          <MappingTable
            suggestions={preview.mapping.suggestions}
            mapping={mapping}
            duplicatedFields={duplicatedFieldSet}
            onChange={(source, field) => setMapping((m) => ({ ...m, [source]: field }))}
          />
          <SaveTemplate mapping={mapping} />
        </SectionCard>
      )}

      {step === 'quality' && validation && (
        <SectionCard
          title={t('pages:upload.validationSummary')}
          action={
            <button className="btn-primary" disabled={busy} onClick={() => confirm()}>
              {t('pages:upload.confirmImport')}
            </button>
          }
        >
          {upload?.duplicate && <DuplicateBanner onAction={confirm} filename={upload.duplicate.filename} />}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Metric label={t('pages:upload.totalRows')} value={validation.total_rows} />
            <Metric label={t('pages:upload.validRows')} value={validation.valid_rows} tone="success" />
            <Metric label={t('pages:upload.distinctOrders')} value={validation.distinct_orders} />
            <Metric label={t('pages:upload.issues')} value={validation.issues_total} tone="danger" />
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {Object.entries(validation.issues_by_severity).map(([sev, count]) => (
              <span key={sev} className="flex items-center gap-2">
                <SeverityBadge severity={sev} /> <span className="text-sm text-text-muted">{count}</span>
              </span>
            ))}
          </div>
        </SectionCard>
      )}

      {step === 'confirm' && (
        <SectionCard title={t('pages:upload.steps.confirm')}>
          <div className="flex flex-col items-center gap-4 py-10 text-center">
            <CheckCircle2 className="h-14 w-14 text-success" />
            <p className="text-lg font-bold text-text-main">{t('pages:upload.success')}</p>
            <div className="flex gap-2">
              <button className="btn-primary" onClick={() => navigate('/dashboard')}>{t('nav.dashboard')}</button>
              <button className="btn-outline" onClick={() => navigate('/data-quality')}>{t('nav.dataQuality')}</button>
            </div>
          </div>
        </SectionCard>
      )}

      {/* File-import log — merged onto the upload page (section «سجل الملفات») */}
      <ImportsHistory title={t('pages:imports.title')} />
    </div>
  );
}

function Stepper({ current }: { current: Step }) {
  const { t } = useTranslation('pages');
  const idx = STEPS.indexOf(current);
  return (
    <div className="flex items-center gap-1 overflow-x-auto">
      {STEPS.map((s, i) => (
        <div key={s} className="flex items-center gap-1">
          <div
            className={cn(
              'flex items-center gap-2 rounded-full px-3 py-1.5 text-xs font-medium whitespace-nowrap',
              i === idx ? 'bg-primary text-white' : i < idx ? 'bg-success/15 text-success' : 'bg-card border border-card-border text-text-muted',
            )}
          >
            <span className="flex h-5 w-5 items-center justify-center rounded-full bg-white/20 text-[11px]">{i + 1}</span>
            {t(`upload.steps.${s}`)}
          </div>
          {i < STEPS.length - 1 && <div className="h-px w-4 bg-card-border" />}
        </div>
      ))}
    </div>
  );
}

function MappingTable({
  suggestions,
  mapping,
  duplicatedFields,
  onChange,
}: {
  suggestions: MappingSuggestion[];
  mapping: Record<string, string>;
  duplicatedFields: Set<string>;
  onChange: (source: string, field: string) => void;
}) {
  const { t } = useTranslation(['pages', 'domain']);
  return (
    <div className="overflow-x-auto rounded-xl border border-card-border">
      <table className="w-full text-right text-sm">
        <thead className="bg-primary-light/60">
          <tr>
            <th className="px-3 py-2 text-primary">{t('pages:upload.sourceColumn')}</th>
            <th className="px-3 py-2 text-primary">{t('pages:upload.sampleValues')}</th>
            <th className="px-3 py-2 text-primary">{t('pages:upload.systemField')}</th>
            <th className="px-3 py-2 text-primary">{t('pages:upload.confidence')}</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-card-border">
          {suggestions.map((s) => {
            const selected = mapping[s.source_column] ?? '__ignore__';
            const isDup = duplicatedFields.has(selected);
            return (
            <tr key={s.source_column} className={isDup ? 'bg-danger/5' : undefined}>
              <td className="px-3 py-2 font-medium text-text-main">
                {s.source_column}
                {s.required && <span className="ms-1 text-danger">*</span>}
              </td>
              <td className="px-3 py-2 text-xs text-text-muted">{s.sample_values.join('، ')}</td>
              <td className="px-3 py-2">
                <select
                  className={cn('input py-1', isDup && 'border-danger ring-1 ring-danger/40')}
                  value={selected}
                  onChange={(e) => onChange(s.source_column, e.target.value)}
                >
                  <option value="__ignore__">{t('pages:upload.ignore')}</option>
                  {SYSTEM_FIELDS.map((f) => (
                    <option key={f} value={f}>{t(`domain:fields.${f}`, { defaultValue: f })}</option>
                  ))}
                </select>
              </td>
              <td className="px-3 py-2">
                <ConfidencePill value={s.confidence} status={s.status} />
              </td>
            </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function ConfidencePill({ value, status }: { value: number; status: string }) {
  const color = status === 'matched' ? 'bg-success/10 text-success' : status === 'suggested' ? 'bg-warning/10 text-warning' : 'bg-zinc-400/15 text-zinc-500';
  return <span className={cn('badge', color)}>{Math.round(value * 100)}%</span>;
}

function SaveTemplate({ mapping }: { mapping: Record<string, string> }) {
  const { t } = useTranslation('pages');
  const [name, setName] = useState('');
  return (
    <div className="mt-3 flex items-center gap-2">
      <input className="input w-64 py-1.5" placeholder={t('upload.templateName')} value={name} onChange={(e) => setName(e.target.value)} />
      <button
        className="btn-outline"
        disabled={!name}
        onClick={async () => {
          try {
            await settingsApi.saveTemplate({ name, column_mapping: mapping });
            toast.success('تم حفظ القالب');
            setName('');
          } catch (e) {
            toast.error(extractError(e));
          }
        }}
      >
        {t('upload.saveTemplate')}
      </button>
    </div>
  );
}

function DuplicateBanner({ onAction, filename }: { onAction: (a: string) => void; filename: string }) {
  const { t } = useTranslation('pages');
  return (
    <div className="mb-4 rounded-xl border border-warning/30 bg-warning/10 p-4">
      <p className="mb-3 font-semibold text-text-main">{t('upload.duplicateTitle')}</p>
      <p className="mb-3 text-xs text-text-muted">{filename}</p>
      <div className="flex flex-wrap gap-2">
        <button className="btn-outline" onClick={() => onAction('cancel')}>{t('upload.duplicateActions.cancel')}</button>
        <button className="btn-outline" onClick={() => onAction('replace')}>{t('upload.duplicateActions.replace')}</button>
        <button className="btn-outline" onClick={() => onAction('merge')}>{t('upload.duplicateActions.merge')}</button>
        <button className="btn-primary" onClick={() => onAction('force')}>{t('upload.duplicateActions.force')}</button>
      </div>
    </div>
  );
}

function Metric({ label, value, tone }: { label: string; value: number; tone?: 'success' | 'danger' }) {
  const c = tone === 'success' ? 'text-success' : tone === 'danger' ? 'text-danger' : 'text-text-main';
  return (
    <div className="rounded-xl border border-card-border p-4 text-center">
      <div className="text-xs text-text-muted">{label}</div>
      <div className={cn('mt-1 text-2xl font-extrabold', c)}>{value.toLocaleString('ar-SA')}</div>
    </div>
  );
}
