import { useMutation, useQuery } from '@tanstack/react-query';
import { CheckCircle2, KeyRound, ShieldAlert, Sparkles } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router-dom';

import { extractError } from '@/api/client';
import { invitationsApi } from '@/api/endpoints';

export default function ActivateAccountPage() {
  const { token } = useParams<{ token: string }>();
  const { i18n } = useTranslation();
  const ar = i18n.language.startsWith('ar');

  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);

  const query = useQuery({
    queryKey: ['invitation-check', token],
    queryFn: () => invitationsApi.checkToken(token || ''),
    enabled: !!token,
    retry: false,
  });

  const acceptMutation = useMutation({
    mutationFn: () => invitationsApi.accept(token || '', {
      password,
      password_confirmation: confirmPassword,
    }),
    onSuccess: () => {
      setSuccess(true);
    },
    onError: (e) => {
      setError(extractError(e));
    },
  });

  if (query.isLoading) {
    return (
      <div className="grid min-h-screen place-items-center bg-background px-4">
        <div className="w-full max-w-md space-y-4 rounded-xl border border-border bg-card p-6 shadow-lg text-center">
          <div className="mx-auto h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
          <p className="text-sm text-text-muted">
            {ar ? 'جاري التحقق من رابط الدعوة...' : 'Verifying invitation link...'}
          </p>
        </div>
      </div>
    );
  }

  const data = query.data;

  if (success) {
    return (
      <div className="grid min-h-screen place-items-center bg-background px-4">
        <div className="w-full max-w-md rounded-2xl border border-emerald-500/20 bg-card p-8 shadow-xl text-center space-y-4">
          <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-emerald-500/10 text-emerald-500">
            <CheckCircle2 className="h-10 w-10" />
          </div>
          <h1 className="text-2xl font-extrabold">{ar ? 'تم تفعيل الحساب بنجاح!' : 'Account Activated!'}</h1>
          <p className="text-sm text-text-muted">
            {ar
              ? 'تم ضبط كلمة المرور الخاصة بك وتفعيل الحساب. يمكنك الآن تسجيل الدخول لاستخدام منصة بوصلة.'
              : 'Your password has been set and your account is active. You can now sign in to Bosla.'}
          </p>
          <Link
            to="/login"
            className="btn-primary mt-4 inline-flex w-full justify-center py-3 text-base font-bold shadow-md"
          >
            {ar ? 'الانتقال إلى صفحة الدخول' : 'Go to Login'}
          </Link>
        </div>
      </div>
    );
  }

  if (!data || !data.is_valid) {
    return (
      <div className="grid min-h-screen place-items-center bg-background px-4">
        <div className="w-full max-w-md rounded-2xl border border-danger/20 bg-card p-8 shadow-xl text-center space-y-4">
          <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-danger/10 text-danger">
            <ShieldAlert className="h-10 w-10" />
          </div>
          <h1 className="text-xl font-bold">{ar ? 'رابط الدعوة غير صالح أو منتهي' : 'Invalid or Expired Link'}</h1>
          <p className="text-sm text-text-muted">
            {ar ? data?.message_ar || 'عذرًا، لا يمكن استخدام هذا الرابط لتفعيل الحساب.' : data?.message_en || 'Sorry, this invitation link cannot be used.'}
          </p>
          <Link
            to="/login"
            className="btn-outline mt-4 inline-flex w-full justify-center py-2.5 text-sm font-semibold"
          >
            {ar ? 'العودة لصفحة الدخول' : 'Back to Login'}
          </Link>
        </div>
      </div>
    );
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setError('');

    if (password.length < 8) {
      setError(ar ? 'كلمة المرور يجب أن تكون 8 أحرف على الأقل.' : 'Password must be at least 8 characters long.');
      return;
    }

    if (password !== confirmPassword) {
      setError(ar ? 'كلمتا المرور غير متطابقتين.' : 'Passwords do not match.');
      return;
    }

    acceptMutation.mutate();
  };

  return (
    <div className="grid min-h-screen place-items-center bg-background px-4 py-8">
      <div className="w-full max-w-md space-y-6 rounded-2xl border border-border bg-card p-8 shadow-xl">
        <div className="text-center space-y-2">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <KeyRound className="h-6 w-6" />
          </div>
          <h1 className="text-2xl font-extrabold">{ar ? 'تفعيل الحساب' : 'Activate Account'}</h1>
          <p className="text-xs text-text-muted">
            {ar
              ? `مرحبًا ${data.user_name || ''}، يرجى تعيين كلمة المرور لتكتمل دعوتك إلى "${data.organization_name || ''}"`
              : `Hello ${data.user_name || ''}, please set your password to join "${data.organization_name || ''}"`}
          </p>
        </div>

        <form className="space-y-4" onSubmit={handleSubmit}>
          <div>
            <label className="block text-xs font-semibold text-text-muted mb-1">
              {ar ? 'البريد الإلكتروني' : 'Email Address'}
            </label>
            <input
              type="text"
              disabled
              value={data.email || ''}
              className="input w-full bg-muted/40 cursor-not-allowed text-sm"
              dir="ltr"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-text-muted mb-1">
              {ar ? 'كلمة المرور الجديدة' : 'New Password'}
            </label>
            <input
              required
              type="password"
              dir="ltr"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="input w-full text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-text-muted mb-1">
              {ar ? 'تأكيد كلمة المرور' : 'Confirm Password'}
            </label>
            <input
              required
              type="password"
              dir="ltr"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="••••••••"
              className="input w-full text-sm"
            />
          </div>

          {error && (
            <div role="alert" className="rounded-lg bg-danger/10 p-3 text-xs font-medium text-danger border border-danger/20">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={acceptMutation.isPending}
            className="btn-primary w-full py-3 text-sm font-bold shadow-md flex items-center justify-center gap-2"
          >
            {acceptMutation.isPending ? (
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
            ) : (
              <Sparkles className="h-4 w-4" />
            )}
            {ar ? 'تفعيل الحساب وحفظ كلمة المرور' : 'Activate & Save Password'}
          </button>
        </form>
      </div>
    </div>
  );
}
