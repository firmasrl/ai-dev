/**
 * Playwright: answer every `/v1/...` request from the page with the same
 * in-memory FakeApi the unit tests use (src/mocks/fakeApi.ts), so the system
 * tests run against the production build with no back end.
 *
 * Use it with `serviceWorkers: 'block'`: once the PWA's service worker
 * controls a page, Playwright's routes may not see the requests it handles.
 */
import type { Page } from '@playwright/test';

import { FakeApi, type FormLike } from '../../src/mocks/fakeApi';

export async function serveFakeApi(page: Page, fake: FakeApi = new FakeApi()): Promise<FakeApi> {
  await page.route('**/v1/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const contentType = (await request.headerValue('content-type')) ?? '';
    const body = request.postDataBuffer();
    let json: unknown;
    let form: FormLike | undefined;
    if (body && contentType.includes('application/json')) {
      json = JSON.parse(body.toString('utf8'));
    } else if (body && contentType.includes('multipart/form-data')) {
      // Let Node's own Request parse the multipart body.
      form = await new Request(url, {
        method: 'POST',
        headers: { 'content-type': contentType },
        body: new Uint8Array(body),
      }).formData();
    }
    const result = await fake.handle({ method: request.method(), url, json, form });
    await route.fulfill({
      status: result.status,
      contentType: 'application/json',
      body: result.body === undefined ? '' : JSON.stringify(result.body),
    });
  });
  return fake;
}

export { FakeApi };
