import { useMutation } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router';

import { api } from '../api/endpoints';
import { LIMITS } from '../api/types';
import { safeNext, useMe, useSetSession } from '../auth/session';
import { FieldError, FormError, LoadingState } from '../components/States';
import { textLength } from '../lib/text';

function phoneTimeZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
}

interface Errors {
  displayName?: string;
  email?: string;
  password?: string;
}

function validate(displayName: string, email: string, password: string): Errors {
  const errors: Errors = {};
  const name = displayName.trim();
  if (!name) {
    errors.displayName = 'Enter the name your teammates will see.';
  } else if (textLength(name) > LIMITS.displayName) {
    errors.displayName = `A display name can have at most ${LIMITS.displayName} characters.`;
  }
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
    errors.email = 'Enter a valid email address.';
  }
  if (password.length < LIMITS.passwordMin) {
    errors.password = `Use at least ${LIMITS.passwordMin} characters.`;
  } else if (password.length > LIMITS.passwordMax) {
    errors.password = `Use at most ${LIMITS.passwordMax} characters.`;
  }
  return errors;
}

export function RegisterPage() {
  const [params] = useSearchParams();
  const next = safeNext(params.get('next'));
  const me = useMe();
  const setSession = useSetSession();
  const navigate = useNavigate();
  const [displayName, setDisplayName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [tried, setTried] = useState(false);
  const timeZone = phoneTimeZone();

  const register = useMutation({
    mutationFn: api.register,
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

  const errors = tried ? validate(displayName, email, password) : {};

  function submit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    const found = validate(displayName, email, password);
    if (Object.keys(found).length > 0) {
      const first = Object.keys(found)[0];
      document.getElementById(`register-${first}`)?.focus();
      return;
    }
    register.mutate({
      displayName: displayName.trim(),
      email: email.trim(),
      password,
      timeZone,
    });
  }

  return (
    <main className="auth-page">
      <p className="brand brand--large">YourMove</p>
      <h1>Create an account</h1>
      <form onSubmit={submit} className="form" noValidate>
        <div className="field">
          <label htmlFor="register-displayName">Your name</label>
          <input
            id="register-displayName"
            autoComplete="nickname"
            value={displayName}
            onChange={(event) => setDisplayName(event.target.value)}
            aria-invalid={errors.displayName ? true : undefined}
            aria-describedby={errors.displayName ? 'register-displayName-error' : undefined}
          />
          <FieldError id="register-displayName-error" message={errors.displayName} />
        </div>
        <div className="field">
          <label htmlFor="register-email">Email</label>
          <input
            id="register-email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            aria-invalid={errors.email ? true : undefined}
            aria-describedby={errors.email ? 'register-email-error' : undefined}
          />
          <FieldError id="register-email-error" message={errors.email} />
        </div>
        <div className="field">
          <label htmlFor="register-password">Password</label>
          <input
            id="register-password"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            aria-invalid={errors.password ? true : undefined}
            aria-describedby={
              errors.password
                ? 'register-password-error register-password-hint'
                : 'register-password-hint'
            }
          />
          <p id="register-password-hint" className="hint">
            At least {LIMITS.passwordMin} characters.
          </p>
          <FieldError id="register-password-error" message={errors.password} />
        </div>
        <p className="hint">
          Your time zone: <strong>{timeZone}</strong> (from this device). Reminders and the
          &ldquo;missed&rdquo; check use it.
        </p>
        <FormError error={register.error} />
        <button type="submit" className="btn btn--primary btn--block" disabled={register.isPending}>
          {register.isPending ? 'Creating your account…' : 'Create account'}
        </button>
      </form>
      <p>
        Already have an account? <Link to={`/login?next=${encodeURIComponent(next)}`}>Log in</Link>
      </p>
    </main>
  );
}
