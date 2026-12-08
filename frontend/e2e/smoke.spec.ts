import { expect, test } from '@playwright/test';

import { FakeApi, serveFakeApi } from './support/fakeApi';

test('the app opens and is set up as an installable PWA', async ({ page }) => {
  // The front-end test does not need the real API: a logged-out fake answers /v1.
  await serveFakeApi(page, new FakeApi({ signedIn: false }));

  await page.goto('/');

  await expect(page).toHaveTitle('YourMove');
  // With no session the app opens on the log-in screen.
  await expect(page.getByRole('heading', { level: 1, name: 'Log in' })).toBeVisible();

  // The web manifest is linked and lists the icons that make the app installable.
  const manifestHref = await page.locator('link[rel="manifest"]').getAttribute('href');
  expect(manifestHref).toBeTruthy();
  const manifest = await (await page.request.get(manifestHref!)).json();
  expect(manifest.name).toBe('YourMove');
  expect(manifest.display).toBe('standalone');
  expect(manifest.icons.map((icon: { sizes: string }) => icon.sizes)).toEqual(
    expect.arrayContaining(['192x192', '512x512']),
  );

  // The service worker registers and becomes active.
  const swScope = await page.evaluate(async () => {
    const registration = await navigator.serviceWorker.ready;
    return registration.scope;
  });
  expect(swScope).toBe(new URL('/', page.url()).href);
});
