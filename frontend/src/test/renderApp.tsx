import { render } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { vi } from 'vitest';

import { App } from '../App';
import { AppProviders } from '../AppProviders';
import { FakeApi } from '../mocks/fakeApi';
import { createFakeFetch } from '../mocks/fakeFetch';

/**
 * Thursday 10 December 2026, 10:00 on this computer's clock. In the demo data
 * that week has done, missed and planned sessions, and Alex has two goals today.
 */
export const TEST_NOW = new Date('2026-12-10T10:00:00');

/** Fix "now" for Date only; timers stay real so user-event and waitFor work. */
export function freezeTime(now: Date = TEST_NOW): void {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(now);
}

/** Render the whole app at `path`, talking to a fresh fake API (logged in as Alex by default). */
export function renderApp(path: string, fake: FakeApi = new FakeApi()) {
  vi.stubGlobal('fetch', createFakeFetch(fake));
  const user = userEvent.setup();
  const view = render(
    <AppProviders>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </AppProviders>,
  );
  return { fake, user, ...view };
}
