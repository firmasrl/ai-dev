# AI log – YourMove Stage 2

Every use of an AI tool on this project gets one row, written on the day it happens. The log is
evidence for the Stage 2 report (§5, critical evaluation of AI output), so record what really
happened, including rejected or corrected output.

**How to fill it in**

- **Activity:** generation, completion, explanation, debugging or refactoring.
- **Prompt:** the prompt itself, or a reference (P-01 …) to the full text under *Prompts* below.
- **Decision:** accept, modify or reject, with a reason in a few words.
- **Checked by:** what you did to be sure the output is right (tests, reading the code, running it).
- **Commit:** the commit that holds the AI output. Commit AI-generated code on its own, before your
  changes, so the next commit's diff shows exactly what you changed.
- Take screenshots of the AI conversation at the time; they cannot be recreated later. Save them in
  the report's evidence folder and note the file name under *Notes*.

| # | Date | Tool | Activity | Prompt | Output (summary) | Decision | Checked by | Commit |
|---|---|---|---|---|---|---|---|---|
| 1 | 2026-12-02 | Claude Code (model Claude Opus 5.5), Claude desktop app | Generation (project scaffolding) | P-01 | Runnable empty skeleton: FastAPI back end in layers (`domain`, `ports`, `adapters`, `api`) with `GET /v1/health`, settings, Alembic with an empty first migration, pytest + coverage, Ruff; React + TypeScript PWA front end (React Router, TanStack Query, vite-plugin-pwa, Dexie) with a Vitest test and a Playwright smoke test; PostgreSQL 16 in Docker Compose; `.env.example`; `.gitignore`; GitHub Actions CI; README. No business features. | Accepted as the first commit, before any change by the students. The pair still has to review it (see notes 1a–1h). | Note 1g. The database part is **not yet checked**: Docker was not installed. | First commit of the repository (`git log --reverse`) |
| 2 | 2026-12-08 | Claude Code (model Claude Opus 5.5), Claude desktop app | Generation (business rules and unit tests) | P-02 | Build step 2: the business core in plain Python, in `app/domain` (recurrence, goals, occurrence states, completion with proof strategies, encouragement, teams and invites, notification timing, weekly summary), a `Clock` port with a system adapter, and 140 new unit tests (UT-01 to UT-08 and more) using a fixed clock. No database or API yet. | Accepted as its own commit, before any change by the students. The pair still has to review the assumptions in notes 2a–2g. | Note 2h: Ruff clean; pytest 145 passed, coverage 98% (gate 80%); the layering test confirms `app/domain` imports no framework. | The commit "feat: business core in plain Python (build step 2)" |
| 3 | 2026-12-08 | Claude Code (model Claude Opus 5.5), Claude desktop app | Generation (API contract, screens and tests) | P-03 | Build step 5, front end only, on the branch `screens-w1-w3`: the API contract `docs/api-contract.md`; a typed API client (`frontend/src/api/`); an in-memory fake of the API used by dev mode, Vitest and Playwright, with made-up personas; screens for log in, register, join by invite, W1 (week timeline and Today list), W2 (proof sheet), W3 (goal detail with proof, reactions and messages), the goal editor and the team page; a Vitest file per screen and Playwright checks (UX-01, axe, RT-01). Not yet connected to the real back end. | Accepted as two commits of its own (contract, then code), before any change by the students. Not merged into `main`: the user decides. The pair still has to review notes 3a–3k. | Note 3l: ESLint and Prettier clean; Vitest 59 passed; Playwright 7 passed, UX-01 in 1 tap, axe 0 WCAG 2.1 A/AA failures on W1, W2 and W3. **Not yet checked** against the real back end or on a phone. | `83b07fe` (contract) and `8936e4e` (code), branch `screens-w1-w3` |

## Notes

### Entry 1 – scaffolding

Where the AI output differs from the prompt, and why (useful for report §5):

- **1a. SQLAlchemy pinned to 2.0.x.** The newest release on PyPI was 2.1.9. The approved design
  names SQLAlchemy 2.0, so the AI pinned `>=2.0.58,<2.1` to keep the build faithful to the design.
- **1b. TypeScript pinned to 6.0, not the newest 7.0.** `typescript-eslint` 8.74 only supports
  TypeScript below 6.1, so the newest TypeScript would have broken linting.
- **1c. Two extra back-end tests besides the health test.** With only the health test, the 80%
  coverage gate (NFR-09) failed at 59%, because `config.py` was never run. The AI first set the gate
  and then had to deal with it failing. Instead of lowering the gate, it added
  `tests/test_config.py`, which checks a real rule: the database URL has no built-in default, so a
  password cannot be hidden in the code. It also added `tests/test_layering.py`, which fails if
  `app/domain` or `app/ports` imports FastAPI, SQLAlchemy or the outer layers. That turns the layered
  design rule into a check the tests enforce.
- **1d. `httpx2` instead of `httpx`.** The first run gave a deprecation warning: Starlette 1.10's
  `TestClient` now expects `httpx2`. The AI checked Starlette's source and switched the dependency.
- **1e. ESLint and Prettier added** to the front end. They were not in the prompt, but they are in
  the stack table of the build recommendation (§2) and CI runs them.
- **1f. Known `npm audit` warnings (4 moderate).** They are in `glob` and `minimatch`, pulled in
  by `vite-plugin-pwa` → `workbox-build`. That code runs only on the developer's computer while the
  service worker is built, and it is not shipped to users. npm's suggested fix downgrades
  `vite-plugin-pwa` to 1.1.0 (a breaking change), so it was not applied. Re-check when
  `vite-plugin-pwa` releases an update.
- **1h. Database connection hang, found while following the README.** The AI's first version
  of `migrations/env.py` had no connection timeout, and `.env.example` used `localhost`. With
  no database running, `alembic upgrade head` hung for more than 3 minutes instead of failing:
  on this Windows PC a connection to a closed local port is not refused but simply waits, and
  psycopg waits for ever by default. `localhost` also makes it try IPv6 (`::1`) first, where
  Docker does not listen (the compose file publishes on `127.0.0.1` only), so even with Docker
  running each connection would have waited for a timeout first. Fix, made before the first
  commit: `connect_timeout=10` in `env.py`, `127.0.0.1` in `.env.example` and CI, and a README
  troubleshooting row. After the fix it fails in 10–20 seconds with `connection timeout
  expired`. The same timeout must be set on the application's own engine in build step 3.

**1g. How it was checked.** The AI ran these itself on Windows 11 on 2 December 2026, following
the README from a fresh `.env`, a new Python 3.12.10 venv and a fresh `npm ci`:

- **Back end on Python 3.12.10:**
  - `ruff check .` and `ruff format --check .` are clean.
  - `pytest`: 5 passed, coverage 85% (gate 80%).
  - `alembic upgrade head --sql` read `DATABASE_URL` from `.env` and produced the expected SQL for
    revision 0001.
  - `uvicorn app.main:app` answered `GET /v1/health` with
    `{"status":"ok","version":"0.1.0"}`, and `/v1/docs` loaded.
- **Front end:**
  - `tsc -b`, `npm run lint` and `npm run format:check` are clean.
  - `npm test`: 1 passed.
  - `npm run build` produced `sw.js` and `manifest.webmanifest`.
  - `npm run e2e`: 1 passed. It checks the heading, the manifest (name, standalone, 192 and 512
    icons) and that the service worker becomes active.
- **README step 3:** with `uvicorn` and `npm run dev` both running, <http://localhost:5173> showed
  "API: ok" in a browser.
- **One unexplained result.** One `npm test` run, made straight after a Playwright run while the PC
  was at 100% CPU (other programs open) with 1.5 GB of RAM free, reported "no tests" instead of
  "1 passed". The full output was not kept, so the cause is unknown. The next three runs all passed.
  If it happens again, keep the whole output.
- The first back-end run was on a throwaway Python 3.14 venv, because 3.12 was not installed yet.
  Python 3.12 was then installed with the user's approval and every back-end check was repeated on
  it.

**Checked on 7 December 2026 (GitHub Actions).**

- **The push.** Commit `7544f4e` was pushed to `https://github.com/firmasrl/ai-dev`.
- **CI run #1:** <https://github.com/firmasrl/ai-dev/actions/runs/47896484195>. It passed in 42 s.
- **Backend job.** Install, Ruff, `alembic upgrade head` and pytest with coverage all succeeded.
  - The migration ran on a real PostgreSQL 16 service container, so it works on a real database.
- **Frontend job.** Install, ESLint and Prettier, Vitest, the Playwright browser install and the Playwright smoke test all succeeded.
- **How it was read.** Claude Code read the step results from GitHub's public API, because the run's logs need a GitHub sign-in.

**Not yet checked on this PC.** Docker Desktop was not installed on 2 December 2026 and is still not installed on 7 December:

- `docker compose up -d` and the database health check;
- `alembic upgrade head` against the local PostgreSQL 16;
- README steps 2b, the `alembic upgrade head` line of 2c, and §5.

Record the result here when these are done.

**What the students should review:** whether the layer folders match their reading of Stage 1 §4.1;
the README steps on their own computers; the CI run once the repository is on GitHub.

### Entry 2 – business core (build step 2)

**Where the AI went beyond the Stage 1 design.** Each of these is marked "ASSUMPTION" in the code
or the docstring. They are good candidates for the report's three critically evaluated examples:
decide whether each one is right, and record what you kept, changed or rejected.

- **2a. "3 times per week" in a short week** (`recurrence.py`, `_spread_per_week`).
  - The design does not say what happens in a week cut short by the start or due date.
  - The AI gives such a week a rounded-up share of the count. A goal of 3 a week starting on a
    Thursday gets 2 days that first week, not 3 days in a row.
  - Days are spread out evenly: a full week of 3 gives Monday, Wednesday and Friday.
- **2b. The daily maximum counts digests too** (`notifications.py`, `decide_delivery`).
  - NFR-03 says "no more than their daily maximum (default 4)". The AI read this strictly: digests
    count, and a digest that would go over the limit is merged into the next one.
  - The other reading lets a member receive 4 live notifications plus 2 digests. Ask Yevhenii.
- **2c. Stamped photo (proof level 3)** (`completion.py`, `StampedPhotoPolicy`).
  - The photo must come from the in-app camera and carry its capture time.
  - The capture time may not be later than the completion, plus 5 minutes for clock differences.
  - The design does not say how old the photo may be, so there is no lower limit yet.
- **2d. One-off goals** (`goals.py`).
  - A ONCE goal has one occurrence on its due date, and it may be completed any day from the start
    date onwards.
  - The design only says the goal has a "planned period".
- **2e. Who may encourage** (`encouragement.py`). FR-06 says "a teammate's completed goal", so the
  AI refuses encouragement on your own goal (403) and on a goal that is not completed yet (422).
- **2f. Invite checks** (`teams.py`, `Team.redeem`). These are checked in order:
  1. Is the invite for this team?
  2. Is the person already a member? Then the answer is 200 and nothing changes, even if the link
     has expired.
  3. Has the link expired or been used? (410)
  4. Is the team full? (409)
- **2g. Boundary choices.** The tests pin down these limits:
  - An invite is valid until just before 7 days; at exactly 7 days it is gone.
  - An offline completion arriving after exactly 72 hours still keeps the phone's time; 1 second
    later it counts from arrival, so it misses its day.
  - The phone's clock may be up to 5 minutes ahead of the server.
  - A team name has 1 to 80 characters. This limit is the AI's own; the Stage 1 data table does
    not give one.

**2h. How it was checked.** On 8 December 2026, on Windows with Python 3.12.10:

- `ruff format --check .` and `ruff check .` are clean.
  - One rule is switched off for `app/domain/errors.py`: N818 wants exception names to end in
    "Error". The names were kept to match the design's wording, and `pyproject.toml` explains why.
- `pytest`: 145 passed (5 old, 140 new), total coverage 98%.
- `tests/test_layering.py` passes: `app/domain` and `app/ports` import only the Python standard
  library.
- Every time rule is tested with fixed times, not the real clock. Most use Kyiv time (UTC+2), and
  one uses New York, so the time-zone conversion is tested too.
- `tzdata` was added to the dependencies for Windows only. Windows has no time-zone database of its
  own; it was already installed, but only by chance, as part of `psycopg`.

**Not checked yet.** Nothing in step 2 touches the database or the API. Those are build steps 3 and 4.

### Entry 3 – screens W1–W3 against a fake API (build step 5)

**Where the AI went beyond the Stage 1 design, or chose something the design leaves open.**
Decide for each one whether to keep, change or reject it; they are candidates for the report's
three critically evaluated AI examples.

- **3a. Additions to the API outline (Appendix D.2).** The contract (`docs/api-contract.md`) adds
  `POST /v1/auth/logout`, `GET /v1/me`, `GET /v1/teams/{id}/members` and
  `GET /v1/occurrences/{id}` (W3 needs one goal's proof and messages, and D.2 has no endpoint that
  reads them). Each is marked "(added)" with its reason. The AI also chose:
  - camelCase JSON field names, and weekday names (`MON` … `SUN`) instead of the database bit mask;
  - a fixed list of categories (`FITNESS`, `STUDY`, `WORK`, `HEALTH`, `HOME`, `OTHER`): FR-02 and
    the data design have a category but no list of values;
  - four reactions (👏 💪 🔥 🎉): W3 shows reactions but the design does not list them;
  - passwords of 10 to 128 characters: the design does not give a minimum;
  - a timeline range of at most 42 days (six weeks, for a later month view).
- **3b. A hand-written fake instead of MSW.** The brief allowed "MSW or a small fake". MSW needs
  its own service worker at scope `/`, where the PWA's service worker already is, and only one
  can control a page. So the AI wrote one fake (`src/mocks/fakeApi.ts`) that Vitest,
  `npm run dev:mock` and Playwright all use. It copies the contract's rules but is not the business
  logic: it has one time zone, no 72-hour offline rule and its own "times per week" spread.
- **3c. Level 3 "in-app photo".** The sheet uses a file input with `capture="environment"`. On
  Android Chrome this opens the camera straight away. The app cannot prove the photo did not come
  from somewhere else, and the capture time is the time the photo reached the app. The server can
  only trust the `photoCapturedInApp` flag. A live camera view (`getUserMedia`) would be stronger;
  it is a Stage 3 candidate.
- **3d. No offline saving yet.** The W2 wireframe says "You're offline. Your completion is saved
  on this phone and syncs automatically." The Dexie queue is build step 7, so the sheet says
  instead that it needs a connection, and keeps Complete disabled. It does not pretend to save.
- **3e. Characters are counted as Python counts them.** JavaScript's `.length` counts "💪" as 2,
  Python's `len()` as 1. The 280-character counter and the 80-character title limit use code
  points, so the app and the API agree.
- **3f. Status on the timeline bars.** Each bar shows an icon (✓ ○ ✕ 🔒) and its own bar style
  (solid, outline, dashed, hatched); the words ("done", "missed") are read out by screen readers,
  shown in the tooltip and explained in the legend, but not printed on each bar, because a day
  column on a 360-pixel phone is about 40 pixels wide. The Today list and W3 print the words. The
  pair should decide whether this meets "status by icon and text" (NFR-06).
- **3g. The default proof level is level 1** (note or photo). The wireframe shows level 2
  selected; the design (FU-10) says the member chooses but gives no default.
- **3h. Left out of W1–W3 for now:** the baton banner (FR-05), shared goals ("⇄ Job
  applications"), the Day and Month views, the missed-goal card with its comeback link (W5 is
  cut), the "Seen it" vouch (FR-17), voice notes (FR-12) and the "session 2 of 3 this week" line
  in W2. The Summary and Settings tabs are hidden rather than shown as dead buttons.
- **3i. Smaller choices:** the screens use the member's first team only; open screens re-ask the
  API every 3 seconds (build recommendation §1, instead of SSE); keys ← and → change the week and
  N opens the goal editor (Stage 1 §7.3); the invite page needs one tap on "Join team", so a link
  preview can never join anyone; `?next=` after log in only accepts paths inside the app.
- **3j. `crypto.randomUUID()` is not used.** It exists only on HTTPS or localhost, so a phone
  opening the dev server at `http://192.168.x.x` would fail to make a `clientRequestId`. The AI
  builds the UUID from `crypto.getRandomValues` instead.
- **3k. The skeleton's home page was replaced.** Its "API: ok" line and its unit test are gone;
  the Playwright smoke test now checks the log-in screen, the manifest and the service worker.

**3l. How it was checked.** On 8 December 2026, on Windows 11, in the worktree after a fresh
`npm ci`:

- `npm run lint` and `npm run format:check` are clean.
- `npm test`: 59 passed in 11 files, with a test file for each screen. The tests freeze the date at
  Thursday 10 December 2026, 10:00, so the week shown is always the same.
- `npm run e2e`: 7 passed. It builds the app first (`tsc -b` is clean), then runs Chromium at
  360 × 740 with touch, the size of the wireframes:
  - UX-01: the proof sheet opened after **1 tap** on "Done" (the limit is 2).
  - axe with the WCAG 2.1 A and AA rules found **0 failures** on W1, on W2 (as it opens, and again
    with level 2 and a note) and on W3.
  - W2: completing with a note closes the sheet and shows the "done" message.
  - RT-01: none of the words points, rank, winner, leaderboard or score appears.
  - The smoke test: the log-in screen, the manifest and the service worker.
- **What the first runs caught.** The AI's code did not pass at first. These are worth a line in
  report §5:
  - First Vitest run: 56 of 59 passed. Two failures were names that a screen reader would read
    wrongly: a space inside a hidden span was dropped, so the week heading ran two words together,
    and the "＋ Goal" link was read as just "Goal". Both were fixed in the screens. The third was a
    test looking for text that is split across two elements.
  - First Playwright run: 6 of 7 passed. Real Chrome read a timeline bar as "Gym , done, Mon 7 Dec",
    with an extra space that jsdom (the stand-in browser Vitest uses) does not add. The AI rebuilt
    the bars so that each has one hidden description for screen readers, and gave each Done button
    a fixed name such as "Done: Read 20 pages". Lesson: check what a screen reader hears in a real
    browser too, not only in Vitest.
  - ESLint's React rule took the Playwright helper `useFakeApi` for a React hook, because its name
    starts with "use". It was renamed `serveFakeApi`. One unit test that still read the old button
    text was corrected.
- **Not checked yet:**
  - Against the real back end. Build steps 3 and 4 are on `main`, not on this branch: compare
    `docs/api-contract.md` with what the API really answers before merging.
  - On a real Android phone: level 3 opening the camera, the layout at 360 pixels, touch targets.
  - With a screen reader by hand (TalkBack).
  - By eye: nobody has looked through the screens yet. `npm run dev:mock` shows them with the demo
    team.

**What the students should review:** notes 3a–3k, the contract (`docs/api-contract.md`) against the
back end, and the screens on a phone.

## Prompts

### P-03 (8 December 2026, Claude Code)

The planning session of Claude Code wrote this prompt and passed it to a new Claude Code session,
which did the work in its own git worktree (`PROJECT/YourMove_App-screens`, branch
`screens-w1-w3`) while the planning session built the database and API on `main`:

> Build step 5 (front-end screens) of the YourMove Stage 2 app, in parallel with the back end,
> which another session is building.
>
> Read first: `HANDOFF.md` and `YOU-SHOULD-KNOW.md`; `PROJECT/Stage2_Build_Recommendation.md`
> §3–§5; `PROJECT/YourMove_App/README.md` and `AI_LOG.md`; wireframes W1–W3 and the API table,
> Appendix D, in the Stage 1 design report (read only).
>
> Where to work: a git worktree `../YourMove_App-screens` on a new branch `screens-w1-w3`; work
> only in `frontend/` and `docs/`; do not push, and never touch `main` or `backend/`.
>
> Order:
> 1. API contract first: `docs/api-contract.md`, the request and response JSON for the endpoints
>    needed, following the Stage 1 API table. Errors are `{ "detail": "message" }` with 401, 403,
>    409, 410 or 422. Commit it on its own. Endpoints: register and log in (httpOnly session
>    cookie), `GET /v1/me`, create a team, create and redeem an invite,
>    `GET /v1/teams/{id}/timeline?from=&to=`, create a goal,
>    `POST /v1/occurrences/{id}/completion` (multipart: level, note or photo, `clientRequestId`,
>    device time), `POST /v1/occurrences/{id}/encouragements`.
> 2. A typed API client in `frontend/src/api/`, with a mock (MSW or a small fake) so that dev mode
>    and Vitest run without a back end.
> 3. Screens, in the order of the main flow, each with a Vitest + React Testing Library test:
>    register and log in; join by invite link; W1, the week timeline (one lane per member, status
>    shown by icon and text, never by colour alone) and the Today list with Done buttons; W2, the
>    proof sheet, which opens in 1 tap from Done (choose the level; the Complete button stays
>    disabled until the proof fits the level); W3, goal detail with proof and messages
>    (280-character counter); the goal editor (title 1–80 characters, due date not before the start
>    date, repeat setting). Use made-up persona names in mock data, never real people.
> 4. Checks: a Playwright test for UX-01 (the proof sheet is reached in 2 taps or fewer from the
>    home screen); axe (`@axe-core/playwright`) on W1 and W2; `npm run lint`,
>    `npm run format:check`, `npm test` and `npm run e2e` must all pass.
> 5. AI log: commit the AI-generated code on its own, and add an entry to `AI_LOG.md` using the
>    same columns as entries 1–2, saying what was checked and any assumptions.
>
> Done when the branch `screens-w1-w3` has the contract, the client, the mock and the screens,
> with every front-end check green. Do not merge anything; the user decides.

### P-02 (8 December 2026, Claude Code)

The user's prompt in the planning session: "start build step 2. the handoff of this project is on
the 10th of december". Claude Code worked from build recommendation §4 step 2 and from the Stage 1
report. It took the rules from Table 1 (FR), Table 2 (NFR), Figures 7–11 (sequence and state
diagrams), the data table in §6 and the follow-up answers FU-01 to FU-16.

### P-01 (2 December 2026, Claude Code)

The prompt was written by a planning session of Claude Code from the build recommendation, and
passed on to a new Claude Code session, which did the work:

> Create the empty, runnable project skeleton for the YourMove Stage 2 app. Do not write any
> business features yet.
>
> Read first, in this order: `HANDOFF.md`; `YOU-SHOULD-KNOW.md`;
> `PROJECT/Stage2_Build_Recommendation.md`, especially §2 (stack), §4 step 1 and §6 (AI log).
>
> Before anything else, check which of python 3.12, node/npm, git and docker are installed. If one
> is missing, report it and ask; do not install system software without the user's approval.
>
> Create `PROJECT/YourMove_App/` containing:
>
> - `backend/`: Python 3.12 FastAPI app with a `pyproject.toml`; Ruff config. Pydantic v2,
>   SQLAlchemy 2.0, Alembic set up with an empty first migration, `argon2-cffi`. A `GET /v1/health`
>   endpoint and one pytest test for it; pytest-cov set up. A `app/domain`, `app/ports`,
>   `app/adapters`, `app/api` layout that matches the Stage 1 layered design (business rules must
>   not import FastAPI or SQLAlchemy).
> - `frontend/`: Vite + React + TypeScript with React Router, TanStack Query, `vite-plugin-pwa`
>   (installable manifest and service worker), Dexie. Vitest + React Testing Library with one
>   passing test. Playwright set up with one smoke test that opens the app.
> - `docker-compose.yml` with PostgreSQL 16.
> - `.env.example` (no real secrets) and a `.gitignore` that excludes `.env`, `node_modules`, venvs
>   and coverage output.
> - `README.md` with step-by-step run and test instructions for Windows.
> - `.github/workflows/ci.yml` running the backend and frontend tests.
> - `AI_LOG.md`, using the columns in recommendation §6. Its first entry records this scaffolding:
>   Claude Code, code generation, the prompt, and what was checked.
>
> Run `git init` inside `PROJECT/YourMove_App`. Commit the generated skeleton as its own commit, so
> later diffs show the students' own changes. Do not create a GitHub remote or push.
>
> Done when: the database starts with docker compose; the backend and frontend tests pass locally;
> the README steps have been followed once and work.
