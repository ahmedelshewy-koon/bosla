import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

import arCommon from '@/locales/ar/common.json';
import arDashboard from '@/locales/ar/dashboard.json';
import arDomain from '@/locales/ar/domain.json';
import arPages from '@/locales/ar/pages.json';
import enCommon from '@/locales/en/common.json';
import enDashboard from '@/locales/en/dashboard.json';
import enDomain from '@/locales/en/domain.json';
import enPages from '@/locales/en/pages.json';

export const resources = {
  ar: { common: arCommon, dashboard: arDashboard, domain: arDomain, pages: arPages },
  en: { common: enCommon, dashboard: enDashboard, domain: enDomain, pages: enPages },
} as const;

const stored = typeof localStorage !== 'undefined' ? localStorage.getItem('namaa-lang') : null;

void i18n.use(initReactI18next).init({
  resources,
  lng: stored || 'ar',
  fallbackLng: 'ar',
  ns: ['common', 'dashboard', 'domain', 'pages'],
  defaultNS: 'common',
  interpolation: { escapeValue: false },
});

export function setLanguage(lang: 'ar' | 'en') {
  void i18n.changeLanguage(lang);
  localStorage.setItem('namaa-lang', lang);
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
}

export default i18n;
