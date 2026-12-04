"""Database test fixtures — a migrated SQLite database per test.

Each test gets a fresh temp-file SQLite database already upgraded to head
(via the real Alembic bootstrap, so the migration itself is exercised) and
`PRAGMA foreign_keys = ON` enforced on every connection.

A temp file is used instead of `:memory:` because Alembic opens its own
connection; an in-memory database would not be shared between the migration run
and the test session. The file is removed on teardown.

The fixtures (`db_url`, `migrated_engine`, `session_factory`, `session`) now
live in `tests/conftest.py`, shared with tests/ui and tests/desktop: the schema
is migrated once per session into a template and copied for each test.
"""
