"""Adapters: concrete implementations of the ports.

For example the SQLAlchemy repositories, LocalFileStore, the Argon2id
PasswordHasher and the outbox-based notification sender. Adapters may import
frameworks and libraries; the domain never imports adapters.
"""
