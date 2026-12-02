"""Domain layer: the business rules, in plain Python.

Build step 2 puts the business core here: GoalOccurrence states,
RecurrenceRule, ProofPolicy strategies, notification rules (quiet hours,
daily limit) and invite rules.

Rule: nothing in this package may import FastAPI, Starlette, SQLAlchemy,
Alembic or a database driver, and it may not import `app.api` or
`app.adapters`. Outside things (time, storage, push) are reached only through
the interfaces in `app.ports`. `tests/test_layering.py` checks this.
"""
