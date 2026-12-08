import { useMutation } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router';

import { api } from '../api/endpoints';
import { safeNext, useMe, useSetSession } from '../auth/session';
import { FormError, LoadingState } from '../components/States';

export function LoginPage() {
  const [params] = useSearchParams();
  const next = safeNext(params.get('next'));
  const me = useMe();
  const setSession = useSetSession();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  const login = useMutation({
    mutationFn: api.login,
    onSuccess: (data) => {
      setSession(data);
      void navigate(next, { replace: true });
    },
  });

  if (me.isPending) {
    return <LoadingState />;
  }
  if (me.data) {
    return <Navigate to={next} replace />;
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    login.mutate({ email: email.trim(), password });
  }

  return (
    <main className="auth-page">
      <p className="brand brand--large">YourMove</p>
      <h1>Log in</h1>
      {next.startsWith('/join/') && (
        <p className="notice">Log in or create an account to join your teammate&apos;s team.</p>
      )}
      <form onSubmit={submit} className="form" noValidate>
        <div className="field">
          <label htmlFor="login-email">Email</label>
          <input
            id="login-email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="login-password">Password</label>
          <input
            id="login-password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </div>
        <FormError error={login.error} />
        <button
          type="submit"
          className="btn btn--primary btn--block"
          disabled={login.isPending || !email.trim() || !password}
        >
          {login.isPending ? 'Logging in…' : 'Log in'}
        </button>
      </form>
      <p>
        New to YourMove?{' '}
        <Link to={`/register?next=${encodeURIComponent(next)}`}>Create an account</Link>
      </p>
    </main>
  );
}
