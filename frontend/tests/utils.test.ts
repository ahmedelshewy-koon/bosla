import { describe, expect, it } from 'vitest';

import { formatCurrency, formatPercent, truncate } from '@/lib/utils';

describe('formatting utilities', () => {
  it('formats currency with the Saudi Riyal symbol suffix', () => {
    expect(formatCurrency(1500)).toContain('⃁');
  });

  it('returns a dash for null values', () => {
    expect(formatCurrency(null)).toBe('—');
  });

  it('formats percentages', () => {
    expect(formatPercent(42.5)).toBe('42.5%');
  });

  it('truncates long strings', () => {
    expect(truncate('a'.repeat(50), 10)).toHaveLength(11); // 10 chars + ellipsis
  });
});
