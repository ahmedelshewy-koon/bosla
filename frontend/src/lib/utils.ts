import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

const SAR = new Intl.NumberFormat('ar-SA', { maximumFractionDigits: 0 });
const SAR2 = new Intl.NumberFormat('ar-SA', { maximumFractionDigits: 2 });
const NUM = new Intl.NumberFormat('ar-SA');

export function formatCurrency(value: number | null | undefined, decimals = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  const fmt = decimals === 0 ? SAR : SAR2;
  return `${fmt.format(value)} ⃁`;
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return NUM.format(value);
}

export function formatPercent(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return `${value.toFixed(decimals)}%`;
}

export function formatDate(value: string | null | undefined, withTime = false): string {
  if (!value) return 'غير متوفر';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  const date = d.toLocaleDateString('ar-SA-u-ca-gregory', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  });
  if (!withTime) return date;
  return `${date} ${d.toLocaleTimeString('ar-SA', { hour: '2-digit', minute: '2-digit' })}`;
}

export function truncate(text: string, max = 40): string {
  return text.length > max ? `${text.slice(0, max)}…` : text;
}
