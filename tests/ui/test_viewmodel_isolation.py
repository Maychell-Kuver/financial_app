"""Isolation guard for the non-view ui layer (viewmodels + Qt-free modules).

Mirrors the ``test_no_forbidden_imports`` guard in ``tests/core/test_domain.py``
but adapts the rules to the MVVM boundaries of the ui package. The non-view ui
layer must stay free of Qt and must not reach into persistence internals:

- Requirement 2.1: no module under ``ui/viewmodels/`` nor ``ui/formatting.py``,
  ``ui/dto.py``, ``ui/unit_of_work.py`` may import PySide6 or PyQt — Qt belongs
  only to ``ui/widgets`` and ``ui/windows``.
- Requirement 2.2: viewmodels reach persistence only through ``db.repositories``;
  they must not import ``db.models`` nor issue direct SQLAlchemy ORM queries.
- Requirement 2.5: the layer is testable in isolation — this guard is that net.

The ORM rule has a deliberate nuance. The viewmodels and ``ui/unit_of_work.py``
legitimately take a ``Session`` / ``sessionmaker`` by injection and annotate it,
so ``from sqlalchemy.orm import Session, sessionmaker`` is ALLOWED as a
type-only import. Catching a persistence failure is also not querying, so the
exception types under ``sqlalchemy.exc`` (e.g. ``SQLAlchemyError``, used by
``expense_form.save`` to turn a DB failure into a readable result) are ALLOWED
too. What is banned is using SQLAlchemy to *query*: a bare ``import sqlalchemy``,
``from sqlalchemy import select`` (or other query/statement constructs), or a
``.query(`` call. The checks below use ``ast`` so they can tell an allowed import
from a banned query import instead of relying on a blunt substring match.
"""

import ast
import pathlib

# ---------------------------------------------------------------------------
# Paths — the non-view ui layer under test
# ---------------------------------------------------------------------------

_UI_SRC = (
    pathlib.Path(__file__).parent.parent.parent
    / "packages"
    / "ui"
    / "src"
    / "ui"
)
_VIEWMODELS_DIR = _UI_SRC / "viewmodels"
_QT_FREE_MODULES = (
    _UI_SRC / "formatting.py",
    _UI_SRC / "dto.py",
    _UI_SRC / "unit_of_work.py",
)

# Qt libraries that must not appear anywhere in the non-view layer (Req 2.1).
_FORBIDDEN_QT = ("PySide6", "PyQt5", "PyQt6", "PyQt")

# sqlalchemy.orm names allowed as injected type hints in the non-view layer.
_ALLOWED_ORM_NAMES = frozenset({"Session", "sessionmaker"})

# sqlalchemy submodules allowed wholesale: orm (type hints, filtered by name
# below) and exc (exception types caught when persistence fails — not querying).
_EXC_MODULE = "sqlalchemy.exc"


# ---------------------------------------------------------------------------
# Detection helpers (AST-based, so allowed type imports are not false-flagged)
# ---------------------------------------------------------------------------


def _iter_py_files(*roots: pathlib.Path) -> list[pathlib.Path]:
    """Return every .py file under the given files/dirs (files pass through)."""
    files: list[pathlib.Path] = []
    for root in roots:
        if root.is_dir():
            files.extend(sorted(root.rglob("*.py")))
        elif root.is_file():
            files.append(root)
    return files


def _qt_imports(tree: ast.AST) -> list[str]:
    """Return the Qt module names imported by the parsed module, if any.

    Matches a module whose top-level package is one of the forbidden Qt
    libraries, covering both ``import PySide6.QtWidgets`` and
    ``from PySide6.QtWidgets import QWidget`` forms (Requirement 2.1).
    """
    offenders: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            offenders.extend(
                alias.name for alias in node.names if _is_qt_module(alias.name)
            )
        elif isinstance(node, ast.ImportFrom):
            if node.module is not None and _is_qt_module(node.module):
                offenders.append(node.module)
    return offenders


def _is_qt_module(module: str) -> bool:
    """Tell whether a dotted module path belongs to a forbidden Qt library."""
    head = module.split(".", 1)[0]
    return head in _FORBIDDEN_QT


def _db_models_imports(tree: ast.AST) -> list[str]:
    """Return any ``db.models`` imports found in the parsed module (Req 2.2).

    Catches ``import db.models`` and ``from db.models import X`` so viewmodels
    are forced through ``db.repositories`` instead of touching the ORM models.
    """
    offenders: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            offenders.extend(
                alias.name for alias in node.names if _is_db_models(alias.name)
            )
        elif isinstance(node, ast.ImportFrom):
            if node.module is not None and _is_db_models(node.module):
                offenders.append(node.module)
    return offenders


def _is_db_models(module: str) -> bool:
    """Tell whether a dotted module path is ``db.models`` or a submodule of it."""
    return module == "db.models" or module.startswith("db.models.")


def _orm_query_imports(tree: ast.AST) -> list[str]:
    """Return banned SQLAlchemy query imports, allowing the type-only ones.

    The viewmodels receive a ``Session``/``sessionmaker`` by injection and only
    annotate it, so ``from sqlalchemy.orm import Session, sessionmaker`` is
    allowed, and catching ``sqlalchemy.exc`` exceptions is allowed. Everything
    else from sqlalchemy — a bare ``import sqlalchemy``, a ``from sqlalchemy
    import select``, or any other orm name — signals direct query construction
    and is banned (Requirement 2.2).
    """
    offenders: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            offenders.extend(
                alias.name
                for alias in node.names
                if _is_sqlalchemy(alias.name)
            )
        elif isinstance(node, ast.ImportFrom):
            offenders.extend(_banned_from_sqlalchemy(node))
    return offenders


def _is_sqlalchemy(module: str) -> bool:
    """Tell whether a dotted module path is sqlalchemy or a submodule of it."""
    return module == "sqlalchemy" or module.startswith("sqlalchemy.")


def _banned_from_sqlalchemy(node: ast.ImportFrom) -> list[str]:
    """Return the banned names a ``from sqlalchemy... import ...`` brings in.

    ``from sqlalchemy.orm import Session, sessionmaker`` passes; any other name
    (or any import from a different sqlalchemy submodule) is reported with its
    module so the failure message points at the offender.
    """
    if node.module is None or not _is_sqlalchemy(node.module):
        return []
    if node.module == _EXC_MODULE:
        return []
    if node.module == "sqlalchemy.orm":
        return [
            f"sqlalchemy.orm.{alias.name}"
            for alias in node.names
            if alias.name not in _ALLOWED_ORM_NAMES
        ]
    return [f"{node.module}.{alias.name}" for alias in node.names]


def _query_calls(source: str) -> bool:
    """Tell whether the source performs a direct ``.query(`` ORM call (Req 2.2)."""
    return ".query(" in source


def _parse(py_file: pathlib.Path) -> tuple[str, ast.AST]:
    """Read and parse a .py file into its source text and AST."""
    source = py_file.read_text(encoding="utf-8")
    return source, ast.parse(source, filename=str(py_file))


# ---------------------------------------------------------------------------
# Guard tests over the real ui layer
# ---------------------------------------------------------------------------


def test_non_view_layer_has_no_qt_imports() -> None:
    """No viewmodel nor Qt-free ui module imports PySide6/PyQt (Requirement 2.1)."""
    offending: list[str] = []
    for py_file in _iter_py_files(_VIEWMODELS_DIR, *_QT_FREE_MODULES):
        _, tree = _parse(py_file)
        offending.extend(f"{py_file}: imports Qt '{name}'" for name in _qt_imports(tree))

    assert not offending, "Qt leaked into the non-view ui layer:\n" + "\n".join(offending)


def test_viewmodels_do_not_import_db_models() -> None:
    """Viewmodels reach persistence only via db.repositories (Requirement 2.2)."""
    offending: list[str] = []
    for py_file in _iter_py_files(_VIEWMODELS_DIR):
        _, tree = _parse(py_file)
        offending.extend(
            f"{py_file}: imports '{name}'" for name in _db_models_imports(tree)
        )

    assert not offending, (
        "A viewmodel imported db.models directly:\n" + "\n".join(offending)
    )


def test_viewmodels_issue_no_direct_orm_queries() -> None:
    """Viewmodels take Session/sessionmaker by injection but never query (Req 2.2).

    Allowed: ``from sqlalchemy.orm import Session, sessionmaker`` as type hints.
    Banned: a bare sqlalchemy import, ``from sqlalchemy import select`` and
    friends, or a ``.query(`` call — all signs of querying inside a viewmodel.
    """
    offending: list[str] = []
    for py_file in _iter_py_files(_VIEWMODELS_DIR):
        source, tree = _parse(py_file)
        offending.extend(
            f"{py_file}: banned ORM import '{name}'"
            for name in _orm_query_imports(tree)
        )
        if _query_calls(source):
            offending.append(f"{py_file}: uses a direct '.query(' ORM call")

    assert not offending, (
        "A viewmodel issued a direct ORM query (persistence belongs to"
        " db.repositories):\n" + "\n".join(offending)
    )


# ---------------------------------------------------------------------------
# Detection-proof tests — guard the guard, so it is never a vacuous always-pass
# ---------------------------------------------------------------------------
#
# These parse crafted in-memory samples and assert each detector flags the
# matching violation and clears the allowed shape. They prove the guards above
# can actually fail, without ever leaving a forbidden import in the ui tree.


def test_qt_detector_flags_a_leak_and_clears_the_clean_case() -> None:
    """_qt_imports flags both import forms and passes a Qt-free module."""
    import_form = ast.parse("import PySide6.QtWidgets")
    from_form = ast.parse("from PyQt6.QtCore import QObject")
    clean = ast.parse("from sqlalchemy.orm import Session")

    assert _qt_imports(import_form) == ["PySide6.QtWidgets"]
    assert _qt_imports(from_form) == ["PyQt6.QtCore"]
    assert _qt_imports(clean) == []


def test_db_models_detector_flags_a_leak_and_clears_repositories() -> None:
    """_db_models_imports flags db.models imports but passes db.repositories."""
    import_form = ast.parse("import db.models")
    from_form = ast.parse("from db.models import ExpenseModel")
    clean = ast.parse("from db.repositories import ExpenseRepository")

    assert _db_models_imports(import_form) == ["db.models"]
    assert _db_models_imports(from_form) == ["db.models"]
    assert _db_models_imports(clean) == []


def test_orm_detector_allows_type_imports_but_flags_queries() -> None:
    """_orm_query_imports passes injected types yet flags querying imports."""
    allowed = ast.parse("from sqlalchemy.orm import Session, sessionmaker")
    allowed_exc = ast.parse("from sqlalchemy.exc import SQLAlchemyError")
    banned_select = ast.parse("from sqlalchemy import select")
    banned_bare = ast.parse("import sqlalchemy")
    banned_orm_extra = ast.parse("from sqlalchemy.orm import Session, aliased")

    assert _orm_query_imports(allowed) == []
    assert _orm_query_imports(allowed_exc) == []
    assert _orm_query_imports(banned_select) == ["sqlalchemy.select"]
    assert _orm_query_imports(banned_bare) == ["sqlalchemy"]
    assert _orm_query_imports(banned_orm_extra) == ["sqlalchemy.orm.aliased"]


def test_query_call_detector_flags_dot_query() -> None:
    """_query_calls flags a ``.query(`` call and passes repository access."""
    assert _query_calls("session.query(ExpenseModel).all()")
    assert not _query_calls("ExpenseRepository(session).list_by_period(y, m)")
