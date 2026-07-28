import { Download, RefreshCw, X } from 'lucide-react';
import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';

import { useJobsStore } from '@/stores/jobs';

/**
 * Floating tray showing background jobs (queued/running/completed/failed) with
 * progress, download and retry. Restores tracked jobs from localStorage on
 * mount so a page reload keeps showing in-flight work.
 */
export function JobsTray() {
  const { t, i18n } = useTranslation(['pages', 'common']);
  // Subscribe to the stable jobs map (a new object only on change) and derive
  // the array here — selecting Object.values() would allocate every render and
  // trip React's getSnapshot infinite-loop guard.
  const jobsMap = useJobsStore((s) => s.jobs);
  const jobs = Object.values(jobsMap);
  const restore = useJobsStore((s) => s.restore);
  const download = useJobsStore((s) => s.download);
  const retry = useJobsStore((s) => s.retry);
  const dismiss = useJobsStore((s) => s.dismiss);

  useEffect(() => {
    restore();
  }, [restore]);

  if (!jobs.length) return null;
  const isAr = i18n.language === 'ar';

  const statusLabel = (s: string) => t(`pages:jobs.status.${s}`);

  return (
    <div className="fixed bottom-4 z-50 flex w-80 flex-col gap-2 ltr:right-4 rtl:left-4">
      {jobs
        .slice()
        .reverse()
        .map((job) => (
          <div
            key={job.id}
            className="card flex flex-col gap-2 border p-3 shadow-lg"
            role="status"
            aria-live="polite"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-medium text-text-main">
                {t('pages:jobs.export')}
                {job.kind ? ` · ${job.kind}` : ''}
              </span>
              <button
                className="text-text-muted hover:text-danger"
                aria-label={t('common:actions.close')}
                onClick={() => dismiss(job.id)}
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex items-center gap-2">
              <span
                className={
                  job.status === 'completed'
                    ? 'text-xs font-medium text-success'
                    : job.status === 'failed'
                      ? 'text-xs font-medium text-danger'
                      : 'text-xs font-medium text-text-muted'
                }
              >
                {statusLabel(job.status)}
              </span>
              {job.progress_stage && job.status === 'running' && (
                <span className="text-[11px] text-text-muted">· {job.progress_stage}</span>
              )}
            </div>

            {(job.status === 'queued' || job.status === 'running') && (
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-black/10 dark:bg-white/10">
                <div
                  className="h-full rounded-full bg-primary transition-all duration-300"
                  style={{ width: `${Math.max(job.progress, 5)}%` }}
                />
              </div>
            )}

            {job.status === 'failed' && job.error && (
              <p className="text-[11px] text-danger">{isAr ? job.error.message_ar : job.error.message_en}</p>
            )}

            <div className="flex justify-end gap-2">
              {job.status === 'completed' && (
                <button className="btn-outline px-2 py-1 text-xs" onClick={() => download(job.id)}>
                  <Download className="h-3.5 w-3.5" /> {t('common:actions.view')}
                </button>
              )}
              {job.status === 'failed' && (
                <button className="btn-outline px-2 py-1 text-xs" onClick={() => retry(job.id)}>
                  <RefreshCw className="h-3.5 w-3.5" /> {t('common:actions.retry')}
                </button>
              )}
            </div>
          </div>
        ))}
    </div>
  );
}
