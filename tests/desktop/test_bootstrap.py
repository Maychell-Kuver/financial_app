"""Tests for the database bootstrap orchestration (desktop.bootstrap).

bootstrap_database wires together three db-package collaborators in a precise
order:
    1. check whether the database file already exists (BEFORE migrating, since
       migrating creates the file);
    2. run migrations to head;
    3. seed the baseline data only when the database was freshly created.

All collaborators are injected or patched with named fakes so the orchestration
can be asserted without touching a real database or filesystem.
"""

import pytest

from desktop import bootstrap as bootstrap_module
from desktop.bootstrap import bootstrap_database


class _RecordingSession:
    """A fake Session that records whether it was committed and closed."""

    def __init__(self) -> None:
        self.committed = False
        self.closed = False

    def commit(self) -> None:
        self.committed = True

    def close(self) -> None:
        self.closed = True


class _BootstrapSpy:
    """Captures the order of bootstrap collaborator calls for assertions."""

    def __init__(self, *, db_already_exists: bool) -> None:
        self.calls: list[str] = []
        self._db_already_exists = db_already_exists
        self.session = _RecordingSession()

    def database_exists(self) -> bool:
        self.calls.append("database_exists")
        return self._db_already_exists

    def run_migrations(self) -> None:
        self.calls.append("run_migrations")

    def open_session(self):
        self.calls.append("open_session")
        return self.session

    def seed(self, session) -> None:
        assert session is self.session
        self.calls.append("seed")


@pytest.fixture
def spy_fresh_db(monkeypatch: pytest.MonkeyPatch) -> _BootstrapSpy:
    return _install_spy(monkeypatch, db_already_exists=False)


@pytest.fixture
def spy_existing_db(monkeypatch: pytest.MonkeyPatch) -> _BootstrapSpy:
    return _install_spy(monkeypatch, db_already_exists=True)


def _install_spy(
    monkeypatch: pytest.MonkeyPatch, *, db_already_exists: bool
) -> _BootstrapSpy:
    spy = _BootstrapSpy(db_already_exists=db_already_exists)
    monkeypatch.setattr(bootstrap_module, "database_exists", spy.database_exists)
    monkeypatch.setattr(bootstrap_module, "run_migrations", spy.run_migrations)
    monkeypatch.setattr(bootstrap_module, "_open_session", spy.open_session)
    monkeypatch.setattr(bootstrap_module, "seed_initial_data", spy.seed)
    return spy


def test_fresh_database_migrates_then_seeds(spy_fresh_db: _BootstrapSpy) -> None:
    bootstrap_database()

    assert spy_fresh_db.calls == [
        "database_exists",
        "run_migrations",
        "open_session",
        "seed",
    ]


def test_existence_is_checked_before_migrating(spy_fresh_db: _BootstrapSpy) -> None:
    """Migrations create the file, so existence must be read first."""
    bootstrap_database()

    assert spy_fresh_db.calls.index("database_exists") < spy_fresh_db.calls.index(
        "run_migrations"
    )


def test_existing_database_migrates_but_does_not_seed(
    spy_existing_db: _BootstrapSpy,
) -> None:
    bootstrap_database()

    assert spy_existing_db.calls == ["database_exists", "run_migrations"]
    assert "seed" not in spy_existing_db.calls


def test_seed_session_is_committed_and_closed(spy_fresh_db: _BootstrapSpy) -> None:
    bootstrap_database()

    assert spy_fresh_db.session.committed is True
    assert spy_fresh_db.session.closed is True


def test_session_is_closed_even_if_seed_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spy = _BootstrapSpy(db_already_exists=False)
    monkeypatch.setattr(bootstrap_module, "database_exists", spy.database_exists)
    monkeypatch.setattr(bootstrap_module, "run_migrations", spy.run_migrations)
    monkeypatch.setattr(bootstrap_module, "_open_session", spy.open_session)

    def _boom(_session) -> None:
        raise RuntimeError("seed failed")

    monkeypatch.setattr(bootstrap_module, "seed_initial_data", _boom)

    with pytest.raises(RuntimeError, match="seed failed"):
        bootstrap_database()

    assert spy.session.committed is False
    assert spy.session.closed is True
