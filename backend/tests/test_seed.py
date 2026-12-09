"""The demo seed (build recommendation §8): loads once, hashes with Argon2id, local only."""

import pytest
from conftest import FixedClock
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.adapters.passwords import Argon2idHasher
from app.adapters.sql_repositories import SqlTeamRepository, SqlUserRepository
from app.config import Settings
from app.seed import ALEX, DEMO_PASSWORD, SAM, main, seed


def test_seed_loads_the_demo_team_once(db: Session, clock: FixedClock) -> None:
    hasher = Argon2idHasher()
    # The local database may hold the real demo team already (python -m app.seed). Remove it
    # inside this test's transaction only; the rollback after the test brings it back.
    db.execute(
        text(
            "DELETE FROM teams WHERE id IN (SELECT team_id FROM memberships m "
            "JOIN users u ON u.id = m.user_id WHERE u.email = :email)"
        ),
        {"email": ALEX[1]},
    )
    db.execute(text("DELETE FROM users WHERE email IN (:a, :s)"), {"a": ALEX[1], "s": SAM[1]})
    report = seed(db, clock, hasher)  # Monday 7 December, 10:00 UTC
    assert report.startswith("Demo team 'Weekly Movers' loaded: 2 members, 5 goals, 1 completions")

    users = SqlUserRepository(db)
    alex, sam = users.get_by_email(ALEX[1]), users.get_by_email(SAM[1])
    assert alex is not None
    assert sam is not None
    assert alex.password_hash.startswith("$argon2id$")
    assert hasher.verify(sam.password_hash, DEMO_PASSWORD)

    (team,) = SqlTeamRepository(db).teams_of(alex.id)
    assert team.owner_id == alex.id
    assert set(team.members) == {alex.id, sam.id}
    count = db.execute(
        text("SELECT count(*) FROM encouragements WHERE author_id = :id"), {"id": alex.id}
    ).scalar_one()
    assert count == 2  # a reaction and a message on Sam's latest completion

    again = seed(db, clock, hasher)
    assert again.startswith("The demo team is already there.")


def test_seed_refuses_to_run_outside_development() -> None:
    settings = Settings(database_url="postgresql+psycopg://u:p@127.0.0.1/db", app_env="production")
    with pytest.raises(SystemExit, match="only runs when APP_ENV is development or test"):
        main(settings)
