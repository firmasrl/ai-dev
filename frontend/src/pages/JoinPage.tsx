import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Link, useParams } from 'react-router';

import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import type { Me, RedeemResult } from '../api/types';
import { ME_KEY, useSignedInMe } from '../auth/session';
import { FormError } from '../components/States';

/**
 * Opening an invite link (Stage 1 Figure 9). RequireAuth has already sent a
 * visitor without an account to log in or register, and back here after.
 * Joining needs one deliberate tap, so a link preview can never join anyone.
 */
export function JoinPage() {
  const { code = '' } = useParams();
  const me = useSignedInMe();
  const queryClient = useQueryClient();

  const join = useMutation({
    mutationFn: () => api.redeemInvite(code),
    onSuccess: (result: RedeemResult) => {
      queryClient.setQueryData<Me | null>(ME_KEY, (old) =>
        old && !old.teams.some((team) => team.id === result.team.id)
          ? { ...old, teams: [...old.teams, result.team] }
          : old,
      );
      void queryClient.invalidateQueries({ queryKey: ME_KEY });
    },
  });

  const failed = join.error instanceof ApiError ? join.error.status : null;

  return (
    <main className="auth-page">
      <p className="brand brand--large">YourMove</p>
      <h1>Join a team</h1>
      {join.data ? (
        <div role="status" className="notice notice--success">
          <p>
            <span aria-hidden="true">✓ </span>
            {join.data.result === 'JOINED'
              ? `You joined ${join.data.team.name}.`
              : `You are already a member of ${join.data.team.name}.`}
          </p>
          <Link to="/" className="btn btn--primary btn--block">
            Open the timeline
          </Link>
        </div>
      ) : (
        <>
          <p>
            Hi {me.displayName}, a teammate has invited you to a team on YourMove. You will see each
            other&apos;s goals on one shared timeline.
          </p>
          <FormError error={join.error} />
          {failed === 410 || failed === 409 ? (
            <p>
              Ask your teammate to send a new link. <Link to="/">Go to your timeline</Link>
            </p>
          ) : (
            <button
              type="button"
              className="btn btn--primary btn--block"
              onClick={() => join.mutate()}
              disabled={join.isPending}
            >
              {join.isPending ? 'Joining…' : 'Join team'}
            </button>
          )}
        </>
      )}
    </main>
  );
}
