"""What every route gets: a database session, the repositories, the clock and the member.

One request = one transaction. A route that changes data calls `db.commit()` itself,
*before* it returns, so the member only ever sees a success that was really saved.
Anything not committed is rolled back when the session closes. Tests replace
`get_db`, `get_clock` and `get_file_store` (FastAPI dependency overrides).
"""

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.clock import SystemClock
from app.adapters.db import make_engine, make_session_factory
from app.adapters.files import LocalFileStore
from app.adapters.passwords import Argon2idHasher
from app.adapters.sql_repositories import (
    SqlCompletionRepository,
    SqlEncouragementRepository,
    SqlGoalRepository,
    SqlSessionRepository,
    SqlTeamRepository,
    SqlUserRepository,
)
from app.config import get_settings
from app.domain.users import User
from app.ports.clock import Clock
from app.ports.repositories import (
    CompletionRepository,
    EncouragementRepository,
    GoalRepository,
    SessionRepository,
    TeamRepository,
    UserRepository,
)
from app.ports.security import PasswordHasher

SESSION_COOKIE = "ym_session"


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return make_session_factory(make_engine(get_settings().database_url))


def get_db() -> Iterator[Session]:
    session = _session_factory()()
    try:
        yield session
    finally:
        session.close()  # rolls back whatever the route did not commit


def get_clock() -> Clock:
    return SystemClock()


@lru_cache
def get_hasher() -> PasswordHasher:
    return Argon2idHasher()


@lru_cache
def get_file_store() -> LocalFileStore:
    settings = get_settings()
    return LocalFileStore(settings.proof_dir, settings.signing_key)


@dataclass(frozen=True, slots=True)
class Repos:
    users: UserRepository
    sessions: SessionRepository
    teams: TeamRepository
    goals: GoalRepository
    completions: CompletionRepository
    encouragements: EncouragementRepository


def get_repos(db: Annotated[Session, Depends(get_db)]) -> Repos:
    return Repos(
        users=SqlUserRepository(db),
        sessions=SqlSessionRepository(db),
        teams=SqlTeamRepository(db),
        goals=SqlGoalRepository(db),
        completions=SqlCompletionRepository(db),
        encouragements=SqlEncouragementRepository(db),
    )


def token_hash(token: str) -> str:
    """Only this SHA-256 of the session token is stored, so a copy of the database
    cannot be used to log in (sessions.token_hash char(64))."""
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(
    repos: Annotated[Repos, Depends(get_repos)],
    clock: Annotated[Clock, Depends(get_clock)],
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> User:
    """The logged-in member, or 401 (contract §1: every route but register and log in)."""
    user_id = repos.sessions.user_for(token_hash(token), clock.now()) if token else None
    user = repos.users.get(user_id) if user_id else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please log in to continue.")
    return user


Db = Annotated[Session, Depends(get_db)]
ReposDep = Annotated[Repos, Depends(get_repos)]
ClockDep = Annotated[Clock, Depends(get_clock)]
HasherDep = Annotated[PasswordHasher, Depends(get_hasher)]
FilesDep = Annotated[LocalFileStore, Depends(get_file_store)]
CurrentUser = Annotated[User, Depends(current_user)]
