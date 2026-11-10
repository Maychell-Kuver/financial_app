from ui.viewmodels import card_management, card_validation

"""Isolation guard for the card viewmodels (Requirements 8.9, 9.5).

Reuses the AST scan from ``tests/ui/test_viewmodel_isolation.py`` (imported,
never edited). ``card_management.py`` and ``card_validation.py`` must not
import Qt, ``db.models`` nor ``sqlalchemy.exc`` and must not call ``.query(``;
the only sqlalchemy names allowed are ``sqlalchemy.orm.Session``/``sessionmaker``.

The existing scan allows ``sqlalchemy.exc``; for the card viewmodels it is
banned too (Requirement 9.5, direct-import interpretation), so this module adds
``_sqlalchemy_exc_imports`` on top of the shared helpers.

Requirement 8.9 guard (behavior unchanged) is verified by git, NOT by pytest.
Run at every checkpoint and in task 11.3::

    git diff --exit-code -- packages/ui/src/ui/windows/expense_dialog.py
        packages/ui/src/ui/windows/_expense_dialog_build.py
        packages/ui/src/ui/viewmodels/expense_form.py

(one line; ``compute_visibility`` lives in ``expense_form.py``, so it is
covered). Exit code 0 means the files are unchanged.
"""

import ast
import pathlib

from tests.ui.test_viewmodel_isolation import (
    _db_models_imports,
    _iter_py_files,
    _orm_query_imports,
    _parse,
    _qt_imports,
    _query_calls,
)

_VIEWMODELS_DIR = (
    pathlib.Path(__file__).parent.parent.parent
    / "packages"
    / "ui"
    / "src"
    / "ui"
    / "viewmodels"
)
_CARD_MODULES = (
    _VIEWMODELS_DIR / "card_management.py",
    _VIEWMODELS_DIR / "card_validation.py",
)

# Documented constant for the Req 8.9 git guard (see module docstring).
EXPENSE_FLOW_GUARD_PATHS = (
    "packages/ui/src/ui/windows/expense_dialog.py",
    "packages/ui/src/ui/windows/_expense_dialog_build.py",
    "packages/ui/src/ui/viewmodels/expense_form.py",
)
EXPENSE_FLOW_GUARD_COMMAND = (
    "git diff --exit-code -- " + " ".join(EXPENSE_FLOW_GUARD_PATHS)
)


def _sqlalchemy_exc_imports(tree: ast.AST) -> list[str]:
    """Return any ``sqlalchemy.exc`` import (banned for card viewmodels)."""
    offenders: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            offenders.extend(
                a.name for a in node.names if a.name.startswith("sqlalchemy.exc")
            )
        elif isinstance(node, ast.ImportFrom):
            if node.module and node.module.startswith("sqlalchemy.exc"):
                offenders.append(node.module)
    return offenders


def test_card_modules_exist_and_are_scanned() -> None:
    """The scan covers the two real card modules (not a vacuous empty list)."""
    assert len(_iter_py_files(*_CARD_MODULES)) == 2
    assert card_management.__file__ == str(_CARD_MODULES[0])
    assert card_validation.__file__ == str(_CARD_MODULES[1])


def test_card_viewmodels_have_no_qt_imports() -> None:
    offending: list[str] = []
    for py_file in _iter_py_files(*_CARD_MODULES):
        _, tree = _parse(py_file)
        offending.extend(f"{py_file}: Qt '{n}'" for n in _qt_imports(tree))
    assert not offending, "\n".join(offending)


def test_card_viewmodels_do_not_import_db_models() -> None:
    offending: list[str] = []
    for py_file in _iter_py_files(*_CARD_MODULES):
        _, tree = _parse(py_file)
        offending.extend(f"{py_file}: '{n}'" for n in _db_models_imports(tree))
    assert not offending, "\n".join(offending)


def test_card_viewmodels_do_not_import_sqlalchemy_exc() -> None:
    offending: list[str] = []
    for py_file in _iter_py_files(*_CARD_MODULES):
        _, tree = _parse(py_file)
        offending.extend(
            f"{py_file}: '{n}'" for n in _sqlalchemy_exc_imports(tree)
        )
    assert not offending, "\n".join(offending)


def test_card_viewmodels_use_only_orm_session_types_and_no_query() -> None:
    offending: list[str] = []
    for py_file in _iter_py_files(*_CARD_MODULES):
        source, tree = _parse(py_file)
        offending.extend(
            f"{py_file}: banned import '{n}'" for n in _orm_query_imports(tree)
        )
        if _query_calls(source):
            offending.append(f"{py_file}: uses '.query('")
    assert not offending, "\n".join(offending)


def test_exc_detector_flags_exc_imports_and_clears_orm() -> None:
    """Guard the guard: the exc detector can actually fail."""
    assert _sqlalchemy_exc_imports(
        ast.parse("from sqlalchemy.exc import SQLAlchemyError")
    ) == ["sqlalchemy.exc"]
    assert _sqlalchemy_exc_imports(
        ast.parse("from sqlalchemy.orm import Session")
    ) == []


def test_expense_flow_guard_paths_exist() -> None:
    """The files named in the Req 8.9 git guard are real paths."""
    root = pathlib.Path(__file__).parent.parent.parent
    missing = [p for p in EXPENSE_FLOW_GUARD_PATHS if not (root / p).is_file()]
    assert not missing, f"guard paths not found: {missing}"
