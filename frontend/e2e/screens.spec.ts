import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Locator, type Page } from '@playwright/test';

import { serveFakeApi } from './support/fakeApi';

// A phone-sized screen with touch, like the Android phones in the Stage 1
// acceptance tests (360 × 740, as in the wireframes).
test.use({
  viewport: { width: 360, height: 740 },
  hasTouch: true,
  isMobile: true,
  serviceWorkers: 'block',
});

const WCAG_21_AA = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

async function openHome(page: Page) {
  await serveFakeApi(page);
  await page.goto('/');
  const today = page.getByRole('region', { name: /^Today/ });
  await expect(today.getByRole('button', { name: /^Done/ }).first()).toBeVisible();
  return today;
}

/** Axe results reduced to what is needed to fix a failure. */
async function axeViolations(page: Page, include?: string) {
  let builder = new AxeBuilder({ page }).withTags(WCAG_21_AA);
  if (include) {
    builder = builder.include(include);
  }
  const results = await builder.analyze();
  return results.violations.map((violation) => ({
    rule: violation.id,
    impact: violation.impact,
    nodes: violation.nodes.map((node) => node.target.join(' ')),
  }));
}

test('UX-01: the proof sheet opens in 2 taps or fewer from the home screen (NFR-02)', async ({
  page,
}) => {
  const today = await openHome(page);
  let taps = 0;
  const tap = async (target: Locator) => {
    taps += 1;
    await target.tap();
  };

  await tap(today.getByRole('button', { name: /^Done/ }).first());

  await expect(page.getByRole('dialog', { name: /^Complete “/ })).toBeVisible();
  expect(taps).toBeLessThanOrEqual(2);
  test.info().annotations.push({ type: 'taps to the proof sheet', description: String(taps) });
});

test('W2: completing with a note closes the sheet and shows the goal as done', async ({ page }) => {
  const today = await openHome(page);
  const done = today.getByRole('button', { name: /^Done/ }).first();
  const title = ((await done.getAttribute('aria-label')) ?? '').replace(/^Done: /, '');

  await done.tap();
  const sheet = page.getByRole('dialog', { name: `Complete “${title}”` });
  await expect(sheet.getByRole('button', { name: 'Complete' })).toBeDisabled();
  await sheet.getByLabel('Note (optional)').fill('Done on the train');
  await sheet.getByRole('button', { name: 'Complete' }).tap();

  await expect(sheet).toBeHidden();
  await expect(page.getByText(`“${title}” is done. Nice work!`)).toBeVisible();
});

test('NF-01: W1 timeline has no WCAG 2.1 A or AA failures (axe)', async ({ page }) => {
  await openHome(page);

  expect(await axeViolations(page)).toEqual([]);
});

test('NF-01: W2 proof sheet has no WCAG 2.1 A or AA failures (axe)', async ({ page }) => {
  const today = await openHome(page);
  await today.getByRole('button', { name: /^Done/ }).first().tap();
  const sheet = page.getByRole('dialog', { name: /^Complete “/ });
  await expect(sheet).toBeVisible();

  // The sheet as it opens (Complete disabled, with its reason) …
  expect(await axeViolations(page, '.sheet')).toEqual([]);

  // … and with level 2 chosen and a note typed.
  await sheet.getByText('2 · Photo').tap();
  await sheet.getByLabel('Note (optional)').fill('Leg day done');
  expect(await axeViolations(page, '.sheet')).toEqual([]);
});

test('NF-01: W3 goal detail has no WCAG 2.1 A or AA failures (axe)', async ({ page }) => {
  await openHome(page);
  const samLane = page.getByRole('region', { name: /^Sam/ });
  await samLane
    .getByRole('link', { name: /^Gym, done/ })
    .first()
    .tap();
  await expect(page.getByRole('heading', { level: 1, name: 'Gym · Sam' })).toBeVisible();

  expect(await axeViolations(page)).toEqual([]);
});

test('RT-01: no points, ranking or winner appear on the timeline (FR-10 Won’t)', async ({
  page,
}) => {
  await openHome(page);

  const text = (await page.locator('body').innerText()).toLowerCase();
  for (const word of ['points', 'rank', 'winner', 'leaderboard', 'score']) {
    expect(text, `"${word}" should not appear`).not.toContain(word);
  }
});
