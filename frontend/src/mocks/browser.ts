/**
 * `npm run dev:mock`: the app runs in the browser against the FakeApi, with
 * no back end. Loaded by main.tsx only in the "mock" mode, so it is never
 * part of a production build.
 *
 * The fake lives in memory: reloading the page starts again from the demo
 * team, logged in as Alex.
 */
import { FakeApi } from './fakeApi';
import { createFakeFetch } from './fakeFetch';

export function installFakeApi(): FakeApi {
  const fake = new FakeApi();
  const realFetch = window.fetch.bind(window);
  window.fetch = createFakeFetch(fake, { latencyMs: 250, passThrough: realFetch });
  console.info('YourMove: using the fake API (src/mocks). Reload to reset the demo data.');
  return fake;
}
