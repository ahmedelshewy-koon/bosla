import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate } from 'react-router-dom';

import { extractError } from '@/api/client';
import { useAuthStore } from '@/stores/auth';

export default function LoginPage() {
  const { t } = useTranslation('pages');
  const navigate = useNavigate();
  const location = useLocation();
  const login = useAuthStore((s) => s.login);
  const [email, setEmail] = useState('admin@bosla.local');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await login(email, password);
      // Return to the page the user originally wanted — internal paths only.
      const from = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname;
      navigate(from && from.startsWith('/') && !from.startsWith('//') ? from : '/dashboard');
    } catch (err) {
      setError(extractError(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-bg p-4">
      <div className="w-full max-w-md">
        <div className="mb-6 flex flex-col items-center gap-3 text-center">
          <img src="/logo.png" alt="بوصلة | Bawsala" className="h-16 w-auto object-contain" />
          <p className="text-sm text-text-muted">منصة ذكية لتحليل المبيعات والعملاء</p>
        </div>

        <form onSubmit={onSubmit} className="card space-y-4 p-6">
          <h2 className="text-lg font-bold text-text-main">{t('login.title')}</h2>
          <div>
            <label className="mb-1 block text-sm text-text-muted">{t('login.email')}</label>
            <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required dir="ltr" />
          </div>
          <div>
            <label className="mb-1 block text-sm text-text-muted">{t('login.password')}</label>
            <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required dir="ltr" />
          </div>
          {error && <div className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">{error}</div>}
          <button className="btn-primary w-full" disabled={loading}>
            {loading ? '...' : t('login.submit')}
          </button>
          <p className="text-center text-xs text-text-muted">
            استخدم بيانات المدير المحفوظة في إعدادات التشغيل الآمنة.
          </p>
        </form>
      </div>
    </div>
  );
}
