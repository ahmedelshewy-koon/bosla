import { FileDown, FileText } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { useExport } from '@/hooks/useExport';

export function ExportButtons({
  excelPath,
  pdfPath,
  baseName,
}: {
  excelPath?: string;
  pdfPath?: string;
  baseName: string;
}) {
  const { t } = useTranslation();
  const { run, busy } = useExport();

  return (
    <div className="flex gap-2">
      {excelPath && (
        <button className="btn-outline" disabled={busy} onClick={() => run(excelPath, `${baseName}.xlsx`)}>
          <FileDown className="h-4 w-4" />
          {t('actions.exportExcel')}
        </button>
      )}
      {pdfPath && (
        <button className="btn-outline" disabled={busy} onClick={() => run(pdfPath, `${baseName}.pdf`)}>
          <FileText className="h-4 w-4" />
          {t('actions.exportPdf')}
        </button>
      )}
    </div>
  );
}
