import { FileDown, FileText } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { SectionCard } from '@/components/common/Card';
import { FilterBar } from '@/components/common/FilterBar';
import { useExport } from '@/hooks/useExport';

const EXCEL_REPORTS = [
  { key: 'dashboard', path: 'dashboard/excel', file: 'bawsala-dashboard.xlsx' },
  { key: 'orders', path: 'orders/excel', file: 'bawsala-orders.xlsx' },
  { key: 'customers', path: 'customers/excel', file: 'bawsala-customers.xlsx' },
  { key: 'vendors', path: 'vendors/excel', file: 'bawsala-vendors.xlsx' },
  { key: 'products', path: 'products/excel', file: 'bawsala-products.xlsx' },
  { key: 'incomplete', path: 'incomplete-orders/excel', file: 'bawsala-incomplete.xlsx' },
  { key: 'quality', path: 'data-quality/excel', file: 'bawsala-quality.xlsx' },
];

export default function ReportsPage() {
  const { t } = useTranslation(['pages']);
  const { run, busy } = useExport();

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-extrabold text-text-main">{t('pages:reports.title')}</h2>
      <FilterBar />

      <SectionCard title={t('pages:reports.title')}>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {EXCEL_REPORTS.map((r) => (
            <button
              key={r.key}
              className="card flex items-center justify-between gap-3 p-4 text-right hover:border-primary hover:shadow-card-hover"
              disabled={busy}
              onClick={() => run(r.path, r.file)}
            >
              <div className="flex items-center gap-3">
                <div className="rounded-xl bg-success/10 p-2 text-success"><FileDown className="h-5 w-5" /></div>
                <span className="font-semibold text-text-main">{t(`pages:reports.${r.key}`)}</span>
              </div>
              <span className="text-xs text-text-muted">Excel</span>
            </button>
          ))}
          <button
            className="card flex items-center justify-between gap-3 p-4 text-right hover:border-primary hover:shadow-card-hover"
            disabled={busy}
            onClick={() => run('dashboard/pdf', 'bawsala-report.pdf')}
          >
            <div className="flex items-center gap-3">
              <div className="rounded-xl bg-danger/10 p-2 text-danger"><FileText className="h-5 w-5" /></div>
              <span className="font-semibold text-text-main">{t('pages:reports.dashboard')} (PDF)</span>
            </div>
            <span className="text-xs text-text-muted">PDF</span>
          </button>
        </div>
      </SectionCard>
    </div>
  );
}
