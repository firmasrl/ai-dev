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

## Prompts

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
