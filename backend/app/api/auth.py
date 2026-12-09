"""Accounts and sessions (contract §3.1-3.4; FR-01, NFR-04, IT-03)."""

import secrets
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError

from app.api.deps import (
    SESSION_COOKIE,
    ClockDep,
    CurrentUser,
    Db,
    HasherDep,
    Repos,
    ReposDep,
    token_hash,
)
from app.api.schemas import LoginIn, Me, RegisterIn, TeamRef
from app.config import get_settings
from app.domain.errors import Conflict
from app.domain.notifications import NotificationPreferences
from app.domain.users import PASSWORD_MAX_LENGTH, User, check_password
from app.ports.clock import Clock

router = APIRouter(tags=["accounts"])

SESSION_LIFETIME = timedelta(days=30)
WRONG_LOGIN = "Email or password is incorrect."  # same words for both cases (Stage 1 §7.3)
# Known limit (Stage 3 backlog): unlike log in, this answer tells a visitor that the email
# has an account. Hiding it needs a confirmation email, which Stage 2 does not send.
EMAIL_TAKEN = "An account with this email already exists."


def me_body(user: User, repos: Repos) -> Me:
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


def _start_session(user: User, repos: Repos, clock: Clock, response: Response) -> None:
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
        raise Conflict(EMAIL_TAKEN)
    user.password_hash = hasher.hash(body.password)
    try:
        repos.users.add(user, NotificationPreferences(time_zone=user.time_zone))
    except IntegrityError as error:  # the same email registered at the same moment
        raise Conflict(EMAIL_TAKEN) from error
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
    # For an unknown email the hasher still does a full check (verify(None, ...)), so
    # the answer takes as long as for a wrong password and reveals nothing.
    known_hash = user.password_hash if user is not None else None
    if not hasher.verify(known_hash, body.password) or user is None:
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
