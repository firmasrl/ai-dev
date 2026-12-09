"""Accounts (FR-01): what a valid email, display name and password look like.

Password *hashing* is not here: it is the PasswordHasher port (Argon2id adapter, NFR-04).
"""

import re
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from app.domain.errors import RuleViolation
from app.domain.localtime import zone

EMAIL_MAX_LENGTH = 254  # users.email varchar(254)
# DECISION (build step 4): Stage 1 sets neither limit, so the API contract wins, because the
# screens were built against it: names of 1-40 characters, passwords of 10-128. The
# database allows names of up to 50 characters, a looser outer limit that does no harm.
DISPLAY_NAME_MAX_LENGTH = 40
# No composition rules ("one capital, one digit"), following the OWASP password guidance.
PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 128

# Deliberately simple: something@something.something, no spaces. Real proof of the
# address would be an email check, which is left for Stage 3.
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def normalise_email(email: str) -> str:
    cleaned = email.strip().lower()
    if len(cleaned) > EMAIL_MAX_LENGTH or not _EMAIL.fullmatch(cleaned):
        raise RuleViolation("Enter a valid email address.")
    return cleaned


def clean_display_name(name: str) -> str:
    cleaned = " ".join(name.split())
    if not cleaned:
        raise RuleViolation("Enter the name your team will see.")
    if len(cleaned) > DISPLAY_NAME_MAX_LENGTH:
        raise RuleViolation(f"A name can have at most {DISPLAY_NAME_MAX_LENGTH} characters.")
    return cleaned


def check_password(password: str) -> None:
    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        raise RuleViolation(
            f"A password has {PASSWORD_MIN_LENGTH} to {PASSWORD_MAX_LENGTH} characters."
        )


@dataclass(slots=True)
class User:
    email: str
    display_name: str
    time_zone: str
    password_hash: str
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        self.email = normalise_email(self.email)
        self.display_name = clean_display_name(self.display_name)
        zone(self.time_zone)  # RuleViolation for an unknown zone
