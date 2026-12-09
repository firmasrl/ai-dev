import { useMutation } from '@tanstack/react-query';
import { NavLink, Outlet, useNavigate } from 'react-router';

import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import { useSetSession } from '../auth/session';
import { FormError } from './States';

/**
 * The frame around every signed-in screen: a top bar and the bottom tab bar
 * of the Stage 1 navigation map (§7.2). Only the tabs that exist in Stage 2
 * are shown; Summary and Settings come later.
 */
export function AppShell() {
  const setSession = useSetSession();
  const navigate = useNavigate();
  const signOut = () => {
    setSession(null);
    void navigate('/login', { replace: true });
  };
  const logout = useMutation({
    mutationFn: api.logout,
    onSuccess: signOut,
    // Any answer from the server (even "already logged out") ends the session. With no
    // connection the server session and its cookie live on, so the member stays signed
    // in and is told why: on a shared phone, "logged out" must be true.
    onError: (error) => {
      if (!(error instanceof ApiError && error.status === 0)) {
        signOut();
      }
    },
  });

  return (
    <div className="shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="topbar">
        <span className="brand">YourMove</span>
        <button
          type="button"
          className="btn btn--quiet"
          onClick={() => logout.mutate()}
          disabled={logout.isPending}
        >
          Log out
        </button>
      </header>
      <FormError error={logout.error} />
      <main id="main" className="shell-main" tabIndex={-1}>
        <Outlet />
      </main>
      <nav className="tabbar" aria-label="Main">
        <NavLink to="/" end className="tab">
          <span aria-hidden="true" className="tab-icon">
            ▤
          </span>
          Timeline
        </NavLink>
        <NavLink to="/team" className="tab">
          <span aria-hidden="true" className="tab-icon">
            👥
          </span>
          Team
        </NavLink>
      </nav>
    </div>
  );
}
