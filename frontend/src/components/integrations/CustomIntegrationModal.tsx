import {
  CheckCircle2,
  LoaderCircle,
  Plus,
  Send,
  Trash2,
  XCircle,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { extractError } from '@/api/client';
import { integrationsApi } from '@/api/endpoints';
import { Modal } from '@/components/common/Modal';
import { cn } from '@/lib/utils';
import type {
  CustomIntegrationPayload,
  CustomIntegrationTestResult,
  IntegrationRow,
} from '@/types';

type PairRow = { id: string; key: string; value: string };
type RequestTab = 'params' | 'auth' | 'headers' | 'body';
type IntegrationDraft = Omit<
  CustomIntegrationPayload,
  'query_params' | 'headers' | 'body'
> & {
  secret: string;
  queryParams: PairRow[];
  headerRows: PairRow[];
  bodyText: string;
};

let rowSequence = 0;
const pairRow = (key = '', value = ''): PairRow => ({
  id: `request-row-${rowSequence += 1}`,
  key,
  value,
});

const pairsFromRecord = (value?: Record<string, string>): PairRow[] => {
  const rows = Object.entries(value ?? {}).map(([key, itemValue]) => pairRow(key, itemValue));
  return rows.length ? rows : [pairRow()];
};

const recordFromPairs = (rows: PairRow[]) =>
  Object.fromEntries(
    rows
      .map((row) => [row.key.trim(), row.value.trim()])
      .filter(([key]) => Boolean(key)),
  );

const EMPTY_DRAFT: IntegrationDraft = {
  display_name: '',
  description: '',
  base_url: '',
  category: 'developer',
  auth_type: 'none',
  auth_header: '',
  secret: '',
  preset: '',
  method: 'GET',
  endpoint_path: '',
  queryParams: [pairRow()],
  headerRows: [pairRow()],
  bodyText: '',
};

const METHOD_STYLES: Record<CustomIntegrationPayload['method'], string> = {
  GET: 'text-emerald-600',
  POST: 'text-amber-600',
  PUT: 'text-blue-600',
  PATCH: 'text-violet-600',
  DELETE: 'text-red-600',
};

export function CustomIntegrationModal({
  open,
  integration,
  preset,
  saving,
  onClose,
  onSave,
}: {
  open: boolean;
  integration: IntegrationRow | null;
  preset: IntegrationRow | null;
  saving: boolean;
  onClose: () => void;
  onSave: (payload: CustomIntegrationPayload) => void;
}) {
  const { t } = useTranslation(['pages', 'common']);
  const tEn = (key: string, options?: Record<string, unknown>) => t(key, { ...options, lng: 'en' });
  const [draft, setDraft] = useState<IntegrationDraft>(EMPTY_DRAFT);
  const [activeTab, setActiveTab] = useState<RequestTab>('params');
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<CustomIntegrationTestResult | null>(null);
  const [testedFingerprint, setTestedFingerprint] = useState('');
  const [requestError, setRequestError] = useState('');

  useEffect(() => {
    if (!open) return;
    const source = integration ?? preset;
    setDraft({
      display_name: source?.display_name ?? '',
      description: source?.description ?? '',
      base_url: source?.base_url ?? '',
      category: source?.category ?? 'developer',
      auth_type: source?.auth_type ?? 'none',
      auth_header: source?.auth_header ?? '',
      secret: '',
      preset: preset?.provider ?? integration?.preset ?? '',
      method: source?.method ?? 'GET',
      endpoint_path: source?.endpoint_path ?? '',
      queryParams: pairsFromRecord(source?.query_params),
      headerRows: pairsFromRecord(source?.headers),
      bodyText: source?.body == null ? '' : JSON.stringify(source.body, null, 2),
    });
    setActiveTab('params');
    setTestResult(null);
    setTestedFingerprint('');
    setRequestError('');
  }, [integration, open, preset]);

  const set = <K extends keyof IntegrationDraft>(key: K, value: IntegrationDraft[K]) => {
    setDraft((current) => ({ ...current, [key]: value }));
    setTestResult(null);
    setTestedFingerprint('');
    setRequestError('');
  };

  const buildPayload = (): CustomIntegrationPayload | null => {
    setRequestError('');
    if (!draft.display_name.trim() || !draft.base_url.trim()) {
      setRequestError(tEn('pages:integrations.custom.requiredFields'));
      return null;
    }
    let body: unknown | null = null;
    if (draft.bodyText.trim()) {
      try {
        body = JSON.parse(draft.bodyText);
      } catch {
        setActiveTab('body');
        setRequestError(tEn('pages:integrations.custom.invalidJson'));
        return null;
      }
    }
    return {
      display_name: draft.display_name.trim(),
      description: draft.description?.trim() || undefined,
      base_url: draft.base_url.trim(),
      category: draft.category,
      auth_type: draft.auth_type,
      auth_header: draft.auth_header?.trim() || undefined,
      secret: draft.secret || undefined,
      preset: draft.preset || undefined,
      method: draft.method,
      endpoint_path: draft.endpoint_path.trim(),
      query_params: recordFromPairs(draft.queryParams),
      headers: recordFromPairs(draft.headerRows),
      body,
    };
  };

  const fingerprint = (payload: CustomIntegrationPayload) => JSON.stringify({
    base_url: payload.base_url,
    auth_type: payload.auth_type,
    auth_header: payload.auth_header,
    secret: payload.secret,
    method: payload.method,
    endpoint_path: payload.endpoint_path,
    query_params: payload.query_params,
    headers: payload.headers,
    body: payload.body,
  });

  const testRequest = async () => {
    const payload = buildPayload();
    if (!payload) return;
    setTesting(true);
    setTestResult(null);
    setTestedFingerprint('');
    try {
      const result = await integrationsApi.testCustom({
        ...payload,
        provider: integration?.provider,
      });
      setTestResult(result);
      if (result.ok) setTestedFingerprint(fingerprint(payload));
    } catch (error) {
      setRequestError(extractError(error));
    } finally {
      setTesting(false);
    }
  };

  const currentPayload = buildPayloadForComparison(draft);
  const connectionVerified = Boolean(
    testResult?.ok
    && currentPayload
    && testedFingerprint === fingerprint(currentPayload),
  );

  return (
    <Modal
      open={open}
      title={integration
        ? tEn('pages:integrations.custom.editTitle')
        : tEn('pages:integrations.custom.addTitle')}
      onClose={onClose}
      panelClassName="max-w-6xl"
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const payload = buildPayload();
          if (!payload) return;
          if (!testResult?.ok || testedFingerprint !== fingerprint(payload)) {
            setRequestError(tEn('pages:integrations.custom.testRequired'));
            return;
          }
          onSave(payload);
        }}
      >
        <div className="grid gap-3 border-b border-card-border px-5 pb-5 md:grid-cols-[1fr_180px]">
          <Field label={tEn('pages:integrations.custom.name')}>
            <input
              className="input"
              required
              maxLength={100}
              value={draft.display_name}
              onChange={(event) => set('display_name', event.target.value)}
            />
          </Field>
          <Field label={tEn('pages:integrations.custom.category')}>
            <select
              className="input"
              value={draft.category}
              onChange={(event) => set('category', event.target.value)}
            >
              {['analytics', 'ecommerce', 'marketing', 'messaging', 'payments', 'productivity', 'developer'].map((category) => (
                <option key={category} value={category}>
                  {tEn(`pages:integrations.categories.${category}`)}
                </option>
              ))}
            </select>
          </Field>
          <div className="md:col-span-2">
            <Field label={tEn('pages:integrations.custom.description')}>
              <input
                className="input"
                maxLength={500}
                value={draft.description}
                onChange={(event) => set('description', event.target.value)}
              />
            </Field>
          </div>
        </div>

        <div className="space-y-4 p-5">
          <div className="flex flex-col overflow-hidden rounded-xl border border-card-border bg-card shadow-sm sm:flex-row">
            <select
              aria-label={tEn('pages:integrations.custom.method')}
              className={cn(
                'h-12 border-b border-card-border bg-surface px-4 text-sm font-extrabold outline-none sm:w-28 sm:border-b-0 sm:border-e',
                METHOD_STYLES[draft.method],
              )}
              value={draft.method}
              onChange={(event) => set('method', event.target.value as IntegrationDraft['method'])}
            >
              {Object.keys(METHOD_STYLES).map((method) => (
                <option key={method} value={method}>{method}</option>
              ))}
            </select>
            <input
              aria-label={tEn('pages:integrations.custom.baseUrl')}
              className="h-12 min-w-0 flex-1 border-b border-card-border bg-transparent px-4 font-mono text-sm outline-none placeholder:text-text-muted/60 sm:border-b-0 sm:border-e"
              dir="ltr"
              type="url"
              required
              placeholder="https://api.example.com/v1"
              value={draft.base_url}
              onChange={(event) => set('base_url', event.target.value)}
            />
            <input
              aria-label={tEn('pages:integrations.custom.endpointPath')}
              className="h-12 min-w-0 flex-1 bg-transparent px-4 font-mono text-sm outline-none placeholder:text-text-muted/60"
              dir="ltr"
              placeholder="/orders"
              value={draft.endpoint_path}
              onChange={(event) => set('endpoint_path', event.target.value)}
            />
            <button
              type="button"
              className="btn-primary m-1.5 min-w-28 justify-center"
              disabled={testing}
              onClick={() => void testRequest()}
            >
              {testing
                ? <LoaderCircle className="h-4 w-4 animate-spin" />
                : <Send className="h-4 w-4" />}
              {testing
                ? tEn('pages:integrations.custom.sending')
                : tEn('pages:integrations.custom.testApi')}
            </button>
          </div>

          <div className="grid min-h-[360px] gap-4 lg:grid-cols-[minmax(0,1.3fr)_minmax(320px,0.7fr)]">
            <section className="overflow-hidden rounded-2xl border border-card-border">
              <div className="flex overflow-x-auto border-b border-card-border bg-surface/60">
                {(['params', 'auth', 'headers', 'body'] as RequestTab[]).map((tab) => (
                  <button
                    key={tab}
                    type="button"
                    className={cn(
                      'relative min-w-24 px-4 py-3 text-xs font-semibold text-text-muted transition-colors',
                      activeTab === tab && 'bg-card text-primary after:absolute after:inset-x-3 after:bottom-0 after:h-0.5 after:bg-primary',
                    )}
                    onClick={() => setActiveTab(tab)}
                  >
                    {tEn(`pages:integrations.custom.tabs.${tab}`)}
                  </button>
                ))}
              </div>

              <div className="p-4">
                {activeTab === 'params' && (
                  <PairEditor
                    rows={draft.queryParams}
                    onChange={(rows) => set('queryParams', rows)}
                    addLabel={tEn('pages:integrations.custom.addParam')}
                    keyLabel={tEn('pages:integrations.custom.key')}
                    valueLabel={tEn('pages:integrations.custom.value')}
                  />
                )}
                {activeTab === 'headers' && (
                  <PairEditor
                    rows={draft.headerRows}
                    onChange={(rows) => set('headerRows', rows)}
                    addLabel={tEn('pages:integrations.custom.addHeader')}
                    keyLabel={tEn('pages:integrations.custom.key')}
                    valueLabel={tEn('pages:integrations.custom.value')}
                  />
                )}
                {activeTab === 'auth' && (
                  <div className="space-y-4">
                    <Field label={tEn('pages:integrations.custom.authType')}>
                      <select
                        className="input"
                        value={draft.auth_type}
                        onChange={(event) => set('auth_type', event.target.value as IntegrationDraft['auth_type'])}
                      >
                        {['none', 'bearer', 'api_key'].map((authType) => (
                          <option key={authType} value={authType}>
                            {tEn(`pages:integrations.auth.${authType}`)}
                          </option>
                        ))}
                      </select>
                    </Field>
                    {draft.auth_type !== 'none' && (
                      <div className="grid gap-3 sm:grid-cols-2">
                        <Field label={tEn('pages:integrations.custom.headerName')}>
                          <input
                            className="input"
                            dir="ltr"
                            placeholder={draft.auth_type === 'bearer' ? 'Authorization' : 'X-API-Key'}
                            value={draft.auth_header}
                            onChange={(event) => set('auth_header', event.target.value)}
                          />
                        </Field>
                        <Field
                          label={integration?.has_secret
                            ? tEn('pages:integrations.custom.replaceSecret')
                            : tEn('pages:integrations.custom.secret')}
                        >
                          <input
                            className="input"
                            dir="ltr"
                            type="password"
                            required={!integration?.has_secret}
                            autoComplete="new-password"
                            value={draft.secret}
                            onChange={(event) => set('secret', event.target.value)}
                          />
                        </Field>
                      </div>
                    )}
                    <p className="rounded-xl bg-primary-light/50 px-3 py-2 text-xs leading-5 text-text-muted">
                      {tEn('pages:integrations.custom.securityHint')}
                    </p>
                  </div>
                )}
                {activeTab === 'body' && (
                  <div className="space-y-2">
                    <p className="text-xs text-text-muted">
                      {tEn('pages:integrations.custom.bodyHint')}
                    </p>
                    <textarea
                      aria-label={tEn('pages:integrations.custom.tabs.body')}
                      className="input min-h-64 resize-y font-mono text-xs leading-6"
                      dir="ltr"
                      spellCheck={false}
                      placeholder={'{\n  "key": "value"\n}'}
                      value={draft.bodyText}
                      onChange={(event) => set('bodyText', event.target.value)}
                    />
                  </div>
                )}
              </div>
            </section>

            <ResponsePanel result={testResult} testing={testing} />
          </div>

          {requestError && (
            <p role="alert" className="rounded-xl bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950/30 dark:text-red-300">
              {requestError}
            </p>
          )}

          <div className="flex justify-end gap-2 border-t border-card-border pt-4">
            <div className="me-auto flex items-center gap-2 text-xs font-medium">
              {connectionVerified ? (
                <>
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  <span className="text-emerald-700 dark:text-emerald-400">
                    {tEn('pages:integrations.custom.connectionVerified')}
                  </span>
                </>
              ) : (
                <>
                  <XCircle className="h-4 w-4 text-amber-600" />
                  <span className="text-text-muted">
                    {tEn('pages:integrations.custom.testBeforeSave')}
                  </span>
                </>
              )}
            </div>
            <button type="button" className="btn-outline" onClick={onClose}>
              {tEn('common:actions.cancel')}
            </button>
            <button
              type="submit"
              className="btn-primary"
              disabled={saving || testing || !connectionVerified}
            >
              {saving ? tEn('common:states.loading') : tEn('common:actions.save')}
            </button>
          </div>
        </div>
      </form>
    </Modal>
  );
}

function buildPayloadForComparison(draft: IntegrationDraft): CustomIntegrationPayload | null {
  let body: unknown | null = null;
  if (draft.bodyText.trim()) {
    try {
      body = JSON.parse(draft.bodyText);
    } catch {
      return null;
    }
  }
  if (!draft.display_name.trim() || !draft.base_url.trim()) return null;
  return {
    display_name: draft.display_name.trim(),
    description: draft.description?.trim() || undefined,
    base_url: draft.base_url.trim(),
    category: draft.category,
    auth_type: draft.auth_type,
    auth_header: draft.auth_header?.trim() || undefined,
    secret: draft.secret || undefined,
    preset: draft.preset || undefined,
    method: draft.method,
    endpoint_path: draft.endpoint_path.trim(),
    query_params: recordFromPairs(draft.queryParams),
    headers: recordFromPairs(draft.headerRows),
    body,
  };
}

function ResponsePanel({
  result,
  testing,
}: {
  result: CustomIntegrationTestResult | null;
  testing: boolean;
}) {
  const { t } = useTranslation('pages');
  const tEn = (key: string, options?: Record<string, unknown>) => t(key, { ...options, lng: 'en' });
  const preview = result?.body_preview == null
    ? ''
    : typeof result.body_preview === 'string'
      ? result.body_preview
      : JSON.stringify(result.body_preview, null, 2);

  return (
    <section className="flex min-h-72 flex-col overflow-hidden rounded-2xl border border-card-border bg-surface/50">
      <div className="flex min-h-12 items-center justify-between gap-3 border-b border-card-border px-4">
        <h4 className="text-sm font-bold text-text-main">
          {tEn('integrations.custom.response')}
        </h4>
        {result && (
          <div className="flex items-center gap-2 text-xs">
            <span className={cn(
              'inline-flex items-center gap-1 font-bold',
              result.ok ? 'text-emerald-600' : 'text-red-600',
            )}>
              {result.ok
                ? <CheckCircle2 className="h-3.5 w-3.5" />
                : <XCircle className="h-3.5 w-3.5" />}
              {result.status_code ?? tEn('integrations.custom.failed')}
            </span>
            <span className="text-text-muted">{result.duration_ms} ms</span>
          </div>
        )}
      </div>
      <div className="flex flex-1 items-center justify-center p-4">
        {testing ? (
          <div className="text-center text-sm text-text-muted">
            <LoaderCircle className="mx-auto mb-2 h-6 w-6 animate-spin text-primary" />
            {tEn('integrations.custom.waitingResponse')}
          </div>
        ) : result ? (
          <div className="h-full w-full self-start">
            {result.content_type && (
              <p className="mb-2 text-[11px] text-text-muted">{result.content_type}</p>
            )}
            {result.error ? (
              <p className="rounded-lg bg-red-50 p-3 text-xs leading-5 text-red-700 dark:bg-red-950/30 dark:text-red-300">
                {result.error}
              </p>
            ) : (
              <pre className="max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-slate-950 p-3 text-start text-xs leading-5 text-slate-100" dir="ltr">
                {preview || tEn('integrations.custom.emptyResponse')}
              </pre>
            )}
            {result.truncated && (
              <p className="mt-2 text-[11px] text-amber-600">
                {tEn('integrations.custom.truncated')}
              </p>
            )}
          </div>
        ) : (
          <div className="max-w-56 text-center text-sm leading-6 text-text-muted">
            <Send className="mx-auto mb-3 h-7 w-7 text-primary/60" />
            {tEn('integrations.custom.responsePlaceholder')}
          </div>
        )}
      </div>
    </section>
  );
}

function PairEditor({
  rows,
  onChange,
  addLabel,
  keyLabel,
  valueLabel,
}: {
  rows: PairRow[];
  onChange: (rows: PairRow[]) => void;
  addLabel: string;
  keyLabel: string;
  valueLabel: string;
}) {
  const update = (id: string, field: 'key' | 'value', value: string) => {
    onChange(rows.map((row) => row.id === id ? { ...row, [field]: value } : row));
  };

  return (
    <div className="space-y-2">
      <div className="grid grid-cols-[1fr_1fr_36px] gap-2 px-1 text-[11px] font-medium text-text-muted">
        <span>{keyLabel}</span>
        <span>{valueLabel}</span>
        <span />
      </div>
      {rows.map((row) => (
        <div key={row.id} className="grid grid-cols-[1fr_1fr_36px] gap-2">
          <input
            aria-label={keyLabel}
            className="input font-mono text-xs"
            dir="ltr"
            value={row.key}
            onChange={(event) => update(row.id, 'key', event.target.value)}
          />
          <input
            aria-label={valueLabel}
            className="input font-mono text-xs"
            dir="ltr"
            value={row.value}
            onChange={(event) => update(row.id, 'value', event.target.value)}
          />
          <button
            type="button"
            className="flex items-center justify-center rounded-lg text-text-muted transition-colors hover:bg-red-50 hover:text-red-600"
            onClick={() => onChange(rows.length === 1 ? [pairRow()] : rows.filter((item) => item.id !== row.id))}
          >
            <Trash2 className="h-4 w-4" />
          </button>
        </div>
      ))}
      <button
        type="button"
        className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-xs font-semibold text-primary hover:bg-primary-light"
        onClick={() => onChange([...rows, pairRow()])}
      >
        <Plus className="h-3.5 w-3.5" />
        {addLabel}
      </button>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-xs font-medium text-text-main">{label}</span>
      {children}
    </label>
  );
}
