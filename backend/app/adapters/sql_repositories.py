"""SQLAlchemy implementations of the repository ports (`app.ports.repositories`).

Each repository works inside the Session it is given and never commits: the caller
decides when one request's work is saved (one transaction per request).
Rows are turned into domain objects on the way out, so the business rules never see
SQLAlchemy objects.
"""

from collections.abc import Sequence
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.adapters.orm import (
    CompletionRow,
    EncouragementRow,
    GoalParticipantRow,
    GoalRow,
    InviteRow,
    MembershipRow,
    NotificationPreferencesRow,
    OccurrenceRow,
    ProofRow,
    SessionRow,
    TeamRow,
    UserRow,
    VouchRow,
)
from app.domain.completion import Completion, Proof, ProofKind, ProofLevel
from app.domain.goals import Goal, GoalPlan, Visibility
from app.domain.localtime import as_utc
from app.domain.notifications import NotificationPreferences
from app.domain.occurrence import GoalOccurrence, OccurrenceStatus
from app.domain.recurrence import Frequency, RecurrenceRule
from app.domain.teams import Invite, Role, Team
from app.domain.users import User
from app.ports.repositories import StoredEncouragement, TimelineEntry


# ---------------------------------------------------------------------- users
def _user(row: UserRow) -> User:
    return User(
        email=row.email,
        display_name=row.display_name,
        time_zone=row.time_zone,
        password_hash=row.password_hash,
        id=row.id,
    )


class SqlUserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, user: User, preferences: NotificationPreferences) -> None:
        self.session.add(
            UserRow(
                id=user.id,
                email=user.email,
                password_hash=user.password_hash,
                display_name=user.display_name,
                time_zone=user.time_zone,
                preferences=NotificationPreferencesRow(
                    quiet_start=preferences.quiet_start,
                    quiet_end=preferences.quiet_end,
                    daily_max=preferences.daily_max,
                    morning_digest=preferences.morning_digest,
                    evening_digest=preferences.evening_digest,
                    live_moves=preferences.live_moves,
                ),
            )
        )
        self.session.flush()

    def get(self, user_id: UUID) -> User | None:
        row = self.session.get(UserRow, user_id)
        return None if row is None or row.deleted_at is not None else _user(row)

    def get_many(self, user_ids: Sequence[UUID]) -> dict[UUID, User]:
        """Several users in one query (a team's members, the authors of messages)."""
        if not user_ids:
            return {}
        rows = self.session.scalars(
            select(UserRow).where(UserRow.id.in_(set(user_ids)), UserRow.deleted_at.is_(None))
        )
        return {row.id: _user(row) for row in rows}

    def get_by_email(self, email: str) -> User | None:
        row = self.session.scalar(
            select(UserRow).where(
                UserRow.email == email.strip().lower(), UserRow.deleted_at.is_(None)
            )
        )
        return None if row is None else _user(row)

    def preferences(self, user_id: UUID) -> NotificationPreferences:
        user = self.session.get(UserRow, user_id)
        if user is None:
            raise LookupError(f"No user {user_id}")
        p = user.preferences
        return NotificationPreferences(
            time_zone=user.time_zone,
            quiet_start=p.quiet_start,
            quiet_end=p.quiet_end,
            daily_max=p.daily_max,
            morning_digest=p.morning_digest,
            evening_digest=p.evening_digest,
            live_moves=p.live_moves,
        )


class SqlSessionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, user_id: UUID, token_hash: str, expires_at: datetime) -> None:
        self.session.add(
            SessionRow(user_id=user_id, token_hash=token_hash, expires_at=as_utc(expires_at))
        )
        self.session.flush()

    def user_for(self, token_hash: str, now: datetime) -> UUID | None:
        return self.session.scalar(
            select(SessionRow.user_id).where(
                SessionRow.token_hash == token_hash, SessionRow.expires_at > as_utc(now)
            )
        )

    def delete(self, token_hash: str) -> None:
        row = self.session.scalar(select(SessionRow).where(SessionRow.token_hash == token_hash))
        if row is not None:
            self.session.delete(row)
            self.session.flush()


# ---------------------------------------------------------------------- teams
def _team(row: TeamRow) -> Team:
    members = {m.user_id: Role(m.role) for m in row.memberships}
    owner = next(user for user, role in members.items() if role is Role.OWNER)
    return Team(
        name=row.name,
        owner_id=owner,
        members=members,
        weekly_target=row.weekly_target,
        id=row.id,
    )


def _invite(row: InviteRow) -> Invite:
    return Invite(
        team_id=row.team_id,
        created_by=row.created_by,
        created_at=row.created_at,
        code=row.code,
        expires_at=row.expires_at,
        used_at=row.used_at,
        used_by=row.used_by,
    )


class SqlTeamRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _row(self, team_id: UUID, *, lock: bool = False) -> TeamRow | None:
        query = (
            select(TeamRow).where(TeamRow.id == team_id).options(selectinload(TeamRow.memberships))
        )
        if lock:
            # SELECT ... FOR UPDATE: two people joining at once wait for each other, so the
            # team can never pass 8 members (FU-07). populate_existing reloads the row.
            query = query.with_for_update().execution_options(populate_existing=True)
        return self.session.scalar(query)

    def add(self, team: Team) -> None:
        self.session.add(
            TeamRow(
                id=team.id,
                name=team.name,
                weekly_target=team.weekly_target,
                memberships=[
                    MembershipRow(user_id=user, role=role.value)
                    for user, role in team.members.items()
                ],
            )
        )
        self.session.flush()

    def get(self, team_id: UUID, *, lock: bool = False) -> Team | None:
        row = self._row(team_id, lock=lock)
        return None if row is None else _team(row)

    def save(self, team: Team) -> None:
        row = self._row(team.id)
        if row is None:
            raise LookupError(f"No team {team.id}")
        row.name = team.name
        row.weekly_target = team.weekly_target
        stored = {m.user_id for m in row.memberships}
        row.memberships.extend(
            MembershipRow(user_id=user, role=role.value)
            for user, role in team.members.items()
            if user not in stored
        )
        self.session.flush()

    def teams_of(self, user_id: UUID) -> list[Team]:
        rows = self.session.scalars(
            select(TeamRow)
            .join(MembershipRow, MembershipRow.team_id == TeamRow.id)
            .where(MembershipRow.user_id == user_id)
            .options(selectinload(TeamRow.memberships))
            .order_by(TeamRow.created_at)
        )
        return [_team(row) for row in rows]

    def add_invite(self, invite: Invite) -> None:
        self.session.add(
            InviteRow(
                code=invite.code,
                team_id=invite.team_id,
                created_by=invite.created_by,
                created_at=invite.created_at,
                expires_at=invite.expires_at,
            )
        )
        self.session.flush()

    def get_invite(self, code: str, *, lock: bool = False) -> Invite | None:
        """`lock=True` holds the invite row until commit, so a link is used only once (FU-06)."""
        query = select(InviteRow).where(InviteRow.code == code)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        row = self.session.scalar(query)
        return None if row is None else _invite(row)

    def save_invite(self, invite: Invite) -> None:
        row = self.session.scalar(select(InviteRow).where(InviteRow.code == invite.code))
        if row is None:
            raise LookupError(f"No invite {invite.code}")
        row.used_at = invite.used_at
        row.used_by = invite.used_by
        self.session.flush()


# ---------------------------------------------------------------------- goals
def _rule(row: GoalRow) -> RecurrenceRule:
    frequency = Frequency(row.frequency)
    if frequency is Frequency.TIMES_PER_WEEK:
        return RecurrenceRule.times_a_week(row.times_per_week or 0)
    if frequency is Frequency.WEEKDAYS:
        return RecurrenceRule.from_mask(row.weekdays or 0)
    return RecurrenceRule(frequency)


def _goal(row: GoalRow) -> Goal:
    return Goal(
        team_id=row.team_id,
        owner_id=row.owner_id,
        plan=GoalPlan(
            title=row.title,
            start_date=row.start_date,
            due_date=row.due_date,
            rule=_rule(row),
            visibility=Visibility(row.visibility),
        ),
        participant_ids=tuple(p.user_id for p in row.participants),
        category=row.category,
        id=row.id,
    )


def _occurrence(row: OccurrenceRow) -> GoalOccurrence:
    return GoalOccurrence(
        goal_id=row.goal_id,
        participant_id=row.participant_id,
        scheduled_date=row.scheduled_date,
        available_from=row.available_from,
        status=OccurrenceStatus(row.status),
        rescheduled_from_id=row.rescheduled_from_id,
        id=row.id,
    )


def _occurrence_row(occurrence: GoalOccurrence) -> OccurrenceRow:
    return OccurrenceRow(
        id=occurrence.id,
        goal_id=occurrence.goal_id,
        participant_id=occurrence.participant_id,
        scheduled_date=occurrence.scheduled_date,
        available_from=occurrence.available_from,
        status=occurrence.status.value,
        rescheduled_from_id=occurrence.rescheduled_from_id,
    )


class SqlGoalRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, goal: Goal, occurrences: Sequence[GoalOccurrence]) -> None:
        rule = goal.plan.rule
        self.session.add(
            GoalRow(
                id=goal.id,
                team_id=goal.team_id,
                owner_id=goal.owner_id,
                title=goal.plan.title,
                category=goal.category,
                start_date=goal.plan.start_date,
                due_date=goal.plan.due_date,
                frequency=rule.frequency.value,
                times_per_week=rule.times_per_week,
                weekdays=rule.weekdays_mask or None,
                visibility=goal.plan.visibility.value,
                participants=[GoalParticipantRow(user_id=u) for u in goal.participant_ids],
            )
        )
        self.session.flush()  # the goal row must exist before its occurrences
        self.session.add_all(_occurrence_row(o) for o in occurrences)
        self.session.flush()

    def get(self, goal_id: UUID) -> Goal | None:
        row = self.session.scalar(
            select(GoalRow)
            .where(GoalRow.id == goal_id, GoalRow.deleted_at.is_(None))
            .options(selectinload(GoalRow.participants))
        )
        return None if row is None else _goal(row)

    def get_occurrence(self, occurrence_id: UUID) -> GoalOccurrence | None:
        row = self.session.get(OccurrenceRow, occurrence_id)
        return None if row is None else _occurrence(row)

    def save_occurrences(self, occurrences: Sequence[GoalOccurrence]) -> None:
        """Insert new occurrences and update the status of known ones."""
        for occurrence in occurrences:
            row = self.session.get(OccurrenceRow, occurrence.id)
            if row is None:
                self.session.add(_occurrence_row(occurrence))
            else:
                row.status = occurrence.status.value
                row.scheduled_date = occurrence.scheduled_date
                row.rescheduled_from_id = occurrence.rescheduled_from_id
        self.session.flush()

    def timeline(self, team_id: UUID, start: date, end: date) -> list[TimelineEntry]:
        """Every occurrence of a team's goals whose days overlap `start`-`end`, in ONE query.

        An occurrence's days run from `available_from` to `scheduled_date`; a one-off
        goal's single occurrence can span weeks (NFR-08: one query for the timeline).
        """
        rows = self.session.execute(
            select(
                OccurrenceRow,
                GoalRow.owner_id,
                GoalRow.title,
                GoalRow.category,
                GoalRow.visibility,
                GoalRow.frequency,
            )
            .join(GoalRow, GoalRow.id == OccurrenceRow.goal_id)
            .where(
                GoalRow.team_id == team_id,
                GoalRow.deleted_at.is_(None),
                OccurrenceRow.scheduled_date >= start,
                OccurrenceRow.available_from <= end,
                OccurrenceRow.status != OccurrenceStatus.CANCELLED.value,
            )
            # Not by title: the API orders for each viewer, without private titles (FR-09).
            .order_by(
                OccurrenceRow.scheduled_date, OccurrenceRow.participant_id, OccurrenceRow.goal_id
            )
        )
        return [
            TimelineEntry(
                occurrence=_occurrence(occ),
                goal_id=occ.goal_id,
                owner_id=owner_id,
                title=title,
                category=category,
                visibility=Visibility(visibility),
                frequency=Frequency(frequency),
            )
            for occ, owner_id, title, category, visibility, frequency in rows
        ]


# ---------------------------------------------------------------------- completions
def _completion(row: CompletionRow) -> Completion:
    return Completion(
        occurrence_id=row.occurrence_id,
        completer_id=row.completer_id,
        level=ProofLevel(row.proof_level),
        proofs=tuple(
            Proof(
                kind=ProofKind(p.kind),
                note_text=p.note_text,
                file_key=p.file_key,
                captured_in_app=p.captured_in_app,
                captured_at=p.captured_at,
                latitude=None if p.latitude is None else float(p.latitude),
                longitude=None if p.longitude is None else float(p.longitude),
            )
            for p in row.proofs
        ),
        completed_at=row.completed_at,
        received_at=row.received_at,
        client_request_id=row.client_request_id,
        id=row.id,
    )


class SqlCompletionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _by_request(self, client_request_id: UUID) -> CompletionRow | None:
        return self.session.scalar(
            select(CompletionRow)
            .where(CompletionRow.client_request_id == client_request_id)
            .options(selectinload(CompletionRow.proofs))
        )

    def get_by_request(self, client_request_id: UUID) -> Completion | None:
        row = self._by_request(client_request_id)
        return None if row is None else _completion(row)

    def add_once(self, completion: Completion) -> tuple[Completion, bool]:
        """Store a completion unless its clientRequestId is already stored (IT-02, NFR-05).

        Returns (stored completion, True if it was new). The UNIQUE constraint decides,
        not a "look first, then insert" check, so two copies of the same offline action
        arriving at the same moment still produce one record. The insert runs in a
        SAVEPOINT, so a duplicate does not spoil the rest of the request's transaction.
        """
        row = CompletionRow(
            id=completion.id,
            occurrence_id=completion.occurrence_id,
            completer_id=completion.completer_id,
            proof_level=completion.level.value,
            completed_at=completion.completed_at,
            received_at=completion.received_at,
            client_request_id=completion.client_request_id,
            proofs=[
                ProofRow(
                    position=index,
                    kind=p.kind.value,
                    note_text=p.note_text,
                    file_key=p.file_key,
                    captured_in_app=p.captured_in_app,
                    captured_at=p.captured_at,
                    latitude=p.latitude,
                    longitude=p.longitude,
                )
                for index, p in enumerate(completion.proofs)
            ],
        )
        try:
            with self.session.begin_nested():
                self.session.add(row)
        except IntegrityError:
            existing = self._by_request(completion.client_request_id)
            if existing is None:  # a different constraint failed: not a repeat
                raise
            return _completion(existing), False
        return completion, True

    def for_occurrences(self, occurrence_ids: Sequence[UUID]) -> dict[UUID, Completion]:
        if not occurrence_ids:
            return {}
        rows = self.session.scalars(
            select(CompletionRow)
            .where(CompletionRow.occurrence_id.in_(occurrence_ids))
            .options(selectinload(CompletionRow.proofs))
        )
        return {row.occurrence_id: _completion(row) for row in rows}

    def add_vouch(self, completion_id: UUID, user_id: UUID) -> bool:
        """True if stored; False if this teammate had already vouched (composite PK)."""
        if self.session.get(VouchRow, (completion_id, user_id)) is not None:
            return False
        self.session.add(VouchRow(completion_id=completion_id, user_id=user_id))
        self.session.flush()
        return True


# ---------------------------------------------------------------------- encouragement
def _encouragement(row: EncouragementRow) -> StoredEncouragement:
    return StoredEncouragement(
        id=row.id,
        occurrence_id=row.occurrence_id,
        author_id=row.author_id,
        kind=row.kind,
        text=row.text or "",
        created_at=row.created_at,
    )


class SqlEncouragementRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(
        self,
        occurrence_id: UUID,
        author_id: UUID,
        kind: str,
        text: str,
        created_at: datetime | None = None,
    ) -> StoredEncouragement:
        """Store a reaction (`text` is the emoji) or a message; return it as stored."""
        row = EncouragementRow(
            occurrence_id=occurrence_id, author_id=author_id, kind=kind, text=text
        )
        if created_at is not None:
            row.created_at = as_utc(created_at)
        self.session.add(row)
        self.session.flush()
        return _encouragement(row)

    def for_occurrence(self, occurrence_id: UUID) -> list[StoredEncouragement]:
        rows = self.session.scalars(
            select(EncouragementRow)
            .where(EncouragementRow.occurrence_id == occurrence_id)
            .order_by(EncouragementRow.created_at, EncouragementRow.id)
        )
        return [_encouragement(row) for row in rows]
