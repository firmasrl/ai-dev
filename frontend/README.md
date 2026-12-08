# YourMove front end

React + TypeScript PWA (Vite). The full set-up is in the repository's `README.md`; this page covers
the screens of build step 5 and how to try them without the back end.

## Run the screens without the back end

```powershell
npm run dev:mock
```

Open <http://localhost:5173>. Every `/v1` request is answered by an in-memory fake of the API
(`src/mocks/fakeApi.ts`), which follows `../docs/api-contract.md`. It starts logged in as **Alex**
in the made-up team **Weekly Movers** (Alex, Sam and Jo, the personas of the Stage 1 wireframes).
Reloading the page resets the demo data. Log out, then "Create an account", to try registration.

`npm run dev` (without `:mock`) talks to the real FastAPI server on port 8000 instead.

## Screens

| Route                 | Screen                                                                                       |
| --------------------- | -------------------------------------------------------------------------------------------- |
| `/login`, `/register` | Log in, create an account                                                                    |
| `/join/:code`         | Join a team from an invite link                                                              |
| `/`                   | W1: week timeline (one lane per member) and the Today list; "Done" opens W2, the proof sheet |
| `/occurrences/:id`    | W3: goal detail with proof, reactions and messages                                           |
| `/goals/new`          | Goal editor                                                                                  |
| `/team`               | Members and invite links                                                                     |

## Tests

| Command                                | What it runs                                                                                                                                                            |
| -------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `npm test`                             | Vitest + React Testing Library: one test file per screen, plus the API client, the fake and the layout rules                                                            |
| `npm run e2e`                          | Builds the app, then Playwright: the PWA smoke test, UX-01 (proof sheet in 2 taps or fewer), axe on W1, W2 and W3 (WCAG 2.1 A and AA), and RT-01 (no points or ranking) |
| `npm run lint`, `npm run format:check` | ESLint and Prettier                                                                                                                                                     |

The unit tests and Playwright use the same fake as `dev:mock`: Vitest replaces `fetch`, and
Playwright answers `/v1` with `page.route` (`e2e/support/fakeApi.ts`).
