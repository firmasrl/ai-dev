import { expect, test, type Browser, type Page } from '@playwright/test';

/**
 * ST-01 (system / acceptance test, two browsers) against the REAL back end:
 * register → invite → join → create goal → complete with proof → teammate sees it and reacts.
 * Requirements: FR-01, FR-02, FR-03, FR-04, FR-06, FR-11. Stage 1 acceptance tests AT01-AT04.
 *
 * Needs the FastAPI server on 127.0.0.1:8000 with its PostgreSQL database
 * (README "Run the back end"), so it only runs when E2E_REAL_API=1:
 *
 *   $env:E2E_REAL_API = "1"; npx playwright test st01
 *
 * It makes two made-up members with fresh example.com addresses each run, so it can be
 * run again on the same database. Screenshots go to docs/evidence/st01/ (report evidence).
 */
test.skip(process.env.E2E_REAL_API !== '1', 'Set E2E_REAL_API=1 with the back end running.');

const PASSWORD = 'correct horse battery'; // test-only, the same as backend/tests/api_helpers.py
const EVIDENCE = '../docs/evidence/st01';
const run = Date.now().toString(36);

async function phone(browser: Browser): Promise<Page> {
  const context = await browser.newContext({
    viewport: { width: 360, height: 740 },
    hasTouch: true,
    isMobile: true,
    serviceWorkers: 'block',
  });
  return context.newPage();
}

async function snap(page: Page, name: string) {
  await page.screenshot({ path: `${EVIDENCE}/${name}.png`, fullPage: true });
}

async function register(page: Page, name: string) {
  await page.getByLabel('Your name').fill(name);
  await page.getByLabel('Email').fill(`${name.toLowerCase()}.${run}@example.com`);
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Create account' }).tap();
}

test('ST-01: two members, from sign-up to encouragement, on the real API', async ({ browser }) => {
  test.setTimeout(90_000);
  const alex = await phone(browser);
  const sam = await phone(browser);

  // 1. Alex registers and starts a team (FR-01).
  await alex.goto('/register');
  await register(alex, 'Alex');
  await alex.getByLabel('Team name').fill('Weekly Movers');
  await alex.getByRole('button', { name: 'Create team' }).tap();
  await expect(alex.getByRole('heading', { name: 'Weekly Movers' })).toBeVisible();
  await snap(alex, '01-alex-team-created');

  // 2. Alex makes a single-use invite link (FU-06).
  await alex.goto('/team');
  await alex.getByRole('button', { name: 'Create invite link' }).tap();
  const link = await alex.getByLabel('Invite link').inputValue();
  expect(link).toMatch(/\/join\/[A-Za-z0-9_-]{22}$/);
  await snap(alex, '02-alex-invite-link');

  // 3. Sam opens the link, creates an account on the way, and joins.
  await sam.goto(new URL(link).pathname);
  await sam.getByRole('link', { name: 'Create an account' }).tap();
  await register(sam, 'Sam');
  await sam.getByRole('button', { name: 'Join team' }).tap();
  await expect(sam.getByText(/Weekly Movers/).first()).toBeVisible();
  await snap(sam, '03-sam-joined');

  // 4. Alex creates a goal (FR-02). The editor's default is a one-off goal from today.
  await alex.goto('/goals/new');
  await alex.getByRole('textbox', { name: 'Title' }).fill('Gym');
  await alex.getByLabel('Category').selectOption('FITNESS');
  await alex.getByRole('button', { name: 'Save goal' }).tap();
  await expect(alex.getByText('Goal “Gym” created.')).toBeVisible();

  // 5. Alex completes it with a note as proof (FR-04, FR-11, W2).
  const today = alex.getByRole('region', { name: /^Today/ });
  await today.getByRole('button', { name: 'Done: Gym' }).tap();
  const sheet = alex.getByRole('dialog', { name: 'Complete “Gym”' });
  await sheet.getByLabel('Note (optional)').fill('Leg day done');
  await snap(alex, '04-alex-proof-sheet');
  await sheet.getByRole('button', { name: 'Complete' }).tap();
  await expect(alex.getByText('“Gym” is done. Nice work!')).toBeVisible();
  await snap(alex, '05-alex-done');

  // 6. Sam sees it on the shared timeline (FR-03) and opens the goal (W3).
  await sam.goto('/');
  const alexLane = sam.getByRole('region', { name: /^Alex/ });
  await alexLane
    .getByRole('link', { name: /^Gym, done/ })
    .first()
    .tap();
  await expect(sam.getByRole('heading', { level: 1, name: 'Gym · Alex' })).toBeVisible();
  await expect(sam.getByText('“Leg day done”')).toBeVisible();

  // 7. Sam reacts and writes a message (FR-06).
  await sam.getByRole('button', { name: 'applause: 0. Add yours' }).tap();
  await expect(sam.getByRole('button', { name: /^applause: 1, including yours/ })).toBeVisible();
  await sam.getByLabel('Write a short message to Alex').fill('Nice one, Alex!');
  await sam.getByRole('button', { name: 'Send' }).tap();
  await expect(sam.getByText('Nice one, Alex!')).toBeVisible();
  await snap(sam, '06-sam-encouraged');

  // 8. Alex sees the encouragement on the goal.
  await alex.goto('/');
  await alex
    .getByRole('region', { name: /^Alex/ })
    .getByRole('link', { name: /^Gym, done/ })
    .first()
    .tap();
  await expect(alex.getByText('Nice one, Alex!')).toBeVisible();
  await snap(alex, '07-alex-sees-encouragement');
});
