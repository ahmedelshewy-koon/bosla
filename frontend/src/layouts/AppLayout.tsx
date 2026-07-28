import { useState } from 'react';
import { Outlet } from 'react-router-dom';

import { JobsTray } from '@/components/common/JobsTray';
import { ToastViewport } from '@/components/common/Toast';
import { Header } from '@/layouts/Header';
import { Sidebar } from '@/layouts/Sidebar';

export function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="flex min-h-screen bg-bg text-text-main">
      {/* Ambient light — soft color blobs that the frosted-glass surfaces refract */}
      <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
        <div className="absolute -right-24 -top-24 h-[30rem] w-[30rem] rounded-full bg-primary/20 blur-[130px] dark:bg-primary/25" />
        <div className="absolute right-1/3 top-1/3 h-[22rem] w-[22rem] rounded-full bg-info/10 blur-[130px] dark:bg-info/15" />
        <div className="absolute -left-16 bottom-[-6rem] h-[26rem] w-[26rem] rounded-full bg-primary/10 blur-[130px] dark:bg-primary/15" />
      </div>

      <Sidebar
        collapsed={collapsed}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header
          onToggleSidebar={() => setCollapsed((v) => !v)}
          onToggleMobile={() => setMobileOpen((v) => !v)}
        />
        <main className="flex-1 p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
      <ToastViewport />
      <JobsTray />
    </div>
  );
}
