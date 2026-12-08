"""Errors raised when a business rule refuses an action.

The domain does not know about HTTP. The API layer (build step 4) turns each kind
into a status code, as the Stage 1 sequence diagrams (Figures 7-10) specify:

    RuleViolation -> 422    NotAllowed -> 403    Gone -> 410    Conflict -> 409

Each message is written for the person using the app.
"""

from datetime import date


class DomainError(Exception):
    """Base class for every business-rule refusal."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class RuleViolation(DomainError):
    """The request breaks a business rule (API: 422)."""


class NotAllowed(DomainError):
    """This user may not do this (API: 403)."""


class Gone(DomainError):
    """The thing asked for can no longer be used, e.g. an expired invite (API: 410)."""


class Conflict(DomainError):
    """The request clashes with the current state, e.g. a full team (API: 409)."""


class InvalidTransition(RuleViolation):
    """A GoalOccurrence was asked to change state in a way Figure 11 does not allow."""


class DeadlinePassed(RuleViolation):
    """The occurrence's day has ended, so it can no longer be completed (complete-goal E3)."""


class InvalidRescheduleDate(RuleViolation):
    """The comeback date is in the past; `next_valid_date` is offered instead (Figure 18)."""

    def __init__(self, message: str, next_valid_date: date) -> None:
        super().__init__(message)
        self.next_valid_date = next_valid_date
