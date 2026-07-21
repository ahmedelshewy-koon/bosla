import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { RefreshCw, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { importsApi } from '@/api/endpoints';
import { SectionCard } from '@/components/common/Card';
import { DataTable, Pagination } from '@/components/common/DataTable';
import { toast } from '@/components/common/Toast';
import { formatCurrency, formatDate } from '@/lib/utils';
import { useAuthStore } from '@/stores/auth';
import type { ImportRow } from '@/types';

function fileSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/** File-import log — the list of previously uploaded files with reprocess/delete. */
export function ImportsHistory({ title }: { title?: string }) {
  const { t } = useTranslation(['pages', 'common']);
  const qc = useQueryClient();
  const role = useAuthStore((s) => s.user?.role);
  const [page, setPage] = useState(1);

  const { data, isLoading } = useQuery({ queryKey: ['imports', page], queryFn: () => importsApi.list(page) });

  const reprocess = useMutation({
    mutationFn: (id: number) => importsApi.reprocess(id),
    onSuccess: () => { toast.success('تمت إعادة المعالجة'); void qc.invalidateQueries({ queryKey: ['imports'] }); },
    onError: () => toast.error('تعذرت إعادة المعالجة'),
  });
  const remove = useMutation({
    mutationFn: (id: number) => importsApi.remove(id),
    onSuccess: () => { toast.success('تم الحذف'); void qc.invalidateQueries({ queryKey: ['imports'] }); },
  });

  return (
    <SectionCard title={title ?? t('pages:imports.title')}>
      <DataTable<ImportRow>
        columns={[
          { key: 'original_filename', header: t('pages:imports.fileName') },
          { key: 'file_size', header: t('pages:imports.fileSize'), render: (r) => fileSize(r.file_size) },
          { key: 'sheet_name', header: t('pages:imports.sheet'), render: (r) => r.sheet_name ?? '—' },
          { key: 'created_at', header: t('pages:imports.importDate'), render: (r) => formatDate(r.created_at, true) },
          { key: 'row_count', header: t('pages:imports.rows'), align: 'center' },
          { key: 'issue_count', header: t('pages:imports.issues'), align: 'center' },
          { key: 'order_count', header: t('pages:imports.orders'), align: 'center' },
          { key: 'total_sales', header: t('pages:imports.sales'), align: 'end', render: (r) => formatCurrency(r.total_sales) },
          { key: 'status', header: t('pages:imports.status'), render: (r) => <span className="badge bg-primary-light text-primary">{r.status}</span> },
          {
            key: 'actions', header: '', align: 'end',
            render: (r) => role === 'admin' ? (
              <div className="flex gap-1">
                <button className="btn-ghost p-1.5" title={t('pages:imports.reprocess')} onClick={(e) => { e.stopPropagation(); reprocess.mutate(r.id); }}>
                  <RefreshCw className="h-4 w-4" />
                </button>
                <button className="btn-ghost p-1.5 text-danger" onClick={(e) => { e.stopPropagation(); if (confirm('حذف؟')) remove.mutate(r.id); }}>
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ) : null,
          },
        ]}
        rows={data?.items ?? []}
        loading={isLoading}
      />
      {data && <Pagination page={data.page} pages={data.pages} total={data.total} onPage={setPage} />}
    </SectionCard>
  );
}
