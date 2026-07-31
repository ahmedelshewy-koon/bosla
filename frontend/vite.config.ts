/// <reference types="node" />
/// <reference types="vitest/config" />
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'node:path';

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  // Existing connector unit tests exercise the preserved implementation.
  // Runtime builds keep the Phase 4 feature flag closed unless explicitly set.
  define: mode === 'test'
    ? { 'import.meta.env.VITE_EXTERNAL_CONNECTORS_ENABLED': JSON.stringify('true') }
    : undefined,
  resolve: {
    alias: { '@': path.resolve(__dirname, './src') },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: process.env.VITE_API_PROXY || 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: './tests/setup.ts',
  },
}));
