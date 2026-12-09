import '@testing-library/jest-dom/vitest';
import { cleanup, configure } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

// findBy… and waitFor give up after 1 second by default. On a busy PC or a shared CI
// machine the first screen can take longer to load from the fake API, and the W2 test
// failed that way once (AI_LOG entry 4). 3 seconds stays under Vitest's 5-second test limit.
configure({ asyncUtilTimeout: 3000 });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});
