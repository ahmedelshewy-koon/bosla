// ESLint 9 flat config (Track D). TypeScript-aware, React Hooks rules,
// browser + test globals. Generated output and config files are ignored.
import js from '@eslint/js';
import globals from 'globals';
import reactHooks from 'eslint-plugin-react-hooks';
import reactRefresh from 'eslint-plugin-react-refresh';
import tseslint from 'typescript-eslint';

export default tseslint.config(
  { ignores: ['dist', 'node_modules', 'coverage', '*.config.js', '*.config.ts', 'postcss.config.js', 'tailwind.config.ts'] },
  {
    files: ['**/*.{ts,tsx}'],
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: 'module',
      globals: { ...globals.browser },
    },
    plugins: {
      'react-hooks': reactHooks,
      'react-refresh': reactRefresh,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      'react-refresh/only-export-components': ['warn', { allowConstantExport: true }],
      // Allow intentionally-unused args prefixed with _ (e.g. event handlers).
      '@typescript-eslint/no-unused-vars': ['error', { argsIgnorePattern: '^_', varsIgnorePattern: '^_' }],
    },
  },
  {
    // Test files: add vitest/node globals.
    files: ['tests/**/*.{ts,tsx}', '**/*.test.{ts,tsx}'],
    languageOptions: {
      globals: { ...globals.node, ...globals.vitest },
    },
  },
  {
    // Narrowly-justified exception: the Recharts wrapper components accept
    // heterogeneous row shapes from many typed API endpoints and receive
    // loosely-typed props from Recharts' own render callbacks (tick/click).
    // `any` is confined to this library-boundary file, not the app at large.
    files: ['src/components/charts/Charts.tsx'],
    rules: { '@typescript-eslint/no-explicit-any': 'off' },
  },
);
