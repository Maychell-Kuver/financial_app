"""Category management viewmodel (no Qt, no direct SQLAlchemy usage).

Lists, creates, renames, deactivates and reactivates categories. There is NO
delete operation on purpose: categories referenced by expenses are only ever
deactivated. The built-in "Devem" is refused for rename/deactivate.
``_execute`` is the ONLY place that catches exceptions and maps them to pt-BR
results.
"""

import json
import logging
from collections.abc import Callable

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    BuiltinCategoryError,
    CategoryRepository,
    DuplicateCategoryNameError,
    RecordNotFoundError,
)
from ui.dto import CategoryOperationResult, CategoryRow
from ui.unit_of_work import unit_of_work
from ui.viewmodels.category_validation import validate_category_name

logger = logging.getLogger(__name__)

LOAD_FAILURE_MESSAGE: str = "Não foi possível carregar as categorias."
BUILTIN_MESSAGE: str = (
    "A categoria 'Devem' é padrão do sistema e não pode ser alterada."
)
_SAVE_FAILURE_MESSAGE: str = "Não foi possível salvar a categoria. Nada foi alterado."
_STATUS_FAILURE_MESSAGE: str = (
    "Não foi possível alterar o status da categoria. Nada foi alterado."
)


class CategoryLoadError(Exception):
    """Raised by list_rows/get_name when reading fails; the message is pt-BR.

    Example:
        >>> str(CategoryLoadError(LOAD_FAILURE_MESSAGE))
        'Não foi possível carregar as categorias.'
    """


class _InvalidCategoryNameError(Exception):
    """Private: the name failed validation inside the unit of work."""


def _not_found_message(category_id: int) -> str:
    return f"Categoria não encontrada (id {category_id})."


def _log_failure(operation: str, exc: Exception) -> None:
    logger.error(
        json.dumps(
            {
                "event": "category_operation_failed",
                "operation": operation,
                "error": type(exc).__name__,
            }
        )
    )


def _checked_name(session: Session, name: str, editing_id: int | None) -> str:
    """Return the trimmed name or raise with the pt-BR validation message."""
    records = CategoryRepository(session).list_records()
    existing = [(r.id, r.name) for r in records]
    clean, error = validate_category_name(name, existing, editing_id)
    if error is not None:
        raise _InvalidCategoryNameError(error)
    return clean


class CategoryManagementViewModel:
    """Use cases for the categories screen.

    Example:
        >>> vm = CategoryManagementViewModel(session_factory)
        >>> vm.create("Pets").ok
        True
    """

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def list_rows(self) -> list[CategoryRow]:
        """All categories (active or not) as display rows, ordered by name.

        Raises:
            CategoryLoadError: "Não foi possível carregar as categorias."
        """
        try:
            with unit_of_work(self._session_factory) as session:
                records = CategoryRepository(session).list_records()
        except Exception as exc:
            _log_failure("list", exc)
            raise CategoryLoadError(LOAD_FAILURE_MESSAGE) from exc
        return [
            CategoryRow(
                r.id, r.name, "Ativa" if r.active else "Inativa", r.active, r.is_builtin
            )
            for r in records
        ]

    def get_name(self, category_id: int) -> str:
        """Stored name of one category, to prefill the edit dialog.

        Raises:
            CategoryLoadError: unknown id (message names it) or read failure.
        """
        try:
            with unit_of_work(self._session_factory) as session:
                record = CategoryRepository(session).get(category_id)
        except Exception as exc:
            _log_failure("get_name", exc)
            raise CategoryLoadError(LOAD_FAILURE_MESSAGE) from exc
        if record is None:
            raise CategoryLoadError(_not_found_message(category_id))
        return record.name

    def create(self, name: str) -> CategoryOperationResult:
        """Validate, then insert an active category without debtor.

        Example:
            >>> vm.create("Pets").ok
            True
        """
        return self._execute(
            lambda session: self._create_in(session, name),
            "create",
            _SAVE_FAILURE_MESSAGE,
        )

    def rename(self, category_id: int, name: str) -> CategoryOperationResult:
        """Validate, then rename; the built-in is refused.

        Example:
            >>> vm.rename(3, "Animais").ok
            True
        """
        return self._execute(
            lambda session: self._rename_in(session, category_id, name),
            "rename",
            _SAVE_FAILURE_MESSAGE,
        )

    def deactivate(self, category_id: int) -> CategoryOperationResult:
        """Hide the category from new expenses; the built-in is refused."""
        return self._execute(
            lambda session: self._set_active_in(session, category_id, False),
            "deactivate",
            _STATUS_FAILURE_MESSAGE,
        )

    def reactivate(self, category_id: int) -> CategoryOperationResult:
        """Offer the category again for new expenses."""
        return self._execute(
            lambda session: self._set_active_in(session, category_id, True),
            "reactivate",
            _STATUS_FAILURE_MESSAGE,
        )

    def _execute(
        self,
        operation: Callable[[Session], int],
        operation_name: str,
        failure_message: str,
    ) -> CategoryOperationResult:
        """Run ``operation`` in a unit of work (rollback on error); only catcher."""
        try:
            with unit_of_work(self._session_factory) as session:
                category_id = operation(session)
        except _InvalidCategoryNameError as exc:
            return CategoryOperationResult(False, message=str(exc))
        except DuplicateCategoryNameError as exc:
            message = f"Já existe uma categoria chamada '{exc.name}'."
            return CategoryOperationResult(False, message=message)
        except BuiltinCategoryError:
            return CategoryOperationResult(False, message=BUILTIN_MESSAGE)
        except RecordNotFoundError as exc:
            message = _not_found_message(exc.identifier)
            return CategoryOperationResult(False, message=message)
        except Exception as exc:
            _log_failure(operation_name, exc)
            return CategoryOperationResult(False, message=failure_message)
        return CategoryOperationResult(True, category_id=category_id)

    @staticmethod
    def _create_in(session: Session, name: str) -> int:
        clean = _checked_name(session, name, None)
        return CategoryRepository(session).create(clean)

    @staticmethod
    def _rename_in(session: Session, category_id: int, name: str) -> int:
        clean = _checked_name(session, name, category_id)
        CategoryRepository(session).rename(category_id, clean)
        return category_id

    @staticmethod
    def _set_active_in(session: Session, category_id: int, active: bool) -> int:
        CategoryRepository(session).set_active(category_id, active)
        return category_id
