import { X } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';

import { cn } from '@/lib/utils';

/**
 * Simple accessible overlay modal: fixed backdrop + centered panel,
 * closes on Escape / backdrop click, focuses the first input on open.
 */
export function Modal({
  open,
  title,
  onClose,
  children,
  panelClassName,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: React.ReactNode;
  panelClassName?: string;
}) {
  const { t } = useTranslation();
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    // Focus the first form control (fall back to any focusable element).
    const panel = panelRef.current;
    const first =
      panel?.querySelector<HTMLElement>('input, select, textarea') ??
      panel?.querySelector<HTMLElement>('button');
    first?.focus();
    return () => document.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div className="absolute inset-0 bg-black/40" onClick={onClose} aria-hidden />
      <div
        ref={panelRef}
        className={cn(
          'card relative z-10 max-h-[90vh] w-full max-w-md overflow-y-auto p-5',
          panelClassName,
        )}
      >
        <div className="mb-4 flex items-center justify-between gap-2">
          <h3 className="text-base font-bold text-text-main">{title}</h3>
          <button
            type="button"
            className="rounded-lg p-1 text-text-muted transition-colors hover:bg-primary-light/60 hover:text-text-main"
            onClick={onClose}
            aria-label={t('actions.close')}
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
