"""Desktop test fixtures — reuse the migrated-database setup from tests/conftest.py.

The seed tests need a real migrated SQLite session so they exercise the actual
repositories and schema constraints. Rather than duplicate the Alembic
bootstrap, they use the shared `session` fixture declared in tests/conftest.py.
"""
