import { QueryClientProvider } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';

import { createQueryClient } from './api/queryClient';

/** App-wide providers. Tests wrap components in the same providers. */
export function AppProviders({ children }: { children: ReactNode }) {
  // One client per mounted app, so tests never share cached answers.
  const [queryClient] = useState(createQueryClient);
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}
