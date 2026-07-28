// Drill-down navigation for the dashboard's sales-trend chart: each grouping
// button is a *scope* (one specific day/week/month/...), and the chart shows
// that scope broken down into the next-finer calendar unit — e.g. selecting
// "day" lets you pick a date and shows that day's hours; "week" shows a
// picked week's days; and so on down to "hour" showing a picked hour's
// minutes.

export type TrendScope = 'hourly' | 'daily' | 'weekly' | 'monthly' | 'yearly';

/** The bucket unit sent to the API as `group_by` — one level finer than the scope. */
const CHILD_GROUP_BY: Record<TrendScope, string> = {
  yearly: 'monthly',
  monthly: 'weekly',
  weekly: 'daily',
  daily: 'hourly',
  hourly: 'minutely',
};

function pad(n: number): string {
  return String(n).padStart(2, '0');
}

/** Local (not UTC) date-time formatted the way the API's datetime fields expect. */
function toApiDateTime(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

function startOfWeek(d: Date): Date {
  const r = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  r.setDate(r.getDate() - r.getDay()); // week starts Sunday
  return r;
}

/** Given the selected scope and an anchor instant within it, the API date range + child bucket. */
export function periodRange(scope: TrendScope, anchor: Date): { date_from: string; date_to: string; group_by: string } {
  let from: Date;
  let to: Date;
  switch (scope) {
    case 'yearly':
      from = new Date(anchor.getFullYear(), 0, 1, 0, 0, 0);
      to = new Date(anchor.getFullYear(), 11, 31, 23, 59, 59);
      break;
    case 'monthly':
      from = new Date(anchor.getFullYear(), anchor.getMonth(), 1, 0, 0, 0);
      to = new Date(anchor.getFullYear(), anchor.getMonth() + 1, 0, 23, 59, 59);
      break;
    case 'weekly': {
      const s = startOfWeek(anchor);
      from = new Date(s.getFullYear(), s.getMonth(), s.getDate(), 0, 0, 0);
      to = new Date(s.getFullYear(), s.getMonth(), s.getDate() + 6, 23, 59, 59);
      break;
    }
    case 'daily':
      from = new Date(anchor.getFullYear(), anchor.getMonth(), anchor.getDate(), 0, 0, 0);
      to = new Date(anchor.getFullYear(), anchor.getMonth(), anchor.getDate(), 23, 59, 59);
      break;
    case 'hourly':
      from = new Date(anchor.getFullYear(), anchor.getMonth(), anchor.getDate(), anchor.getHours(), 0, 0);
      to = new Date(anchor.getFullYear(), anchor.getMonth(), anchor.getDate(), anchor.getHours(), 59, 59);
      break;
  }
  return { date_from: toApiDateTime(from), date_to: toApiDateTime(to), group_by: CHILD_GROUP_BY[scope] };
}

/** Move the anchor one scope-unit forward/back (e.g. daily → ±1 day). */
export function shiftAnchor(scope: TrendScope, anchor: Date, dir: 1 | -1): Date {
  const r = new Date(anchor);
  switch (scope) {
    case 'yearly':
      r.setFullYear(r.getFullYear() + dir);
      break;
    case 'monthly':
      r.setMonth(r.getMonth() + dir);
      break;
    case 'weekly':
      r.setDate(r.getDate() + 7 * dir);
      break;
    case 'daily':
      r.setDate(r.getDate() + dir);
      break;
    case 'hourly':
      r.setHours(r.getHours() + dir);
      break;
  }
  return r;
}

/** Value for the `<input>` matching the picker used for a given scope. */
export function anchorInputValue(scope: TrendScope, anchor: Date): string {
  const y = anchor.getFullYear();
  const m = pad(anchor.getMonth() + 1);
  const d = pad(anchor.getDate());
  switch (scope) {
    case 'yearly':
      return String(y);
    case 'monthly':
      return `${y}-${m}`;
    case 'hourly':
      return `${y}-${m}-${d}T${pad(anchor.getHours())}:00`;
    default:
      return `${y}-${m}-${d}`;
  }
}

/** Parse an `<input>` value back into an anchor Date for a given scope. */
export function parseAnchorInput(scope: TrendScope, value: string): Date | null {
  if (!value) return null;
  if (scope === 'yearly') {
    const y = Number(value);
    return Number.isFinite(y) ? new Date(y, 0, 1) : null;
  }
  if (scope === 'monthly') {
    const [y, m] = value.split('-').map(Number);
    return y && m ? new Date(y, m - 1, 1) : null;
  }
  if (scope === 'hourly') {
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? null : d;
  }
  const [y, m, d] = value.split('-').map(Number);
  return y && m && d ? new Date(y, m - 1, d) : null;
}

/** Human label for a trend-point's `period` string, based on the API bucket unit. */
export function formatPeriodLabel(period: string, groupBy: string): string {
  switch (groupBy) {
    case 'monthly':
      return period.slice(0, 7);
    case 'minutely':
      return period.slice(11, 16);
    case 'hourly':
      return `${period.slice(8, 10)} ${period.slice(11, 13)}:00`;
    default:
      return period.slice(0, 10);
  }
}
