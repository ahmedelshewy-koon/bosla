import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it } from 'vitest';

import { RequireRole } from '@/routes/RequireRole';
import { useAuthStore } from '@/stores/auth';
import type { User } from '@/types';

function renderAt(role: User['role'] | undefined) {
  useAuthStore.setState({
    accessToken: 'x',
    status: 'authenticated',
    user: role ? { id: 1, name: 'U', email: 'u@x.com', role, is_active: true } : null,
  });
  return render(
    <MemoryRouter initialEntries={['/users']}>
      <Routes>
        <Route path="/dashboard" element={<div>DASHBOARD</div>} />
        <Route
          path="/users"
          element={
            <RequireRole roles={['admin']}>
              <div>ADMIN AREA</div>
            </RequireRole>
          }
        />
      </Routes>
    </MemoryRouter>,
  );
}

describe('RequireRole', () => {
  beforeEach(() => useAuthStore.setState({ accessToken: null, user: null, status: 'restoring' }));

  it('renders admin content for an admin', () => {
    renderAt('admin');
    expect(screen.getByText('ADMIN AREA')).toBeInTheDocument();
  });

  it('redirects a non-admin (analyst) away to the dashboard', () => {
    renderAt('analyst');
    expect(screen.queryByText('ADMIN AREA')).not.toBeInTheDocument();
    expect(screen.getByText('DASHBOARD')).toBeInTheDocument();
  });

  it('redirects a viewer away from admin-only pages', () => {
    renderAt('viewer');
    expect(screen.queryByText('ADMIN AREA')).not.toBeInTheDocument();
    expect(screen.getByText('DASHBOARD')).toBeInTheDocument();
  });

  it('redirects when there is no role at all', () => {
    renderAt(undefined);
    expect(screen.getByText('DASHBOARD')).toBeInTheDocument();
  });
});
