import { useQuery } from '@tanstack/react-query';

import { getHealth } from '../api/client';

/** Placeholder home page: shows that the app, router and API wiring work. */
export function HomePage() {
  const health = useQuery({ queryKey: ['health'], queryFn: getHealth });

  let apiStatus: string;
  if (health.isPending) {
    apiStatus = 'checking…';
  } else if (health.isError) {
    apiStatus = 'not reachable';
  } else {
    apiStatus = health.data.status;
  }

  return (
    <main className="page">
      <h1>YourMove</h1>
      <p>Keep each other moving towards your goals.</p>
      <p className="muted">Project skeleton – features arrive in the next build steps.</p>
      <p role="status" aria-live="polite">
        API: {apiStatus}
      </p>
    </main>
  );
}
