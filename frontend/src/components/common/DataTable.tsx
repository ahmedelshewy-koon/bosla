import { useTranslation } from 'react-i18next';

import { cn } from '@/lib/utils';
import { EmptyState, TableSkeleton } from '@/components/common/States';

export interface Column<T> {
  key: string;
  header: string;
  align?: 'start' | 'center' | 'end';
  render?: (row: T) => React.ReactNode;
  className?: string;
}

export function DataTable<T extends { id?: number | string }>({
  columns,
  rows,
  loading,
  onRowClick,
  emptyMessage,
  stickyHeader = true,
}: {
  columns: Column<T>[];
  rows: T[];
  loading?: boolean;
  onRowClick?: (row: T) => void;
  emptyMessage?: string;
  stickyHeader?: boolean;
}) {
  if (loading) return <TableSkeleton />;
  if (!rows.length) return <EmptyState message={emptyMessage} />;

  return (
    <div className="overflow-x-auto rounded-xl border border-card-border">
      <table className="w-full min-w-full border-collapse text-right">
        <thead className={cn('bg-primary-light/60', stickyHeader && 'sticky top-0 z-10')}>
          <tr>
            {columns.map((c) => (
              <th
                key={c.key}
                className={cn(
                  'px-4 py-3 text-xs font-bold text-primary',
                  c.align === 'center' && 'text-center',
                  c.align === 'end' && 'text-left',
                )}
              >
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-card-border">
          {rows.map((row, i) => (
            <tr
              key={row.id ?? i}
              className={cn(
                'transition-colors hover:bg-primary-light/40',
                onRowClick && 'cursor-pointer',
              )}
              onClick={() => onRowClick?.(row)}
            >
              {columns.map((c) => (
                <td
                  key={c.key}
                  className={cn(
                    'table-cell',
                    c.align === 'center' && 'text-center',
                    c.align === 'end' && 'text-left',
                    c.className,
                  )}
                >
                  {c.render ? c.render(row) : String((row as Record<string, unknown>)[c.key] ?? '—')}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Pagination({
  page,
  pages,
  total,
  onPage,
}: {
  page: number;
  pages: number;
  total: number;
  onPage: (p: number) => void;
}) {
  const { t } = useTranslation();
  if (pages <= 1) return null;
  return (
    <div className="mt-3 flex items-center justify-between text-sm text-text-muted">
      <span>
        {total.toLocaleString('ar-SA')} {t('common.results')}
      </span>
      <div className="flex items-center gap-2">
        <button className="btn-outline px-3 py-1.5" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          {t('actions.previous')}
        </button>
        <span>
          {t('common.page')} {page} {t('common.of')} {pages}
        </span>
        <button className="btn-outline px-3 py-1.5" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          {t('actions.next')}
        </button>
      </div>
    </div>
  );
}
