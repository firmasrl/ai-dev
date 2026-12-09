"""Accounts and sessions (contract §3.1-3.4; FR-01, NFR-04, IT-03)."""

import secrets
from datetime import timedelta
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError

from app.api.deps import (
    SESSION_COOKIE,
    ClockDep,
    CurrentUser,
    Db,
    HasherDep,
    ReposDep,
    token_hash,
)
from app.api.schemas import LoginIn, Me, RegisterIn, TeamRef
from app.config import get_settings
from app.domain.errors import Conflict
from app.domain.notifications import NotificationPreferences
from app.domain.users import PASSWORD_MAX_LENGTH, User, check_password
from app.ports.security import PasswordHasher

router = APIRouter(tags=["accounts"])

SESSION_LIFETIME = timedelta(days=30)
WRONG_LOGIN = "Email or password is incorrect."  # same words for both cases (Stage 1 §7.3)


@lru_cache
def _decoy_hash(hasher: PasswordHasher) -> str:
    return hasher.hash("decoy password, never matches")


def me_body(user: User, repos: ReposDep) -> Me:
    return Me(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        time_zone=user.time_zone,
        teams=[
            TeamRef(id=team.id, name=team.name, role=team.members[user.id])
            for team in repos.teams.teams_of(user.id)
        ],
    )


def _start_session(user: User, repos: ReposDep, clock: ClockDep, response: Response) -> None:
    token = secrets.token_urlsafe(32)  # 256 random bits; only its hash is stored
    repos.sessions.add(user.id, token_hash(token), clock.now() + SESSION_LIFETIME)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        path="/",
        httponly=True,  # page scripts cannot read it (XSS cannot steal the session)
        samesite="lax",  # not sent on cross-site POSTs (CSRF)
        secure=not get_settings().is_local,  # HTTPS only, except on the developer's PC
    )


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterIn,
    response: Response,
    db: Db,
    repos: ReposDep,
    clock: ClockDep,
    hasher: HasherDep,
) -> Me:
    check_password(body.password)
    user = User(  # checks the email, name and time zone before the slow hash runs
        email=body.email,
        display_name=body.display_name,
        time_zone=body.time_zone,
        password_hash="",
    )
    if repos.users.get_by_email(user.email) is not None:
        raise Conflict("An account with this email already exists.")
    user.password_hash = hasher.hash(body.password)
    try:
        repos.users.add(user, NotificationPreferences(time_zone=user.time_zone))
    except IntegrityError as error:  # the same email registered at the same moment
        raise Conflict("An account with this email already exists.") from error
    _start_session(user, repos, clock, response)
    db.commit()
    return me_body(user, repos)


@router.post("/auth/login")
def login(
    body: LoginIn,
    response: Response,
    db: Db,
    repos: ReposDep,
    clock: ClockDep,
    hasher: HasherDep,
) -> Me:
    if len(body.password) > PASSWORD_MAX_LENGTH:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, WRONG_LOGIN)
    user = repos.users.get_by_email(body.email)
    if user is None:
        # Hash anyway, so an unknown email takes as long as a wrong password and the
        # answer time does not reveal who has an account.
        hasher.verify(_decoy_hash(hasher), body.password)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, WRONG_LOGIN)
    if not hasher.verify(user.password_hash, body.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, WRONG_LOGIN)
    _start_session(user, repos, clock, response)
    db.commit()
    return me_body(user, repos)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    db: Db,
    repos: ReposDep,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> Response:
    """Ends this session on the server too, so a copied cookie stops working (shared phone)."""
    if token:
        repos.sessions.delete(token_hash(token))
        db.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/me")
def me(user: CurrentUser, repos: ReposDep) -> Me:
    return me_body(user, repos)
