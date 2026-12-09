# Test accounts (local demo data only)

These two logins belong to **made-up** members. They exist only in a local database loaded with
the demo seed (README, section 3):

```powershell
python -m app.seed
```

| Member | Email | Password | Time zone | Role |
|---|---|---|---|---|
| Alex | `alex.demo@example.com` | `yourmove-demo-2026` | Europe/Kyiv | Team owner |
| Sam | `sam.demo@example.com` | `yourmove-demo-2026` | Europe/London | Member |

- The password is **test-only**, published here on purpose so the marker can try the app. It is
  not a real person's password and works nowhere else. The teacher allowed two preloaded test
  files on 7 December 2026 (build recommendation §8); written confirmation is still to be asked.
- The seed stores the password only as an Argon2id hash, like any registration (NFR-04, IT-03).
- The seed refuses to run unless `APP_ENV` is `development` or `test`, so these accounts can never
  appear on a real server.
- `example.com` is reserved for examples (RFC 2606), so no real mailbox receives anything.

What the demo team shows on the timeline (week of today):

- Alex: "Gym" 3 times a week and "Read 20 pages" daily. Days already passed show as **missed**
  (FR-15).
- Sam: "Morning stretch" daily, **done** every day so far with a note as proof (FR-04, FR-11), and
  a reaction and a message from Alex on the latest one (FR-06). "Run 5 km" on Tuesday, Thursday
  and Saturday.
- Sam's "Dentist appointment" is **private**: Alex sees only a "Private" bar (FR-09).
