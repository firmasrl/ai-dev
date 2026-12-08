import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Navigate } from 'react-router';

import { api } from '../api/endpoints';
import { useCurrentTeam, useSignedInMe } from '../auth/session';
import { ErrorState, FormError, LoadingState } from '../components/States';
import { formatShortDay, toIsoDate } from '../lib/dates';

const MAX_MEMBERS = 8;

/** The Team tab: members, and invite links for the owner (FR-01, FU-06, FU-07). */
export function TeamPage() {
  const me = useSignedInMe();
  const team = useCurrentTeam();
  const members = useQuery({
    queryKey: ['members', team?.id],
    queryFn: () => api.members(team!.id),
    enabled: team !== null,
  });
  const invite = useMutation({ mutationFn: () => api.createInvite(team!.id) });
  const [copied, setCopied] = useState(false);

  if (!team) {
    return <Navigate to="/" replace />;
  }

  const link = invite.data ? new URL(invite.data.url, window.location.origin).href : null;
  const full = (members.data?.members.length ?? 0) >= MAX_MEMBERS;

  async function copy() {
    if (link && navigator.clipboard) {
      await navigator.clipboard.writeText(link);
      setCopied(true);
    }
  }

  return (
    <div className="page">
      <h1>{team.name}</h1>
      <section aria-labelledby="members-heading">
        <h2 id="members-heading" className="section-title">
          Members
          {members.data && ` · ${members.data.members.length} of ${MAX_MEMBERS}`}
        </h2>
        {members.isPending ? (
          <LoadingState />
        ) : members.isError ? (
          <ErrorState error={members.error} onRetry={() => void members.refetch()} />
        ) : (
          <ul className="member-list">
            {members.data.members.map((member) => (
              <li key={member.id} className="card member">
                <span className="avatar" aria-hidden="true">
                  {member.displayName.charAt(0).toUpperCase()}
                </span>
                <span>
                  {member.displayName}
                  {member.id === me.id && ' (you)'}
                </span>
                {member.role === 'OWNER' && <span className="small">Owner</span>}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="invite-heading">
        <h2 id="invite-heading" className="section-title">
          Invite a teammate
        </h2>
        {team.role !== 'OWNER' ? (
          <p className="hint">Only the team owner can invite people.</p>
        ) : full ? (
          <p className="hint">The team is full ({MAX_MEMBERS} members).</p>
        ) : (
          <>
            <p className="hint">
              Each link works once and for 7 days. Send it to one person, for example in Telegram.
            </p>
            <FormError error={invite.error} />
            {link && invite.data ? (
              <div className="invite">
                <label htmlFor="invite-link">Invite link</label>
                <input id="invite-link" readOnly value={link} onFocus={(e) => e.target.select()} />
                <p className="small">
                  Valid until {formatShortDay(toIsoDate(new Date(invite.data.expiresAt)))}.
                </p>
                <div className="button-row">
                  <button type="button" className="btn btn--primary" onClick={() => void copy()}>
                    Copy link
                  </button>
                  <button
                    type="button"
                    className="btn btn--quiet"
                    onClick={() => {
                      setCopied(false);
                      invite.mutate();
                    }}
                  >
                    New link
                  </button>
                </div>
                <p role="status" className="small">
                  {copied ? 'Link copied.' : ''}
                </p>
              </div>
            ) : (
              <button
                type="button"
                className="btn btn--primary btn--block"
                onClick={() => invite.mutate()}
                disabled={invite.isPending}
              >
                Create invite link
              </button>
            )}
          </>
        )}
      </section>
    </div>
  );
}
