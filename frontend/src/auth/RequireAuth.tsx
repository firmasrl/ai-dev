import { Navigate, Outlet, useLocation } from 'react-router';

import { LoadingState, ErrorState } from '../components/States';
import { useMe } from './session';

/** Screens inside this route need a logged-in member; others go to log in first. */
export function RequireAuth() {
  const me = useMe();
  const location = useLocation();

  if (me.isPending) {
    return <LoadingState label="Opening YourMove…" />;
  }
  if (me.isError) {
    return <ErrorState error={me.error} onRetry={() => void me.refetch()} />;
  }
  if (!me.data) {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }
  return <Outlet />;
}
