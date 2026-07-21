import type { Config } from 'tailwindcss';

export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        primary: {
          DEFAULT: '#6D28D9',
          hover: '#5B21B6',
          light: '#F1EAFF',
        },
        success: '#16A34A',
        warning: '#F59E0B',
        danger: '#DC2626',
        info: '#2563EB',
        // Semantic tokens driven by CSS variables (light/dark aware).
        bg: 'var(--namaa-bg)',
        card: 'var(--namaa-card)',
        'card-border': 'var(--namaa-border)',
        'text-main': 'var(--namaa-text)',
        'text-muted': 'var(--namaa-text-muted)',
        accent: 'var(--namaa-accent)',
      },
      fontFamily: {
        sans: ['Cairo', 'IBM Plex Sans Arabic', 'system-ui', 'sans-serif'],
      },
      boxShadow: {
        card: '0 1px 3px 0 rgb(0 0 0 / 0.05), 0 1px 2px -1px rgb(0 0 0 / 0.05)',
        'card-hover': '0 4px 12px 0 rgb(109 40 217 / 0.08)',
      },
      borderRadius: {
        xl: '0.875rem',
        '2xl': '1.125rem',
      },
    },
  },
  plugins: [],
} satisfies Config;
