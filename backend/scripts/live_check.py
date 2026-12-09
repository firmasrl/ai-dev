"""Live check: the running app over real HTTP, the way a phone uses it.

    python scripts/live_check.py                         (from backend/; API and Vite running)
    python scripts/live_check.py http://127.0.0.1:8000   (the API alone, without the proxy)

The pytest suite calls the API inside the test process, with a fixed clock. This script
talks to the real servers instead (uvicorn, through the Vite proxy by default), with the
real clock and real cookies. So it also checks what the tests cannot: the HTTP layer, the
proxy, the cookie flags and the real upload parsing. Each check has an ID (L-01 ...) that
stays the same, so Stage 3 can rerun it as a regression test and compare the results.

Each run makes three new made-up members (example.com) with a random password, and leaves
them in the database. Use it only against a local or test database.
"""

import secrets
import statistics
import sys
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx2

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173"
ZONE = "Europe/London"
TINY_PNG = bytes.fromhex(  # the smallest valid PNG, 1 x 1 pixel
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)
XSS = '<img src=x onerror="alert(1)"> Nice one!'
failures: list[str] = []
done: list[str] = []


def check(check_id: str, what: str, ok: bool, seen: object = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {check_id}  {what}" + ("" if ok else f"  -> got {seen!r}"))
    done.append(check_id)
    if not ok:
        failures.append(check_id)


@dataclass
class Person:
    client: httpx2.Client
    me: dict[str, Any]
    email: str
    password: str
    set_cookie: str


def sign_up(name: str) -> Person:
    client = httpx2.Client(base_url=BASE, timeout=60)
    email = f"{name.lower()}.live.{uuid4().hex[:8]}@example.com"
    password = secrets.token_urlsafe(16)  # never stored anywhere but the database hash
    answer = client.post(
        "/v1/auth/register",
        json={"email": email, "password": password, "displayName": name, "timeZone": ZONE},
    )
    answer.raise_for_status()
    return Person(client, answer.json(), email, password, answer.headers.get("set-cookie", ""))


def complete(
    person: Person, occurrence_id: str, photo: bytes | None = None, **form: str
) -> httpx2.Response:
    fields = {
        "clientRequestId": str(uuid4()),
        "proofLevel": "NOTE_OR_PHOTO",
        "completedAt": datetime.now(UTC).isoformat(),
        **form,
    }
    files = {"photo": ("proof.png", photo, "image/png")} if photo is not None else None
    return person.client.post(
        f"/v1/occurrences/{occurrence_id}/completion", data=fields, files=files
    )


def todays_item(person: Person, team_id: str, goal_id: str, today: date) -> dict[str, Any]:
    answer = person.client.get(
        f"/v1/teams/{team_id}/timeline", params={"from": str(today), "to": str(today)}
    )
    answer.raise_for_status()
    return next(i for i in answer.json()["items"] if i["goalId"] == goal_id)


def median_ms(send: Any) -> float:
    times = []
    for _ in range(3):
        start = time.perf_counter()
        send()
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times)


def main() -> int:
    print(f"YourMove live check against {BASE} at {datetime.now(UTC):%Y-%m-%d %H:%M} UTC\n")
    today = datetime.now(ZoneInfo(ZONE)).date()

    health = httpx2.get(f"{BASE}/v1/health", timeout=10)
    check("L-01", "the API answers through the proxy", health.status_code == 200, health.text)

    # ------------------------------------------------------------ accounts (FR-01, NFR-04)
    alex, sam, casey = sign_up("Alex"), sign_up("Sam"), sign_up("Casey")
    cookie = alex.set_cookie.lower()
    check(
        "L-02",
        "session cookie is HttpOnly, SameSite=Lax, Path=/, 30 days",
        all(f in cookie for f in ("httponly", "samesite=lax", "path=/", "max-age=2592000")),
        alex.set_cookie,
    )
    check("L-03", "the register answer holds no password or hash", "password" not in str(alex.me))
    anonymous = httpx2.Client(base_url=BASE, timeout=30)
    answer = anonymous.get("/v1/me")
    check("L-04", "no cookie -> 401", answer.status_code == 401, answer.status_code)

    # ------------------------------------------------------------ teams and invites
    team = alex.client.post("/v1/teams", json={"name": "Live check team"}).json()
    team_id = team["id"]
    invite = alex.client.post(f"/v1/teams/{team_id}/invites").json()
    joined = sam.client.post(f"/v1/invites/{invite['code']}/redeem").json()
    check("L-05", "an invite link joins Sam to the team", joined.get("result") == "JOINED", joined)
    answer = casey.client.post(f"/v1/invites/{invite['code']}/redeem")
    check("L-06", "a used invite link -> 410", answer.status_code == 410, answer.status_code)

    # ------------------------------------------------------------ goals
    week = {"startDate": str(today), "dueDate": str(today + timedelta(days=6))}
    goal = alex.client.post(
        f"/v1/teams/{team_id}/goals",
        json={"title": "Gym", "category": "FITNESS", "frequency": "DAILY", **week},
    ).json()["goal"]
    secret = alex.client.post(
        f"/v1/teams/{team_id}/goals",
        json={
            "title": "Dentist",
            "category": "HEALTH",
            "frequency": "ONCE",
            "visibility": "PRIVATE",
            **week,
        },
    ).json()["goal"]
    occurrence_id = todays_item(alex, team_id, goal["id"], today)["id"]

    # ------------------------------------------------------------ IT-01: another team
    casey.client.post("/v1/teams", json={"name": "Casey's own team"})
    outsider = {
        "timeline": casey.client.get(
            f"/v1/teams/{team_id}/timeline", params={"from": str(today), "to": str(today)}
        ),
        "members": casey.client.get(f"/v1/teams/{team_id}/members"),
        "new goal": casey.client.post(
            f"/v1/teams/{team_id}/goals",
            json={"title": "Sneaky", "category": "OTHER", "frequency": "DAILY", **week},
        ),
        "goal detail": casey.client.get(f"/v1/occurrences/{occurrence_id}"),
        "complete": complete(casey, occurrence_id, note="not mine"),
        "unknown team": casey.client.get(f"/v1/teams/{uuid4()}/members"),
    }
    codes = {name: a.status_code for name, a in outsider.items()}
    check("L-07", "IT-01: a non-member gets 403 everywhere", set(codes.values()) == {403}, codes)
    leaked = [name for name, a in outsider.items() if "Gym" in a.text]
    check("L-08", "IT-01: no goal data in the 403 answers", not leaked, leaked)

    # ------------------------------------------------------------ FR-09: private goals
    private_item = todays_item(sam, team_id, secret["id"], today)
    check(
        "L-09",
        "FR-09: a teammate sees a private goal without its title or category",
        private_item["title"] is None and private_item["category"] is None,
        private_item,
    )
    answer = sam.client.get(f"/v1/occurrences/{private_item['id']}")
    check("L-10", "FR-09: its detail -> 403", answer.status_code == 403, answer.status_code)
    sams_view = [
        i["title"]
        for i in sam.client.get(
            f"/v1/teams/{team_id}/timeline", params={"from": str(today), "to": str(today)}
        ).json()["items"]
        if i["memberId"] == alex.me["id"]
    ]
    check(
        "L-29",
        "FR-09: hidden titles come last, so their place gives nothing away",
        sams_view == ["Gym", None],  # by title, the hidden "Dentist" would come before "Gym"
        sams_view,
    )
    answer = complete(sam, occurrence_id, note="I did it for Alex")
    check("L-11", "Sam cannot complete Alex's goal -> 403", answer.status_code == 403, answer.text)

    # ------------------------------------------------------------ proof photos (FR-11, IT-04)
    answer = complete(alex, occurrence_id, photo=b"just text, named proof.png")
    check("L-12", "a file that is not an image -> 422", answer.status_code == 422, answer.text)
    too_big = TINY_PNG + bytes(10 * 1024 * 1024)
    answer = complete(alex, occurrence_id, photo=too_big)
    check("L-13", "a photo over 10 MB -> 422", answer.status_code == 422, answer.text)

    request_id = str(uuid4())
    first = complete(
        alex,
        occurrence_id,
        clientRequestId=request_id,
        note="Leg day done",
        photo=TINY_PNG,
        photoCapturedInApp="true",
    )
    check("L-14", "complete with a note and a photo -> 201", first.status_code == 201, first.text)
    again = complete(
        alex, occurrence_id, clientRequestId=request_id, note="Leg day done", photo=TINY_PNG
    )
    same = (
        again.status_code == 200
        and again.json()["completion"]["id"] == (first.json()["completion"]["id"])
    )
    check("L-15", "IT-02: the same request again -> 200, stored once", same, again.status_code)

    url = first.json()["completion"]["photo"]["url"]
    photo = anonymous.get(url)
    headers = photo.headers
    check(
        "L-16",
        "IT-04: the signed link serves the PNG, private, nosniff",
        photo.status_code == 200
        and photo.content == TINY_PNG
        and headers.get("content-type") == "image/png"
        and headers.get("x-content-type-options") == "nosniff"
        and headers.get("cache-control", "").startswith("private"),
        (photo.status_code, dict(headers)),
    )
    tampered = url[:-1] + ("0" if url[-1] != "0" else "1")
    answer = anonymous.get(tampered)
    check(
        "L-17", "IT-04: a changed signature -> 403", answer.status_code == 403, answer.status_code
    )
    key = url.split("/v1/files/")[1].split("?")[0]
    answer = anonymous.get(f"/v1/files/{key}", params={"expires": 1, "sig": "0" * 64})
    check("L-18", "IT-04: an expired link -> 403", answer.status_code == 403, answer.status_code)
    answer = anonymous.get("/v1/files/..%2F..%2Fpyproject.toml", params={"expires": 1, "sig": "x"})
    check("L-19", "no path traversal through the file link", answer.status_code in {403, 404})

    # ------------------------------------------------------------ encouragement (FR-06)
    cheer = sam.client.post(
        f"/v1/occurrences/{occurrence_id}/encouragements", json={"kind": "REACTION", "emoji": "👏"}
    )
    check("L-20", "Sam reacts to Alex's completion -> 201", cheer.status_code == 201, cheer.text)
    message = sam.client.post(
        f"/v1/occurrences/{occurrence_id}/encouragements", json={"kind": "TEXT", "text": XSS}
    )
    detail = alex.client.get(f"/v1/occurrences/{occurrence_id}").json()
    texts = [e["text"] for e in detail["encouragements"]]
    check(
        "L-21",
        "HTML in a message is stored and returned as plain text (the screen shows it as text)",
        message.status_code == 201 and XSS in texts,
        texts,
    )

    # ------------------------------------------------------------ input limits
    answer = alex.client.post(
        f"/v1/teams/{team_id}/goals",
        json={"title": "x" * 81, "category": "OTHER", "frequency": "DAILY", **week},
    )
    check("L-22", "a title of 81 characters -> 422", answer.status_code == 422, answer.status_code)
    span = {"from": str(today), "to": str(today + timedelta(days=42))}
    answer = alex.client.get(f"/v1/teams/{team_id}/timeline", params=span)
    check("L-23", "a timeline of 43 days -> 422", answer.status_code == 422, answer.status_code)
    name = "Robert'); DROP TABLE users;--"
    odd = alex.client.post("/v1/teams", json={"name": name})
    still = alex.client.get("/v1/me")
    check(
        "L-24",
        "SQL in a team name is stored as text; the database is unharmed",
        odd.status_code == 201 and odd.json()["name"] == name and still.status_code == 200,
        (odd.status_code, still.status_code),
    )

    nul = alex.client.post(
        f"/v1/teams/{team_id}/goals",
        json={"title": "Gym\x00", "category": "OTHER", "frequency": "DAILY", **week},
    )
    check("L-32", "a null character in text -> 422, not a crash", nul.status_code == 422)
    huge = anonymous.post(
        f"/v1/occurrences/{occurrence_id}/completion",
        content=bytes(12 * 1024 * 1024),
        headers={"Content-Type": "application/octet-stream"},
    )
    check("L-30", "a 12 MB body -> 413 before the log-in check", huge.status_code == 413)
    forged = alex.client.post(
        "/v1/teams", json={"name": "Forged"}, headers={"Sec-Fetch-Site": "cross-site"}
    )
    check("L-31", "a change sent from another site -> 403 (CSRF)", forged.status_code == 403)

    # ------------------------------------------------------------ log in, log out (NFR-04)
    def login(email: str, password: str) -> httpx2.Response:
        return anonymous.post("/v1/auth/login", json={"email": email, "password": password})

    wrong = login(alex.email, "not the password")
    unknown = login(f"nobody.{uuid4().hex[:8]}@example.com", "not the password")
    check(
        "L-25",
        "wrong password and unknown email get the same 401 answer",
        wrong.status_code == unknown.status_code == 401 and wrong.json() == unknown.json(),
        (wrong.text, unknown.text),
    )
    wrong_ms = median_ms(lambda: login(alex.email, "not the password"))
    unknown_ms = median_ms(lambda: login(f"nobody.{uuid4().hex[:8]}@example.com", "x" * 12))
    check(
        "L-26",
        f"similar answer times (wrong {wrong_ms:.0f} ms, unknown {unknown_ms:.0f} ms)",
        unknown_ms > 0.5 * wrong_ms,
    )
    good = login(alex.email, alex.password)
    check("L-27", "the right password logs in -> 200", good.status_code == 200, good.status_code)

    token = sam.client.cookies.get("ym_session")
    sam.client.post("/v1/auth/logout")
    copied = httpx2.Client(base_url=BASE, timeout=30, cookies={"ym_session": token or ""})
    answer = copied.get("/v1/me")
    check("L-28", "after log out, a copied cookie -> 401", answer.status_code == 401)

    passed = len(done) - len(failures)
    print(f"\n{passed} of {len(done)} passed." + (f" Failed: {failures}" if failures else ""))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
