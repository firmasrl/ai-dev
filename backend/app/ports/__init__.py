"""Ports: the interfaces the business rules need from the outside world.

Written as `typing.Protocol` classes (for example Clock, the repositories,
FileStore, PushGateway and PasswordHasher from the Stage 1 design). The
domain depends on these; the adapters implement them. The same import rule as
`app.domain` applies: no web framework, no ORM, no adapters.
"""
