import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter } from 'react-router-dom';

import App from './App';
import './lib/i18n';
import './index.css';
import { useAuthStore } from './stores/auth';
import { useThemeStore } from './stores/theme';

// Apply persisted theme before first paint.
useThemeStore.getState().apply();

// Attempt cookie-based session restoration before the router decides anything.
void useAuthStore.getState().restore();

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
      staleTime: 60_000,
    },
  },
});

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
