import { beforeEach, describe, expect, it } from 'vitest';

import i18n, { setLanguage } from '@/lib/i18n';

beforeEach(() => setLanguage('ar'));

describe('i18n + RTL', () => {
  it('defaults to Arabic and renders Arabic user-management strings', () => {
    expect(i18n.language).toBe('ar');
    expect(i18n.t('pages:users.title')).toBe('إدارة المستخدمين');
    expect(i18n.t('common:nav.users')).toBe('المستخدمون');
  });

  it('switches to English and back, keeping the same keys', () => {
    setLanguage('en');
    expect(i18n.t('pages:users.title')).toBe('User Management');
    expect(i18n.t('pages:users.roles.admin')).toBe('Admin');
    setLanguage('ar');
    expect(i18n.t('pages:users.roles.admin')).toBe('مدير');
  });

  it('sets document direction to rtl for Arabic and ltr for English', () => {
    setLanguage('ar');
    expect(document.documentElement.dir).toBe('rtl');
    setLanguage('en');
    expect(document.documentElement.dir).toBe('ltr');
  });

  it('has matching key coverage for the new users block in both languages', () => {
    const keys = [
      'title', 'addUser', 'editUser', 'resetPassword', 'revokeSessions',
      'confirmDeactivate', 'roles.admin', 'roles.analyst', 'roles.viewer',
    ];
    for (const k of keys) {
      expect(i18n.t(`pages:users.${k}`, { lng: 'ar' })).not.toBe(`users.${k}`);
      expect(i18n.t(`pages:users.${k}`, { lng: 'en' })).not.toBe(`users.${k}`);
    }
  });

  it('has matching key coverage for the Integrations page in both languages', () => {
    const keys = [
      'title', 'subtitle', 'categories.analytics', 'categories.messaging',
      'comingSoonHint', 'viewOnlyHint', 'lastTested', 'lastUpdated', 'lastError',
      'actions.test', 'actions.disconnect',
      'providers.ga4.name', 'providers.ga4.description',
      'providers.google_search_console.name', 'providers.google_search_console.description',
      'providers.whatsapp.name', 'providers.whatsapp.description',
      'ga4.connect', 'ga4.reconnect', 'ga4.connectedSuccess', 'ga4.connectError',
      'ga4.propertySelectedSuccess', 'ga4.disconnectedSuccess', 'ga4.selectPropertyHint',
      'ga4.noProperties', 'ga4.suggested', 'ga4.confirmProperty',
      'ga4.googleAccount', 'ga4.siteDomain', 'ga4.propertyId', 'ga4.lastSync',
      'ga4.testMessages.connection_ok', 'ga4.testMessages.connection_failed',
    ];
    for (const k of keys) {
      expect(i18n.t(`pages:integrations.${k}`, { lng: 'ar' })).not.toBe(`integrations.${k}`);
      expect(i18n.t(`pages:integrations.${k}`, { lng: 'en' })).not.toBe(`integrations.${k}`);
    }
  });

  it('has matching integration status/error enum coverage in both languages', () => {
    const statuses = ['connected', 'not_connected', 'needs_setup', 'needs_property_selection', 'coming_soon'];
    for (const s of statuses) {
      expect(i18n.t(`domain:integrationStatus.${s}`, { lng: 'ar' })).not.toBe(`integrationStatus.${s}`);
      expect(i18n.t(`domain:integrationStatus.${s}`, { lng: 'en' })).not.toBe(`integrationStatus.${s}`);
    }
    // Required product copy — exact Arabic labels from the spec.
    expect(i18n.t('common:nav.integrations', { lng: 'ar' })).toBe('التكاملات');
    expect(i18n.t('domain:integrationStatus.connected', { lng: 'ar' })).toBe('متصل');
    expect(i18n.t('domain:integrationStatus.not_connected', { lng: 'ar' })).toBe('غير متصل');
    expect(i18n.t('domain:integrationStatus.needs_setup', { lng: 'ar' })).toBe('يحتاج إلى إعداد');
    expect(i18n.t('domain:integrationStatus.coming_soon', { lng: 'ar' })).toBe('قريبًا');
    expect(i18n.t('pages:integrations.actions.test', { lng: 'ar' })).toBe('اختبار الإعداد');
    expect(i18n.t('pages:integrations.actions.disconnect', { lng: 'ar' })).toBe('فصل التكامل');
  });

  it('has matching ga4Errors coverage in both languages', () => {
    const codes = [
      'missing_params', 'ga4_invalid_state', 'ga4_state_expired', 'ga4_oauth_exchange_failed',
      'ga4_no_refresh_token', 'refresh_failed', 'decrypt_failed',
    ];
    for (const c of codes) {
      expect(i18n.t(`domain:ga4Errors.${c}`, { lng: 'ar' })).not.toBe(`ga4Errors.${c}`);
      expect(i18n.t(`domain:ga4Errors.${c}`, { lng: 'en' })).not.toBe(`ga4Errors.${c}`);
    }
  });

  it('has matching key coverage for the Site Analytics page in both languages', () => {
    const keys = [
      'title', 'subtitle', 'notConnected', 'goToIntegrations', 'realtimeUsers',
      'filters.7d', 'filters.30d', 'filters.90d', 'filters.compare',
      'kpi.users', 'kpi.newUsers', 'kpi.sessions', 'kpi.engagementRate', 'kpi.views',
      'kpi.conversions', 'kpi.transactions', 'kpi.revenue', 'kpi.averageRevenue',
      'sections.acquisition', 'sections.campaigns', 'sections.countries', 'sections.devices',
      'sections.topPages', 'sections.topProducts', 'sections.funnel', 'sections.reconciliation',
      'dims.sourceMedium', 'dims.campaign', 'dims.page', 'dims.itemsViewed', 'dims.itemsPurchased',
      'funnel.sessions', 'funnel.product_views', 'funnel.add_to_cart', 'funnel.checkouts', 'funnel.purchases',
      'reconciliation.matched', 'reconciliation.missingFromGa4', 'reconciliation.missingFromBosla',
      'reconciliation.revenueDiffs', 'reconciliation.bySource', 'reconciliation.purchases',
      'reconciliation.boslaTotal', 'reconciliation.ga4Revenue', 'reconciliation.difference',
    ];
    for (const k of keys) {
      expect(i18n.t(`pages:siteAnalytics.${k}`, { lng: 'ar' })).not.toBe(`siteAnalytics.${k}`);
      expect(i18n.t(`pages:siteAnalytics.${k}`, { lng: 'en' })).not.toBe(`siteAnalytics.${k}`);
    }
  });
});
