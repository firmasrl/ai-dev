"""Demo data, so the marker can try the app without building a team first.

    python -m app.seed        (from backend/, with the virtual environment active)

Build recommendation §8, "preloaded test files" (allowed by the teacher, 7 December 2026):
- one team of two made-up members (Alex in Kyiv, Sam in London: Stage 1 AT05);
- goals over the current week, one of them private (FR-09);
- completions with proof and encouragement on Sam's goal (FR-04, FR-06, FR-11).

The two logins are listed in TEST-ACCOUNTS.md. They exist only in a local database
seeded with this command. Passwords are hashed with Argon2id on load, like any
registration, and the seed refuses to run outside development or test mode.
Running it twice changes nothing.
"""

import sys
from datetime import date, time, timedelta

from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.adapters.clock import SystemClock
from app.adapters.db import make_engine, make_session_factory
from app.adapters.passwords import Argon2idHasher
from app.adapters.sql_repositories import (
    SqlCompletionRepository,
    SqlEncouragementRepository,
    SqlGoalRepository,
    SqlTeamRepository,
    SqlUserRepository,
)
from app.config import Settings, get_settings
from app.domain.completion import Proof, ProofLevel, complete_occurrence
from app.domain.goals import Goal, GoalPlan, Visibility
from app.domain.localtime import at_local, local_date
from app.domain.notifications import NotificationPreferences
from app.domain.recurrence import RecurrenceRule
from app.domain.teams import Role, Team
from app.domain.users import User
from app.ports.clock import Clock
from app.ports.security import PasswordHasher

# Test-only password for the two demo accounts, published in TEST-ACCOUNTS.md on purpose
# (teacher's permission, build recommendation §8). It is never a real person's password.
DEMO_PASSWORD = "yourmove-demo-2026"  # noqa: S105
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
ALEX = ("Alex", "alex.demo@example.com", "Europe/Kyiv")
SAM = ("Sam", "sam.demo@example.com", "Europe/London")


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _user(name: str, email: str, zone: str, hasher: PasswordHasher) -> User:
    return User(
        email=email,
        display_name=name,
        time_zone=zone,
        password_hash=hasher.hash(DEMO_PASSWORD),
    )


def seed(session: Session, clock: Clock, hasher: PasswordHasher) -> str:
    """Load the demo team. Returns a one-line report; does nothing if it is already there."""
    users = SqlUserRepository(session)
    if users.get_by_email(ALEX[1]) is not None:
        return "The demo team is already there. Log in with an account from TEST-ACCOUNTS.md."

    now = clock.now()
    alex, sam = (_user(*person, hasher=hasher) for person in (ALEX, SAM))
    for person in (alex, sam):
        users.add(person, NotificationPreferences(time_zone=person.time_zone))

    team = Team(name="Weekly Movers", owner_id=alex.id, members={sam.id: Role.MEMBER})
    SqlTeamRepository(session).add(team)

    monday = _monday(local_date(now, alex.time_zone))
    four_weeks = monday + timedelta(days=27)
    goals = SqlGoalRepository(session)

    def add_goal(
        owner: User,
        title: str,
        category: str,
        rule: RecurrenceRule,
        due: date = four_weeks,
        visibility: Visibility = Visibility.TEAM,
    ) -> Goal:
        plan = GoalPlan(title, monday, due, rule, visibility)
        goal = Goal(team.id, owner.id, plan, (owner.id,), category=category)
        goals.add(goal, goal.plan_occurrences())
        return goal

    add_goal(alex, "Gym", "FITNESS", RecurrenceRule.times_a_week(3))
    add_goal(alex, "Read 20 pages", "STUDY", RecurrenceRule.daily())
    stretch = add_goal(sam, "Morning stretch", "HEALTH", RecurrenceRule.daily())
    add_goal(sam, "Run 5 km", "FITNESS", RecurrenceRule.on_weekdays(1, 3, 5))  # Tue, Thu, Sat
    add_goal(
        sam,
        "Dentist appointment",
        "HEALTH",
        RecurrenceRule.once(),
        due=monday + timedelta(days=11),
        visibility=Visibility.PRIVATE,  # Alex sees only a "Private" bar (FR-09)
    )

    # Sam has done the morning stretch every day this week so far, with a note as proof.
    completions = SqlCompletionRepository(session)
    today_sam = local_date(now, sam.time_zone)
    done = []
    for entry in goals.timeline(team.id, monday, today_sam):
        occurrence = entry.occurrence
        if entry.goal_id != stretch.id:
            continue
        at = min(now, at_local(occurrence.scheduled_date, time(7, 30), sam.time_zone))
        completion = complete_occurrence(
            occurrence,
            completer_id=sam.id,
            level=ProofLevel.NOTE_OR_PHOTO,
            proofs=[Proof.note("10 minutes, before breakfast")],
            device_completed_at=at,
            received_at=at,  # as if it had arrived at once
            owner_time_zone=sam.time_zone,
            client_request_id=occurrence.id,  # any fixed UUID: keeps the seed repeatable
        )
        completions.add_once(completion)
        done.append(occurrence)
    goals.save_occurrences(done)

    # Alex cheers on the latest one.
    if done:
        encouragements = SqlEncouragementRepository(session)
        encouragements.add(done[-1].id, alex.id, "REACTION", "💪", now)
        encouragements.add(done[-1].id, alex.id, "TEXT", "Great streak, Sam!", now)

    return (
        f"Demo team 'Weekly Movers' loaded: 2 members, 5 goals, {len(done)} completions. "
        "Log in with an account from TEST-ACCOUNTS.md."
    )


def main(settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    if not settings.is_local:
        sys.exit("The demo seed only runs when APP_ENV is development or test.")
    # The setting describes this computer, not the database: a developer's PC pointed at
    # a hosted database must not put accounts with a published password there.
    if make_url(settings.database_url).host not in LOCAL_HOSTS:
        sys.exit("The demo seed only writes to a database on this computer (localhost).")
    engine = make_engine(settings.database_url)
    with make_session_factory(engine)() as session:
        report = seed(session, SystemClock(), Argon2idHasher())
        session.commit()
    engine.dispose()
    print(report)


if __name__ == "__main__":
    main()
