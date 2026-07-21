import { Bell, Globe, LogOut, Menu, Moon, PanelRightClose, Sun } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate } from 'react-router-dom';

import { setLanguage } from '@/lib/i18n';
import i18n from '@/lib/i18n';
import { useAuthStore } from '@/stores/auth';
import { useThemeStore } from '@/stores/theme';

const TITLES: Record<string, string> = {
  '/dashboard': 'nav.dashboard',
  '/upload': 'nav.upload',
  '/orders': 'nav.orders',
  '/incomplete': 'nav.incomplete',
  '/data-quality': 'nav.dataQuality',
  '/reports': 'nav.reports',
  '/settings': 'nav.settings',
};

const ANALYTICS_TABS = new Set(['customers', 'vendors', 'products', 'payments', 'countries']);

function resolveTitleKey(pathname: string): string {
  if (TITLES[pathname]) return TITLES[pathname];
  if (pathname.startsWith('/orders/')) return 'nav.orders';
  if (pathname.startsWith('/analytics')) {
    const tab = pathname.split('/')[2];
    return ANALYTICS_TABS.has(tab) ? `nav.${tab}` : 'nav.analytics';
  }
  return 'nav.dashboard';
}

export function Header({
  onToggleSidebar,
  onToggleMobile,
}: {
  onToggleSidebar: () => void;
  onToggleMobile: () => void;
}) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { theme, toggle } = useThemeStore();
  const { user, logout } = useAuthStore();
  const [menuOpen, setMenuOpen] = useState(false);

  const titleKey = resolveTitleKey(pathname);

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-3 border-b border-card-border bg-card/80 px-4 backdrop-blur">
      <div className="flex items-center gap-3">
        <button className="btn-ghost lg:hidden" onClick={onToggleMobile} aria-label="menu">
          <Menu className="h-5 w-5" />
        </button>
        <button className="btn-ghost hidden lg:inline-flex" onClick={onToggleSidebar} aria-label="collapse">
          <PanelRightClose className="h-5 w-5" />
        </button>
        <div>
          <h1 className="text-lg font-bold text-text-main">{t(titleKey)}</h1>
          <div className="text-[11px] text-text-muted">
            بوصلة · {t(titleKey)}
          </div>
        </div>
      </div>

      <div className="flex items-center gap-1.5">
        <button
          className="btn-ghost"
          title="Language"
          onClick={() => setLanguage(i18n.language === 'ar' ? 'en' : 'ar')}
        >
          <Globe className="h-5 w-5" />
        </button>
        <button className="btn-ghost" onClick={toggle} title={theme === 'light' ? t('theme.dark') : t('theme.light')}>
          {theme === 'light' ? <Moon className="h-5 w-5" /> : <Sun className="h-5 w-5" />}
        </button>
        <button className="btn-ghost relative" title="notifications">
          <Bell className="h-5 w-5" />
        </button>

        <div className="relative">
          <button className="btn-ghost gap-2" onClick={() => setMenuOpen((v) => !v)}>
            <span className="flex h-8 w-8 items-center justify-center rounded-full bg-primary text-sm font-bold text-white">
              {user?.name?.charAt(0) ?? 'م'}
            </span>
            <span className="hidden text-sm sm:inline">{user?.name}</span>
          </button>
          {menuOpen && (
            <div className="absolute left-0 mt-2 w-48 rounded-xl border border-card-border bg-card p-1 shadow-card-hover">
              <div className="px-3 py-2 text-xs text-text-muted">{user?.email}</div>
              <button
                className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-danger hover:bg-danger/10"
                onClick={() => {
                  logout();
                  navigate('/login');
                }}
              >
                <LogOut className="h-4 w-4" />
                {t('actions.logout')}
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
