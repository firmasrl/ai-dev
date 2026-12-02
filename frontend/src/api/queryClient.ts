import { QueryClient } from '@tanstack/react-query';

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        // Retry once, not three times: an offline phone should show its
        // offline state quickly rather than spin.
        retry: 1,
        staleTime: 30_000,
      },
    },
  });
}
