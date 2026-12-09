import { screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { FakeApi } from '../mocks/fakeApi';
import { createFakeFetch } from '../mocks/fakeFetch';
import { renderApp } from '../test/renderApp';

describe('log out', () => {
  it('ends the session and goes to the log-in screen', async () => {
    const { user, fake } = renderApp('/');

    await user.click(await screen.findByRole('button', { name: 'Log out' }));

    expect(await screen.findByRole('heading', { level: 1, name: 'Log in' })).toBeInTheDocument();
    expect(fake.log.some((request) => request.path === '/v1/auth/logout')).toBe(true);
  });

  it('stays signed in and says why when there is no connection (shared phone)', async () => {
    const fake = new FakeApi();
    const { user } = renderApp('/', fake);
    const online = createFakeFetch(fake);
    vi.stubGlobal('fetch', (input: RequestInfo | URL, init?: RequestInit) =>
      String(input).includes('/v1/auth/logout')
        ? Promise.reject(new TypeError('Failed to fetch'))
        : online(input, init),
    );

    await user.click(await screen.findByRole('button', { name: 'Log out' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No connection. Check your internet and try again.',
    );
    expect(screen.getByRole('button', { name: 'Log out' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 1, name: 'Log in' })).not.toBeInTheDocument();
  });
});
