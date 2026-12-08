/**
 * Who is logged in. The session cookie is httpOnly, so the app asks
 * `GET /v1/me`: a 401 answer means "not logged in" (null), not an error.
 */
import { useQuery, useQueryClient } from '@tanstack/react-query';

import { ApiError } from '../api/client';
import { api } from '../api/endpoints';
import type { Me, TeamRef } from '../api/types';

export const ME_KEY = ['me'] as const;

export function useMe() {
  return useQuery({
    queryKey: ME_KEY,
    queryFn: async (): Promise<Me | null> => {
      try {
        return await api.me();
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          return null;
        }
        throw error;
      }
    },
    staleTime: 5 * 60_000,
  });
}

/** For screens behind <RequireAuth>, which only renders them once `me` is known. */
export function useSignedInMe(): Me {
  const { data } = useMe();
  if (!data) {
    throw new Error('useSignedInMe() used outside <RequireAuth>');
  }
  return data;
}

/** Stage 2 shows one team per member: the first one. */
export function useCurrentTeam(): TeamRef | null {
  return useSignedInMe().teams[0] ?? null;
}

/** After log in, register or log out: replace every cached answer. */
export function useSetSession() {
  const queryClient = useQueryClient();
  return (me: Me | null) => {
    queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== ME_KEY[0] });
    queryClient.setQueryData(ME_KEY, me);
  };
}

/**
 * Where to go after log in. Only paths inside this app are allowed, so a
 * crafted link (`?next=//evil.example`) cannot send the member elsewhere.
 */
export function safeNext(next: string | null): string {
  if (next && next.startsWith('/') && !next.startsWith('//') && !next.startsWith('/\\')) {
    return next;
  }
  return '/';
}
