# YourMove

YourMove helps a small team (up to 8 people, such as two brothers in different cities) set goals,
complete them with proof, and keep each other motivated. This repository is the Stage 2
implementation of the approved Stage 1 design: an offline-first PWA (React + TypeScript)
talking to a layered FastAPI modular monolith on PostgreSQL.

> **Status:** project skeleton only (build step 1). There are no business features yet.
> The build order is in `../Stage2_Build_Recommendation.md` §4.

## What is in this folder

| Path | What it is |
|---|---|
| `backend/` | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, argon2-cffi; pytest + coverage; Ruff |
| `backend/app/domain/` | Business rules in plain Python (no FastAPI, no SQLAlchemy – a test checks this) |
| `backend/app/ports/` | Interfaces the business rules need (Clock, repositories, FileStore, PushGateway …) |
| `backend/app/adapters/` | Implementations of the ports (database, files, password hashing …) |
| `backend/app/api/` | FastAPI routers under `/v1` |
| `backend/migrations/` | Alembic migrations (`0001` is an empty starting point) |
| `frontend/` | Vite + React + TypeScript, React Router, TanStack Query, vite-plugin-pwa, Dexie; Vitest + React Testing Library; Playwright |
| `docker-compose.yml` | PostgreSQL 16 for local development |
| `.env.example` | The settings you need; copy it to `.env` (never commit `.env`) |
| `.github/workflows/ci.yml` | GitHub Actions: lint and test the back end and front end on every push |
| `AI_LOG.md` | Record of every use of AI tools (needed for the Stage 2 report) |

## 1. Install the tools (once per computer)

All commands below are for **Windows PowerShell**.

| Tool | Version | Check with |
|---|---|---|
| Git | any recent | `git --version` |
| Python | **3.12** | `py -3.12 --version` |
| Node.js | 22.22 or newer (24 LTS recommended) | `node --version` |
| Docker Desktop **or** PostgreSQL 16 | Docker: any recent (it needs WSL 2) | `docker compose version` or `& "C:\Program Files\PostgreSQL\16\bin\psql.exe" --version` |

- Python 3.12: `winget install -e --id Python.Python.3.12` (it can sit beside other Python versions).
- The database, **one of**:
  - **A. Docker Desktop:** run `wsl --install` in an administrator PowerShell, restart Windows, then
    `winget install -e --id Docker.DockerDesktop`, start Docker Desktop and wait until it says
    "Engine running".
  - **B. PostgreSQL 16 installed on Windows** (no Docker or WSL needed):
    `winget install -e --id PostgreSQL.PostgreSQL.16`. Windows asks for administrator approval.
    The installer asks for a password for the `postgres` superuser: keep it in your password
    manager or in `.env` as `POSTGRES_SUPERUSER_PASSWORD` (never in a committed file).
    PostgreSQL then runs as a Windows service and starts with Windows.

## 2. First-time setup

Open PowerShell in this folder (`YourMove_App`).

**a) Settings file.** Copy the example and choose your own local password:

```powershell
Copy-Item .env.example .env
```

```powershell
notepad .env
```

Change `change-me` in **both** `POSTGRES_PASSWORD` and `DATABASE_URL` to the same new password.

**b) Database.**

*With Docker (A):* start PostgreSQL 16 and wait until it reports `healthy`:

```powershell
docker compose up -d
```

```powershell
docker compose ps
```

*With PostgreSQL on Windows (B):* create the app's own login and database once. psql asks for the
`postgres` superuser password; in the SQL, use the same password as `POSTGRES_PASSWORD` in `.env`:

```powershell
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -h 127.0.0.1
```

```sql
CREATE ROLE yourmove LOGIN CREATEDB PASSWORD 'the POSTGRES_PASSWORD from .env';
CREATE DATABASE yourmove OWNER yourmove;
\q
```

**c) Back end.** Create a virtual environment, install, and run the migrations:

```powershell
cd backend
```

```powershell
py -3.12 -m venv .venv
```

```powershell
.\.venv\Scripts\Activate.ps1
```

```powershell
python -m pip install --upgrade pip
```

```powershell
pip install -e ".[dev]"
```

```powershell
alembic upgrade head
```

If `Activate.ps1` is blocked ("running scripts is disabled on this system"), you can skip
activating and put `.\.venv\Scripts\` in front of each command instead, for example
`.\.venv\Scripts\python.exe -m pytest`.

**d) Front end.** In a second PowerShell window, from this folder:

```powershell
cd frontend
```

```powershell
npm ci
```

```powershell
npx playwright install chromium
```

## 3. Run the app

Two PowerShell windows:

1. **API** (in `backend`, with the virtual environment active):

   ```powershell
   uvicorn app.main:app --reload
   ```

   Check <http://localhost:8000/v1/health> shows `{"status":"ok",...}`. The API docs are at
   <http://localhost:8000/v1/docs>.

2. **Front end** (in `frontend`):

   ```powershell
   npm run dev
   ```

   Open <http://localhost:5173> and create an account, or log in with the demo team below. Vite
   passes every `/v1/...` request on to the API on port 8000, so the app and the API share one
   origin and the session cookie works without CORS settings.

**Try it with the demo team.** One command loads a team of two made-up members with a week of
goals, completions with proof and encouragement (in `backend`, virtual environment active):

```powershell
python -m app.seed
```

The two test-only logins are in [`TEST-ACCOUNTS.md`](TEST-ACCOUNTS.md). They exist only in a local
database that has been seeded with this command. The seed hashes their passwords with Argon2id,
refuses to run unless `APP_ENV` is `development` or `test` and the database is on this computer,
and does nothing when run again.

**`APP_ENV` must be set.** `.env.example` sets `development`. Without it the app assumes a real
server: the session cookie is HTTPS-only, `SECRET_KEY` is required, the API docs are off and the
seed refuses to run.

To see the screens without any back end, `npm run dev:mock` runs them against the built-in fake
API (`frontend/src/mocks`); reloading the page resets its data.

The service worker and the "install app" option only exist in a production build. To try them:

```powershell
npm run build
```

```powershell
npm run preview
```

Then open <http://localhost:4173>.

## 4. Run the tests

**Back end** (in `backend`, virtual environment active):

```powershell
ruff check .
```

```powershell
ruff format --check .
```

```powershell
mypy
```

```powershell
pytest
```

`mypy` type-checks `app/` and `scripts/` in strict mode (settings in `pyproject.toml`).
`pytest` prints a coverage report and fails if coverage of `app/` drops below 80% (NFR-09).
`tests/test_layering.py` fails if anything in `app/domain` or `app/ports` imports FastAPI,
SQLAlchemy or the outer layers.

The `tests/test_db_*.py`, `tests/test_api_*.py` and `tests/test_seed.py` files are integration
tests against the real PostgreSQL database in `DATABASE_URL`. The API tests call every endpoint
through FastAPI's test client with a fixed clock (Monday 7 December 2026), including IT-01
(another team's data gives 403), IT-02 (a repeated completion is stored once), IT-03 (passwords
only as Argon2id hashes) and IT-04 (proof links stop working after 10 minutes).
`tests/test_security_hardening.py` covers the fixes from the security review (AI_LOG entry 6).
They bring the database to the latest migration first, and each test's rows are rolled back
afterwards, so your own data is not touched. Without a running database they are **skipped**
(shown as `SKIPPED` in the summary); in CI they always run, and a missing database fails the
build.

**Live check of the running app.** With the API and `npm run dev` running (section 3), this
sends real HTTP requests through the Vite proxy, with the real clock and real cookies, and prints
PASS or FAIL for each check L-01 to L-32 (in `backend`):

```powershell
python scripts/live_check.py
```

It makes three new example.com members each time, so run it only against a local database.
Saved runs are in `docs/evidence/live-check-*.txt`.

**Front end** (in `frontend`):

```powershell
npm run lint
```

```powershell
npm test
```

```powershell
npm run e2e
```

`npm test` runs the Vitest unit tests. `npm run e2e` builds the app, starts `vite preview` and runs
the Playwright tests against the fake API, including the smoke test of the web manifest and
service worker.

**ST-01 on the real API.** With the API running (section 3, step 1), this Playwright test signs up
two made-up members in two browsers and goes from invite to encouragement. It saves screenshots to
`docs/evidence/st01/` (in `frontend`):

```powershell
$env:E2E_REAL_API = "1"; npx playwright test st01
```

Each run makes two new example.com accounts, so it can be run again on the same database.

## 5. Database tasks

| Task | Command (in `backend`) |
|---|---|
| Apply all migrations | `alembic upgrade head` |
| Show the current revision | `alembic current` |
| New migration from changed models | `alembic revision --autogenerate -m "add goals" --rev-id 0002` |
| Undo the last migration | `alembic downgrade -1` |
| Check the models and migrations agree | `alembic check` |
| Load the demo team (TEST-ACCOUNTS.md) | `python -m app.seed` |

Always read a new autogenerated migration before you commit it: Alembic does not notice changed
CHECK constraints, and it cannot tell a renamed column from a dropped one plus a new one.

With Docker, stop the database with `docker compose down` (your data is kept);
`docker compose down -v` also **deletes all data**. With PostgreSQL on Windows, the service is
called `postgresql-x64-16` (Windows *Services* app).

## 6. Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request:

- **Back end:** Ruff, `alembic upgrade head` and `alembic check` against a real PostgreSQL 16,
  pytest with coverage (including the database integration tests).
- **Front end:** ESLint, Prettier check, Vitest, Playwright smoke test.

The runs are listed under the repository's **Actions** tab on GitHub.

## 7. Rules for this repository

- **No secrets in git.** Only `.env.example` is committed. Passwords and keys live in `.env`.
- **The business rules stay plain Python.** `app/domain` and `app/ports` never import FastAPI,
  SQLAlchemy or the adapters.
- **Record every use of AI in `AI_LOG.md`**, and commit AI-generated code on its own, before you
  change it, so the next diff shows your own changes.

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `docker` is not recognised | Docker Desktop is not installed or not running. |
| Port 5432 already in use | Set `POSTGRES_PORT=5433` in `.env` and change the port in `DATABASE_URL` too, then `docker compose up -d`. |
| `alembic` says `database_url` field required | `.env` is missing or has no `DATABASE_URL`. Do step 2a. |
| `alembic` stops after 10–20 seconds with `connection timeout expired` | The database is not running. Docker: start Docker Desktop, then `docker compose up -d`. PostgreSQL on Windows: start the `postgresql-x64-16` service. Also check `DATABASE_URL` uses `127.0.0.1`, not `localhost`. |
| `password authentication failed` | The password in `DATABASE_URL` differs from `POSTGRES_PASSWORD`, or the database volume was created with an older password: `docker compose down -v`, then `docker compose up -d` (this deletes local data). |
| The page shows **API: not reachable** | The API is not running on port 8000. |
| The PWA will not install on a phone | A service worker needs HTTPS. `localhost` works, but a PC's LAN address (`http://192.168.x.x`) does not. Use a tunnel or a cloud deploy. |
