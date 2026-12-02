import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';

import { App } from './App';
import { AppProviders } from './AppProviders';

function renderAt(path: string) {
  return render(
    <AppProviders>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </AppProviders>,
  );
}

describe('App skeleton', () => {
  it('shows the home page and the API health reported by /v1/health', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: 'ok', version: '0.1.0' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );
    vi.stubGlobal('fetch', fetchMock);

    renderAt('/');

    expect(screen.getByRole('heading', { level: 1, name: 'YourMove' })).toBeInTheDocument();
    expect(await screen.findByText('API: ok')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith('/v1/health', expect.anything());
  });
});
