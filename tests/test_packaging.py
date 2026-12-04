"""Packaging checks for the Windows onedir build (PyInstaller).

The frozen app resolves resources differently from dev, so these tests pin the
facts the build relies on: the Alembic files exist where the spec bundles them,
`get_app_dir()` follows the .exe folder, and the build files are in place.
"""

import sys
from pathlib import Path

import pytest

from db import session as db_session
from db.bootstrap import build_alembic_config

REPO_ROOT = Path(__file__).resolve().parent.parent
SPEC_FILE = REPO_ROOT / "financas.spec"
ENTRY_SCRIPT = REPO_ROOT / "packaging" / "entry.py"
SCRIPTS_DIR = REPO_ROOT / "scripts"


def _migrations_dir() -> Path:
    return Path(build_alembic_config().get_main_option("script_location"))


def test_migrations_dir_has_alembic_runtime_files() -> None:
    migrations = _migrations_dir()

    assert (migrations / "env.py").is_file()
    assert (migrations / "script.py.mako").is_file()


def test_migrations_dir_has_revisions() -> None:
    revisions = list((_migrations_dir() / "versions").glob("*.py"))

    assert revisions, f"no revision files in {_migrations_dir() / 'versions'}"


def test_frozen_app_dir_is_the_executable_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exe = tmp_path / "financas" / "financas.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    db_session.get_app_dir.cache_clear()
    try:
        assert db_session.get_app_dir() == exe.parent
    finally:
        db_session.get_app_dir.cache_clear()


def test_spec_file_exists() -> None:
    assert SPEC_FILE.is_file(), f"missing {SPEC_FILE}"


def test_spec_is_onedir_and_windowed() -> None:
    text = SPEC_FILE.read_text(encoding="utf-8")

    assert "COLLECT(" in text, "onedir build needs a COLLECT step"
    assert "console=False" in text, "windowed build must disable the console"
    assert 'name="financas"' in text


def test_spec_bundles_migrations_as_data() -> None:
    text = SPEC_FILE.read_text(encoding="utf-8")

    assert "migrations" in text
    assert '"db/migrations"' in text, "migrations must land in db/migrations"


def test_entry_script_calls_main() -> None:
    text = ENTRY_SCRIPT.read_text(encoding="utf-8")

    assert "from desktop.main import main" in text
    assert "raise SystemExit(main())" in text


@pytest.mark.parametrize("script", ["build_release.ps1", "smoke_exe.ps1"])
def test_release_scripts_exist(script: str) -> None:
    assert (SCRIPTS_DIR / script).is_file(), f"missing scripts/{script}"


@pytest.mark.parametrize("entry", ["build/", "dist/"])
def test_build_output_is_gitignored(entry: str) -> None:
    lines = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()

    assert entry in [line.strip() for line in lines]
