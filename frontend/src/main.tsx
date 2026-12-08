import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';

import { App } from './App';
import { AppProviders } from './AppProviders';
import './index.css';

async function start() {
  // `npm run dev:mock` runs Vite in the "mock" mode: answer /v1 from the
  // in-memory fake instead of the FastAPI server. In any other mode this
  // branch is removed from the bundle.
  if (import.meta.env.MODE === 'mock') {
    const { installFakeApi } = await import('./mocks/browser');
    installFakeApi();
  }

  const rootElement = document.getElementById('root');
  if (!rootElement) {
    throw new Error('Root element #root is missing from index.html');
  }

  createRoot(rootElement).render(
    <StrictMode>
      <AppProviders>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </AppProviders>
    </StrictMode>,
  );
}

void start();
