# YourMove API contract – version 1 (screens W1–W3)

Written 8 December 2026 for build step 5, so the screens and the back end can be built at the same
time. The front end is built and tested against a fake of exactly this contract
(`frontend/src/mocks/`); the back end implements it in build step 4.

It follows the Stage 1 REST outline (design report, Appendix D.2) and the data design (§6, Figure 13).
Anything this contract adds to Appendix D.2 is marked **(added)**, with the reason.

## 1. Rules for every endpoint

- **Base path:** `/v1`. The app and the API share one origin (Vite passes `/v1` on to FastAPI), so
  there is no CORS set-up.
- **JSON** in and out, UTF-8, unless the endpoint says `multipart/form-data`.
- **Field names are camelCase** (`displayName`, `clientRequestId`). In FastAPI this is one Pydantic
  setting: `alias_generator=to_camel, populate_by_name=True`.
- **IDs** are UUID strings.
- **Dates** without a time are `YYYY-MM-DD` (a day in the member's own time zone).
- **Times** are ISO 8601 with a zone, for example `2026-12-08T17:05:00Z`. A time without a zone is
  refused with 422, because the business rules need one.
- **Enum values are upper case**, exactly as in `backend/app/domain`.
- **Session:** register and log in set an **httpOnly** cookie named `ym_session`
  (`SameSite=Lax`, `Path=/`, `Secure` outside local development, 30 days). The front end never
  reads it; it sends it with `credentials: 'include'`. Log out clears it.
- **Access:** every route except register and log in needs the session cookie, and checks team
  membership (AccessPolicy, NFR-04) before anything else.

### Errors

Every error has the same body:

```json
{ "detail": "This invite has expired. Ask for a new link." }
```

`detail` is one sentence the app can show as it is, in UK English.

| Status | When |
|---|---|
| 401 | No session, or the session has expired. Wrong email or password on log in. |
| 403 | Logged in, but not allowed: not a member of the team, not the team owner, someone else's goal. |
| 404 | The ID does not exist (FastAPI's default answer, same body). |
| 409 | Conflict with the current state: the email is already registered, the team is full, the occurrence is already completed by another request. |
| 410 | Gone: the invite code is unknown, expired or already used. |
| 422 | The request breaks a rule: a missing or too long field, a due date before the start date, proof that does not fit the level. |

**Note for the back end.** FastAPI's own validation errors have `detail` as a **list** of objects.
Turn them into one sentence with an exception handler (for example the first error's `msg`), so
every 422 has the shape above. The front end copes with a list as well, but only shows the first
message.

## 2. Shared objects

### `Me`

```json
{
  "id": "2f1c…",
  "email": "alex@example.test",
  "displayName": "Alex",
  "timeZone": "Europe/Kyiv",
  "teams": [{ "id": "9a0b…", "name": "Weekly Movers", "role": "OWNER" }]
}
```

- `role`: `OWNER` or `MEMBER`.
- `teams` is empty for a new account. The screens use the first team (one team per member in
  Stage 2).

### `Member`

```json
{ "id": "2f1c…", "displayName": "Sam", "role": "MEMBER" }
```

### `TimelineItem` – one planned session of a goal (an occurrence)

```json
{
  "id": "c4d5…",
  "goalId": "77aa…",
  "memberId": "2f1c…",
  "title": "Gym",
  "category": "FITNESS",
  "visibility": "TEAM",
  "frequency": "TIMES_PER_WEEK",
  "availableFrom": "2026-12-08",
  "scheduledDate": "2026-12-08",
  "status": "COMPLETED",
  "completedAt": "2026-12-08T17:05:00Z",
  "proofLevel": "PHOTO"
}
```

- `status`: `PLANNED`, `COMPLETED`, `MISSED`, `RESCHEDULED` or `CANCELLED` (Figure 11).
- `availableFrom` is the first day it may be completed. It equals `scheduledDate` for repeating
  goals. A one-off (`ONCE`) goal has one occurrence on its due date that may be done any day from its
  start date, so the timeline draws it as one bar from `availableFrom` to `scheduledDate`.
- **Private goals (FR-09).** When the goal is `PRIVATE` and belongs to someone else, the server
  sends `"title": null` and `"category": null`, and `completedAt` and `proofLevel` are null too. The
  timeline shows a "Private" bar only. The owner always gets their own titles.
- `completedAt` and `proofLevel` are null unless `status` is `COMPLETED`.

### `Completion`

```json
{
  "id": "e1f2…",
  "occurrenceId": "c4d5…",
  "proofLevel": "STAMPED_PHOTO",
  "completedAt": "2026-12-08T17:05:00Z",
  "receivedAt": "2026-12-08T17:05:02Z",
  "wasOffline": false,
  "note": "Leg day done, felt good",
  "photo": {
    "url": "/v1/files/…?expires=…&sig=…",
    "expiresAt": "2026-12-08T17:15:02Z",
    "capturedAt": "2026-12-08T17:02:00Z",
    "capturedInApp": true
  }
}
```

- `proofLevel`: `NOTE_OR_PHOTO` (level 1), `PHOTO` (level 2) or `STAMPED_PHOTO` (level 3, a photo
  taken with the in-app camera).
- `completedAt` is the time that counts: the phone's time if the completion arrived within 72 hours,
  otherwise the arrival time (FU-08).
- `note` and `photo` are null when there is none.
- `photo.url` is a **signed link that stops working after 10 minutes** (NFR-04, IT-04). Proof files
  are never in a public folder.

### `Encouragement`

```json
{
  "id": "5b6c…",
  "occurrenceId": "c4d5…",
  "author": { "id": "8e9f…", "displayName": "Jo" },
  "kind": "TEXT",
  "text": "Nice one, Sam!",
  "emoji": null,
  "createdAt": "2026-12-08T17:20:00Z"
}
```

- `kind`: `TEXT` (with `text`, 1–280 characters) or `REACTION` (with `emoji`). `VOICE` exists in the
  data design but voice notes are left for Stage 3, so the API refuses it with 422 for now.
- **Reactions allowed:** `👏`, `💪`, `🔥`, `🎉`. Anything else is 422. **(added)** Stage 1 shows
  reactions in W3 but does not list them.

## 3. Endpoints

| # | Method and path | Purpose | Requirement |
|---|---|---|---|
| 1 | `POST /v1/auth/register` | Create an account and log in | FR-01 |
| 2 | `POST /v1/auth/login` | Log in | FR-01 |
| 3 | `POST /v1/auth/logout` **(added)** | Log out (clears the cookie) | NFR-04 |
| 4 | `GET /v1/me` **(added)** | Who am I, and my teams | FR-01 |
| 5 | `POST /v1/teams` | Create a team | FR-01 |
| 6 | `GET /v1/teams/{teamId}/members` **(added)** | Members of the team (Team screen) | FR-01 |
| 7 | `POST /v1/teams/{teamId}/invites` | Create an invite link (owner only) | FR-01 |
| 8 | `POST /v1/invites/{code}/redeem` | Join a team | FR-01 |
| 9 | `GET /v1/teams/{teamId}/timeline?from=&to=` | Timeline (W1) and Today list | FR-03, FR-09 |
| 10 | `GET /v1/occurrences/{occurrenceId}` **(added)** | Goal detail (W3) | FR-04, FR-06 |
| 11 | `POST /v1/teams/{teamId}/goals` | Create a goal | FR-02 |
| 12 | `POST /v1/occurrences/{occurrenceId}/completion` | Complete with proof (W2) | FR-04, FR-11, NFR-05 |
| 13 | `POST /v1/occurrences/{occurrenceId}/encouragements` | Reaction or message (W3) | FR-06 |

### 3.1 `POST /v1/auth/register`

Request:

```json
{
  "email": "alex@example.test",
  "password": "at least 10 characters",
  "displayName": "Alex",
  "timeZone": "Europe/Kyiv"
}
```

- `email`: a valid address, at most 254 characters, stored in lower case.
- `password`: 10 to 128 characters. Stored only as an Argon2id hash (IT-03).
- `displayName`: 1 to 40 characters after trimming (`users.display_name varchar(40)`).
- `timeZone`: an IANA zone name. The app sends the phone's zone
  (`Intl.DateTimeFormat().resolvedOptions().timeZone`).

Answers:

- **201** `Me` (with `teams: []`) and the `ym_session` cookie.
- **409** `{ "detail": "An account with this email already exists." }`
- **422** a rule above is broken.

### 3.2 `POST /v1/auth/login`

Request: `{ "email": "alex@example.test", "password": "…" }`

- **200** `Me` and the `ym_session` cookie.
- **401** `{ "detail": "Email or password is incorrect." }` – the same sentence for an unknown email
  and a wrong password, so it does not reveal who has an account (Stage 1 §7.3).

### 3.3 `POST /v1/auth/logout` (added)

No body. **204**, and the cookie is cleared. Added so a shared phone can be handed over.

### 3.4 `GET /v1/me` (added)

- **200** `Me`.
- **401** when there is no valid session. The app sends the member to the log-in screen.

Added because the app must know, when it opens, whether the member is logged in and which team to
show. The cookie is httpOnly, so the app cannot read it.

### 3.5 `POST /v1/teams`

Request: `{ "name": "Weekly Movers" }` – 1 to 80 characters after trimming.

- **201** `{ "id": "9a0b…", "name": "Weekly Movers", "role": "OWNER" }`. The creator is the owner.
- **422** the name is empty or too long.

### 3.6 `GET /v1/teams/{teamId}/members` (added)

- **200** `{ "members": [Member, …] }`, sorted by `displayName` (never ranked, Q-07).
- **403** not a member of this team.

Added for the Team screen, where the owner creates invite links.

### 3.7 `POST /v1/teams/{teamId}/invites`

No body.

- **201**

  ```json
  {
    "code": "kP3x9QeVbN2mTtR7wYzA1c",
    "url": "/join/kP3x9QeVbN2mTtR7wYzA1c",
    "expiresAt": "2026-12-15T09:00:00Z"
  }
  ```

  `code` is 22 URL-safe characters (`invites.code char(22)`). `url` is a path; the app adds its own
  origin. The link works once and for 7 days (FU-06).
- **403** `{ "detail": "Only the team owner can invite people." }`

### 3.8 `POST /v1/invites/{code}/redeem`

No body. The member must be logged in (the join screen sends them to log in or register first and
then comes back).

- **200**

  ```json
  { "result": "JOINED", "team": { "id": "9a0b…", "name": "Weekly Movers", "role": "MEMBER" } }
  ```

  `result` is `JOINED`, or `ALREADY_MEMBER` when the member is already in the team (nothing changes
  and the invite stays unused, Figure 9).
- **410** `{ "detail": "This invite has expired. Ask for a new link." }` – unknown, expired or used.
- **409** `{ "detail": "This team is full (8 members)." }`

### 3.9 `GET /v1/teams/{teamId}/timeline?from=YYYY-MM-DD&to=YYYY-MM-DD`

Both dates are included. `to` may not be before `from`, and the range is at most 42 days (six
weeks, enough for a month view); otherwise **422**.

- **200**

  ```json
  {
    "team": { "id": "9a0b…", "name": "Weekly Movers" },
    "from": "2026-12-07",
    "to": "2026-12-13",
    "today": "2026-12-08",
    "members": [Member, …],
    "items": [TimelineItem, …]
  }
  ```

  - `today` is today's date in the caller's time zone.
  - `members` are sorted by `displayName`. The app puts the caller's own lane first.
  - `items` holds every occurrence whose days (`availableFrom` to `scheduledDate`) overlap the range,
    for every member, except `CANCELLED` ones. Order: `scheduledDate`, then member (by
    `displayName`, as in `members`), then `title`;
    items whose title the caller may not see (someone else's private goal) come last (§4).
  - An occurrence still `PLANNED` after 00:05 on the next day in its owner's zone is sent as `MISSED`
    (FR-15), even if the background job has not marked it yet.
- **403** not a member of this team.

The Today list uses the same endpoint with `from` = `to` = today, and shows the caller's own items.

### 3.10 `GET /v1/occurrences/{occurrenceId}` (added)

Added because Appendix D.2 has no endpoint that reads one goal's proof and messages, which W3 needs.

- **200**

  ```json
  {
    "occurrence": TimelineItem,
    "teamId": "9a0b…",
    "owner": Member,
    "goal": {
      "id": "77aa…",
      "title": "Gym",
      "category": "FITNESS",
      "visibility": "TEAM",
      "frequency": "TIMES_PER_WEEK",
      "timesPerWeek": 3,
      "weekdays": null,
      "startDate": "2026-12-07",
      "dueDate": "2026-12-31"
    },
    "completion": Completion,
    "encouragements": [Encouragement, …]
  }
  ```

  - `owner` is the member the occurrence is planned for.
  - `completion` is null until it is completed.
  - `encouragements` are oldest first.
- **403** not a member of the team, or someone else's **private** goal.

### 3.11 `POST /v1/teams/{teamId}/goals`

Request:

```json
{
  "title": "Gym",
  "category": "FITNESS",
  "startDate": "2026-12-07",
  "dueDate": "2026-12-31",
  "frequency": "TIMES_PER_WEEK",
  "timesPerWeek": 3,
  "weekdays": null,
  "visibility": "TEAM"
}
```

- `title`: 1 to 80 characters after trimming.
- `category` **(added list)**: `FITNESS`, `STUDY`, `WORK`, `HEALTH`, `HOME` or `OTHER`. FR-02 and
  the data design (`goals.category varchar(12)`) have a category, but Stage 1 does not list the
  values.
- `dueDate` may not be before `startDate`. The same day is allowed (UT-02).
- `frequency`: `ONCE`, `DAILY`, `TIMES_PER_WEEK` or `WEEKDAYS`.
  - `timesPerWeek`: 1–7, only with `TIMES_PER_WEEK`; otherwise null.
  - `weekdays`: a list of `MON`, `TUE`, `WED`, `THU`, `FRI`, `SAT`, `SUN`, at least one, only with
    `WEEKDAYS`; otherwise null. (The database keeps them as a bit mask; the API uses names so
    nobody has to remember which bit is Monday.)
- `visibility`: `TEAM` or `PRIVATE`.
- Shared goals ("shared with chosen teammates", FR-02) are not in this version: the goal belongs
  to the caller only.

Answers:

- **201** `{ "goal": { …the goal object of 3.10… }, "occurrenceCount": 12 }`
- **403** not a member of this team.
- **422** a rule above is broken, for example
  `{ "detail": "The due date cannot be before the start date." }`

### 3.12 `POST /v1/occurrences/{occurrenceId}/completion` – `multipart/form-data`

Multipart, because the proof may be a photo file.

| Field | Type | Rule |
|---|---|---|
| `clientRequestId` | UUID text | Required. Made on the phone, once per completion. Sending it again (a retry, or an offline sync) gives the first answer again and never a second record (IT-02). |
| `proofLevel` | text | Required: `NOTE_OR_PHOTO`, `PHOTO` or `STAMPED_PHOTO`. The member chooses it (FU-10). |
| `completedAt` | ISO time with zone | Required: the phone's time at completion. At most 5 minutes ahead of the server. |
| `note` | text | Optional, 1–500 characters after trimming. |
| `photo` | file | Optional. JPEG, PNG or WebP, at most 10 MB. |
| `photoCapturedAt` | ISO time with zone | Required with a level 3 photo: when the in-app camera took it. |
| `photoCapturedInApp` | `true` or `false` | `true` only when the photo came from the in-app camera. Default `false`. |

What each level needs (`backend/app/domain/completion.py`):

- `NOTE_OR_PHOTO`: a note or a photo (or both).
- `PHOTO`: a photo. A note may be added.
- `STAMPED_PHOTO`: a photo with `photoCapturedInApp=true` and `photoCapturedAt` no later than
  `completedAt` plus 5 minutes.

Answers:

- **201** `{ "completion": Completion, "occurrence": TimelineItem }` the first time.
- **200** the same body when the same `clientRequestId` arrives again.
- **403** `{ "detail": "Only the member this goal is planned for can complete it." }`
- **409** the occurrence is already completed with a different `clientRequestId`.
- **422** the proof does not fit the level, the day has ended, the goal is not due yet, or the
  phone's clock is too far ahead. `detail` says which.

### 3.13 `POST /v1/occurrences/{occurrenceId}/encouragements`

Request, one of:

```json
{ "kind": "TEXT", "text": "Nice one, Sam!" }
```

```json
{ "kind": "REACTION", "emoji": "👏" }
```

- **201** `Encouragement`.
- **403** `{ "detail": "Encouragement is for teammates' goals." }` – your own goal, or not a member.
- **422** the goal is not completed yet, the text is empty or over 280 characters, or the emoji is
  not one of the four.

## 4. Decisions made while building the back end (build step 4, 9 December 2026)

- **An unknown team ID gets 403, not 404.** The answer is the same as for someone else's team, so
  team IDs cannot be probed (IT-01). Unknown occurrence IDs still get 404.
- **Proof links** are served by `GET /v1/files/{key}?expires=…&sig=…` (HMAC-SHA256 over the key and
  the expiry time). An expired or changed link gets 403. Photos are checked by their first bytes
  (JPEG, PNG or WebP), not by the file name or `Content-Type`.
- **A goal runs for at most a year** (366 days from start to due date), so a mistyped year cannot
  plan thousands of occurrences in one request: 422 "A goal can run for at most a year…".
- **`wasOffline`** is true when the completion arrived more than 5 minutes after the phone
  recorded it, until the offline queue (build step 7) sends its own flag.
- **Log out** also deletes the session on the server, so a copied cookie stops working.

**Added after the security review of 9 December 2026** (AI_LOG entry 6):

- **Timeline order** (changes §3.9): by day, member name, then title, and goals whose title
  the caller may not see come **last**. Ordering by a hidden title would let a teammate
  work it out letter by letter.
- **413** for a request body over 11 MB (a 10 MB photo plus the form), refused before the
  log-in check runs. The body is plain text, not JSON; the app shows its own sentence.
  A form with more than 10 fields or more than 1 file gets 400.
- **403 "This request must come from the YourMove app itself."** for a change of data
  (POST) that the browser marks as sent from another site (`Sec-Fetch-Site`), on top of
  the SameSite=Lax cookie.
- **The API docs** (`/v1/docs`, `/v1/openapi.json`) exist only when `APP_ENV` is
  `development` or `test`.
- **Known limit:** registering with an email that already has an account answers 409, so
  it tells a visitor that the account exists. Hiding it needs a confirmation email (Stage
  3 backlog).

## 5. Not in this version

Listed in Appendix D.2 but not needed by the W1–W3 screens, so they are left for a later version
of this contract: password reset, team target, `PATCH /v1/goals/{goalId}` (editing a goal),
`POST /v1/sync` (offline queue, build step 7), vouches, reschedule (comeback plan), summary,
check-ins, notification preferences, push subscriptions, calendar feed and live updates (SSE).
