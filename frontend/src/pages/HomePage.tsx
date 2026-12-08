import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { api } from '../api/endpoints';
import { LIMITS, type Me } from '../api/types';
import { ME_KEY, useCurrentTeam, useSignedInMe } from '../auth/session';
import { FieldError, FormError } from '../components/States';
import { textLength } from '../lib/text';
import { TimelinePage } from './TimelinePage';

/** Home: the team timeline (W1), or "start a team" for a member without one. */
export function HomePage() {
  const me = useSignedInMe();
  const team = useCurrentTeam();
  if (!team) {
    return <StartTeam />;
  }
  return <TimelinePage me={me} team={team} />;
}

function StartTeam() {
  const queryClient = useQueryClient();
  const [name, setName] = useState('');
  const [tried, setTried] = useState(false);
  const create = useMutation({
    mutationFn: api.createTeam,
    onSuccess: (team) => {
      queryClient.setQueryData<Me | null>(ME_KEY, (old) =>
        old ? { ...old, teams: [...old.teams, team] } : old,
      );
    },
  });

  const trimmed = name.trim();
  const error = !tried
    ? null
    : !trimmed
      ? 'Give the team a name.'
      : textLength(trimmed) > LIMITS.teamName
        ? `A team name can have at most ${LIMITS.teamName} characters.`
        : null;

  function submit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    if (trimmed && textLength(trimmed) <= LIMITS.teamName) {
      create.mutate(trimmed);
    }
  }

  return (
    <div className="page">
      <h1>Start your team</h1>
      <p>
        A team is the people you share goals with, up to 8. Create one and invite your teammate from
        the Team tab.
      </p>
      <form onSubmit={submit} className="form" noValidate>
        <div className="field">
          <label htmlFor="team-name">Team name</label>
          <input
            id="team-name"
            value={name}
            placeholder="e.g. Weekly Movers"
            onChange={(event) => setName(event.target.value)}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? 'team-name-error' : undefined}
          />
          <FieldError id="team-name-error" message={error} />
        </div>
        <FormError error={create.error} />
        <button type="submit" className="btn btn--primary btn--block" disabled={create.isPending}>
          Create team
        </button>
      </form>
      <p className="hint">
        Got an invite link from a teammate? Open it to join their team instead.
      </p>
    </div>
  );
}
