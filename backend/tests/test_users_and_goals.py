"""Account fields (FR-01) and the Goal object (FR-02): equivalence classes and boundaries."""

from datetime import date
from uuid import uuid4

import pytest

from app.domain.errors import RuleViolation
from app.domain.goals import CATEGORY_MAX_LENGTH, Goal, GoalPlan
from app.domain.recurrence import RecurrenceRule
from app.domain.users import (
    DISPLAY_NAME_MAX_LENGTH,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    User,
    check_password,
    clean_display_name,
    normalise_email,
)


# ---------------------------------------------------------------------- users
def test_email_is_trimmed_and_lower_cased() -> None:
    assert normalise_email("  Alex.Rivers@Example.COM ") == "alex.rivers@example.com"


@pytest.mark.parametrize(
    "email",
    ["", "alex", "alex@", "@example.com", "alex@example", "al ex@example.com", "a@b@c.com"],
)
def test_invalid_emails_are_refused(email: str) -> None:
    with pytest.raises(RuleViolation):
        normalise_email(email)


def test_email_length_boundary() -> None:
    domain = "@example.com"
    longest = "a" * (254 - len(domain)) + domain
    assert normalise_email(longest) == longest
    with pytest.raises(RuleViolation):
        normalise_email("a" + longest)


def test_display_name_spaces_are_collapsed() -> None:
    assert clean_display_name("  Alex   Rivers ") == "Alex Rivers"


@pytest.mark.parametrize(
    ("name", "valid"),
    [
        ("", False),
        ("   ", False),
        ("A", True),
        ("A" * DISPLAY_NAME_MAX_LENGTH, True),
        ("A" * (DISPLAY_NAME_MAX_LENGTH + 1), False),
    ],
)
def test_display_name_boundaries(name: str, valid: bool) -> None:
    if valid:
        assert clean_display_name(name) == name
    else:
        with pytest.raises(RuleViolation):
            clean_display_name(name)


@pytest.mark.parametrize(
    ("length", "valid"),
    [
        (PASSWORD_MIN_LENGTH - 1, False),
        (PASSWORD_MIN_LENGTH, True),
        (PASSWORD_MAX_LENGTH, True),
        (PASSWORD_MAX_LENGTH + 1, False),
    ],
)
def test_password_length_boundaries(length: int, valid: bool) -> None:
    if valid:
        check_password("x" * length)
    else:
        with pytest.raises(RuleViolation):
            check_password("x" * length)


def test_user_is_normalised_on_creation() -> None:
    user = User(
        email=" Alex@Example.com",
        display_name=" Alex ",
        time_zone="Europe/Kyiv",
        password_hash="$argon2id$fake",
    )
    assert (user.email, user.display_name) == ("alex@example.com", "Alex")


def test_user_with_unknown_time_zone_is_refused() -> None:
    with pytest.raises(RuleViolation):
        User(email="a@b.co", display_name="A", time_zone="Kyiv", password_hash="h")


# ---------------------------------------------------------------------- goal
PLAN = GoalPlan("Run 5 km", date(2026, 12, 7), date(2026, 12, 13), RecurrenceRule.daily())


def test_goal_owner_must_take_part() -> None:
    with pytest.raises(RuleViolation):
        Goal(team_id=uuid4(), owner_id=uuid4(), plan=PLAN, participant_ids=(uuid4(),))


def test_goal_participants_are_not_repeated() -> None:
    owner, other = uuid4(), uuid4()
    goal = Goal(team_id=uuid4(), owner_id=owner, plan=PLAN, participant_ids=(owner, other, owner))
    assert goal.participant_ids == (owner, other)
    assert len(goal.plan_occurrences()) == 2 * 7  # one per participant per day


@pytest.mark.parametrize(
    ("category", "stored"),
    [
        (None, None),
        ("   ", None),
        (" Sport ", "Sport"),
        ("c" * CATEGORY_MAX_LENGTH, "c" * CATEGORY_MAX_LENGTH),
    ],
)
def test_goal_category_is_cleaned(category: str | None, stored: str | None) -> None:
    owner = uuid4()
    goal = Goal(uuid4(), owner, PLAN, (owner,), category=category)
    assert goal.category == stored


def test_goal_category_length_limit() -> None:
    owner = uuid4()
    with pytest.raises(RuleViolation):
        Goal(uuid4(), owner, PLAN, (owner,), category="c" * (CATEGORY_MAX_LENGTH + 1))
