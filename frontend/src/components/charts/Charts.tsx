import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import { EmptyState } from '@/components/common/States';
import { formatNumber } from '@/lib/utils';

export const CHART_COLORS = ['#6D28D9', '#2563EB', '#16A34A', '#F59E0B', '#DC2626', '#0891B2', '#DB2777', '#65A30D'];

const AXIS = { fontSize: 12, fill: 'var(--bosla-text-muted)' };

function tickFmt(v: number) {
  if (Math.abs(v) >= 1000) return `${(v / 1000).toFixed(0)}k`;
  return String(v);
}

export function TrendChart({
  data,
  xKey,
  series,
  height = 300,
  area = true,
}: {
  // Chart wrappers accept dynamic row shapes (typed API rows or mapped objects).
  data: any[];
  xKey: string;
  series: { key: string; name: string; color?: string }[];
  height?: number;
  area?: boolean;
}) {
  if (!data.length) return <EmptyState />;
  const Chart = area ? AreaChart : LineChart;
  return (
    <ResponsiveContainer width="100%" height={height}>
      <Chart data={data} margin={{ top: 8, right: 8, left: 8, bottom: 8 }}>
        <defs>
          {series.map((s, i) => (
            <linearGradient key={s.key} id={`grad-${s.key}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor={s.color ?? CHART_COLORS[i]} stopOpacity={0.25} />
              <stop offset="95%" stopColor={s.color ?? CHART_COLORS[i]} stopOpacity={0} />
            </linearGradient>
          ))}
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke="var(--bosla-border)" />
        <XAxis dataKey={xKey} tick={AXIS} reversed tickLine={false} axisLine={false} />
        <YAxis tick={AXIS} tickFormatter={tickFmt} tickLine={false} axisLine={false} width={44} orientation="right" />
        <Tooltip formatter={(v: number) => formatNumber(v)} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        {series.map((s, i) =>
          area ? (
            <Area
              key={s.key}
              type="monotone"
              dataKey={s.key}
              name={s.name}
              stroke={s.color ?? CHART_COLORS[i]}
              fill={`url(#grad-${s.key})`}
              strokeWidth={2}
            />
          ) : (
            <Line key={s.key} type="monotone" dataKey={s.key} name={s.name} stroke={s.color ?? CHART_COLORS[i]} strokeWidth={2} dot={false} />
          ),
        )}
      </Chart>
    </ResponsiveContainer>
  );
}

// Wrap a long label into up to `maxLines` lines of ~`perLine` chars each,
// breaking on spaces. Anything that still doesn't fit gets an ellipsis.
function wrapLabel(text: string, perLine: number, maxLines: number): string[] {
  const words = text.trim().split(/\s+/);
  const lines: string[] = [];
  let cur = '';
  for (const w of words) {
    const test = cur ? `${cur} ${w}` : w;
    if (cur && test.length > perLine) {
      lines.push(cur);
      cur = w;
      if (lines.length >= maxLines) { cur = ''; break; }
    } else {
      cur = test;
    }
  }
  if (cur && lines.length < maxLines) lines.push(cur);
  // If we couldn't show everything, ellipsize the last visible line.
  if (lines.join(' ').length < text.trim().length && lines.length) {
    const last = lines[lines.length - 1];
    lines[lines.length - 1] = `${last.slice(0, Math.max(0, perLine - 1))}…`;
  }
  return lines.length ? lines : [''];
}

export function HBarChart({
  data,
  categoryKey,
  valueKey,
  name,
  height = 320,
  labelWidth = 190,
  perLineChars = 24,
  maxLines = 2,
  onBarClick,
}: {
  data: any[];
  categoryKey: string;
  valueKey: string;
  name: string;
  height?: number;
  labelWidth?: number;
  perLineChars?: number;
  maxLines?: number;
  onBarClick?: (row: any) => void;
}) {
  if (!data.length) return <EmptyState />;

  // Custom tick: right-aligned (RTL), wraps long names onto up to `maxLines`
  // lines instead of hiding them; the full name is still available on hover.
  const CategoryTick = (props: any) => {
    const { x, y, payload } = props;
    const full = String(payload?.value ?? '');
    const lines = wrapLabel(full, perLineChars, maxLines);
    const startDy = 4 - (lines.length - 1) * 6.5;
    return (
      <text x={x} y={y} textAnchor="end" fontSize={12} fill="var(--bosla-text-muted)">
        <title>{full}</title>
        {lines.map((ln, i) => (
          <tspan key={i} x={x} dy={i === 0 ? startDy : 13}>{ln}</tspan>
        ))}
      </text>
    );
  };

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 8, left: 8, bottom: 4 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="var(--bosla-border)" horizontal={false} />
        <XAxis type="number" tick={AXIS} tickFormatter={tickFmt} axisLine={false} tickLine={false} />
        <YAxis
          type="category"
          dataKey={categoryKey}
          width={labelWidth}
          orientation="right"
          tick={<CategoryTick />}
          interval={0}
          axisLine={false}
          tickLine={false}
        />
        <Tooltip formatter={(v: number) => formatNumber(v)} />
        <Bar
          dataKey={valueKey}
          name={name}
          radius={[0, 6, 6, 0]}
          cursor={onBarClick ? 'pointer' : undefined}
          onClick={onBarClick ? (_: any, index: number) => onBarClick(data[index]) : undefined}
        >
          {data.map((_, i) => (
            <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function DonutChart({
  data,
  nameKey,
  valueKey,
  height = 300,
  colorFor,
  legendPosition = 'bottom',
}: {
  data: any[];
  nameKey: string;
  valueKey: string;
  height?: number;
  colorFor?: (row: any, i: number) => string;
  legendPosition?: 'bottom' | 'side';
}) {
  if (!data.length) return <EmptyState />;

  const sortedData = [...data].sort(
    (a, b) => Number(b[valueKey] ?? 0) - Number(a[valueKey] ?? 0),
  );
  const total = sortedData.reduce((sum, row) => sum + Number(row[valueKey] ?? 0), 0);
  const chart = (
    <ResponsiveContainer width="100%" height={height}>
      <PieChart>
        <Pie
          data={sortedData}
          dataKey={valueKey}
          nameKey={nameKey}
          cx="50%"
          cy="50%"
          innerRadius={60}
          outerRadius={95}
          paddingAngle={2}
        >
          {sortedData.map((row, i) => (
            <Cell key={i} fill={colorFor ? colorFor(row, i) : CHART_COLORS[i % CHART_COLORS.length]} />
          ))}
        </Pie>
        <Tooltip formatter={(v: number) => formatNumber(v)} />
        {legendPosition === 'bottom' && <Legend wrapperStyle={{ fontSize: 12 }} />}
      </PieChart>
    </ResponsiveContainer>
  );

  if (legendPosition === 'bottom') return chart;

  return (
    <div className="flex flex-col gap-4 sm:flex-row-reverse sm:items-center" dir="ltr">
      <div
        className="grid max-h-[300px] w-full shrink-0 gap-1.5 overflow-y-auto pe-1 sm:w-52"
        dir="rtl"
      >
        {sortedData.map((row, index) => {
          const value = Number(row[valueKey] ?? 0);
          const percentage = total > 0 ? (value / total) * 100 : 0;
          const color = colorFor ? colorFor(row, index) : CHART_COLORS[index % CHART_COLORS.length];
          const name = String(row[nameKey] ?? '');

          return (
            <div
              key={`${name}-${index}`}
              className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-xs transition-colors hover:bg-primary-light/60"
              title={name}
            >
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{ backgroundColor: color }}
              />
              <span className="min-w-0 flex-1 truncate font-medium text-text-main">{name}</span>
              <span className="shrink-0 tabular-nums text-text-muted">
                {percentage.toLocaleString(undefined, { maximumFractionDigits: 1 })}%
              </span>
            </div>
          );
        })}
      </div>
      <div className="min-w-0 flex-1">{chart}</div>
    </div>
  );
}
