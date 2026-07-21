import { cn } from '@/lib/utils';

export function Card({ className, children }: { className?: string; children: React.ReactNode }) {
  return <div className={cn('card p-5', className)}>{children}</div>;
}

export function SectionCard({
  title,
  action,
  className,
  children,
}: {
  title: string;
  action?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={cn('card p-5', className)}>
      <div className="mb-4 flex items-center justify-between gap-2">
        <h3 className="text-base font-bold text-text-main">{title}</h3>
        {action}
      </div>
      {children}
    </div>
  );
}
