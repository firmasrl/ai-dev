"""Clock port (Stage 1 Figure 6): where the business rules get "now" from.

Services ask a Clock instead of calling datetime.now(), so tests can use a fixed
time and check the midnight, 72-hour and quiet-hour rules to the second.
"""

from datetime import datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """The current moment as an aware datetime in UTC."""
        ...
