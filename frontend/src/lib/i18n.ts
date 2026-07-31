import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

import arAudit from '@/locales/ar/audit.json';
import arCommon from '@/locales/ar/common.json';
import arDashboard from '@/locales/ar/dashboard.json';
import arDomain from '@/locales/ar/domain.json';
import arPages from '@/locales/ar/pages.json';
import enAudit from '@/locales/en/audit.json';
import enCommon from '@/locales/en/common.json';
import enDashboard from '@/locales/en/dashboard.json';
import enDomain from '@/locales/en/domain.json';
import enPages from '@/locales/en/pages.json';

const resources = {
  ar: { common: arCommon, dashboard: arDashboard, domain: arDomain, pages: arPages, audit: arAudit },
  en: { common: enCommon, dashboard: enDashboard, domain: enDomain, pages: enPages, audit: enAudit },
} as const;

const stored = typeof localStorage !== 'undefined' ? localStorage.getItem('bosla-lang') : null;

void i18n.use(initReactI18next).init({
  resources,
  lng: stored || 'ar',
  fallbackLng: 'ar',
  ns: ['common', 'dashboard', 'domain', 'pages', 'audit'],
  defaultNS: 'common',
  interpolation: { escapeValue: false },
});

export function setLanguage(lang: 'ar' | 'en') {
  void i18n.changeLanguage(lang);
  localStorage.setItem('bosla-lang', lang);
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
}

export default i18n;
