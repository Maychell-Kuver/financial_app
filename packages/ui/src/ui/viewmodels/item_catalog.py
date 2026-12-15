"""Item catalog viewmodel (no Qt): groups, subgroups and products.

Lists, creates, renames, edits, deactivates and reactivates the catalog behind
the "Itens" screen. There is no delete on purpose: old items keep their labels.
``_attempt`` (behind ``_write`` and ``resolve_item_refs``) is the ONLY place
that catches write exceptions and maps them to pt-BR results; reads raise
``CatalogLoadError`` instead.
"""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    DuplicateItemNameError,
    InvalidRecordValueError,
    ItemGroupRecord,
    ItemGroupRepository,
    ItemSubgroupRecord,
    ItemSubgroupRepository,
    ProductRecord,
    ProductRepository,
    RecordNotFoundError,
)
from ui.unit_of_work import unit_of_work
from ui.viewmodels.item_refs import ItemNames, ItemRefs, ItemRefsError, resolve_item_names

logger = logging.getLogger(__name__)

LOAD_FAILURE_MESSAGE: str = "Não foi possível carregar os itens."
_KIND_LABEL: dict[str, str] = {
    "group": "um grupo",
    "subgroup": "um subgrupo",
    "product": "um produto",
}


def _save_failure(noun: str) -> str:
    return f"Não foi possível salvar {noun}. Nada foi alterado."


def _status_failure(noun: str) -> str:
    return f"Não foi possível alterar a situação {noun}. Nada foi alterado."


@dataclass(frozen=True)
class CatalogResult:
    """Outcome of a catalog operation; ``message`` is pt-BR when ``ok`` is False.

    Example:
        >>> CatalogResult(True, record_id=4).ok
        True
    """

    ok: bool
    message: str | None = None
    record_id: int | None = None


@dataclass(frozen=True)
class ItemRefsResult:
    """Outcome of ``resolve_item_refs``: the ids when ``ok``, else a pt-BR message.

    Example:
        >>> ItemRefsResult(True, refs=ItemRefs(7, 1, 3)).refs.product_id
        7
    """

    ok: bool
    message: str | None = None
    refs: ItemRefs | None = None


class CatalogLoadError(Exception):
    """Raised by the list methods when reading fails; the message is pt-BR."""


class _InvalidNameError(Exception):
    """Private: the name failed validation inside the unit of work."""


def _clean_name(name: str) -> str:
    """Return the trimmed name or raise with the pt-BR validation message."""
    clean = name.strip()
    if not clean:
        raise _InvalidNameError(f"Nome obrigatório: {name!r}. Informe um nome não vazio.")
    return clean


def _log_failure(operation: str, exc: Exception) -> None:
    logger.error(
        json.dumps(
            {
                "event": "item_catalog_operation_failed",
                "operation": operation,
                "error": type(exc).__name__,
            }
        )
    )


def _known_failure(exc: Exception) -> str | None:
    """pt-BR text for the failures the user can fix; None for anything else."""
    if isinstance(exc, (_InvalidNameError, ItemRefsError)):
        return str(exc)
    if isinstance(exc, DuplicateItemNameError):
        return f"Já existe {_KIND_LABEL[exc.kind]} chamado '{exc.name}'."
    if isinstance(exc, RecordNotFoundError):
        return f"Registro não encontrado: {exc.entity} (id {exc.identifier})."
    if isinstance(exc, InvalidRecordValueError):
        return f"Valor inválido para {exc.field}: {exc.value!r}. Esperado: {exc.expected}."
    return None


class ItemCatalogViewModel:
    """Use cases for the groups, subgroups and products screen.

    Example:
        >>> vm = ItemCatalogViewModel(session_factory)
        >>> vm.create_group("Pets").ok
        True
    """

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    # --- reads -------------------------------------------------------------

    def list_groups(self) -> list[ItemGroupRecord]:
        """Every group (active or not), sorted by name."""
        return self._read("list_groups", lambda s: ItemGroupRepository(s).list_records())

    def list_subgroups(self, group_id: int | None = None) -> list[ItemSubgroupRecord]:
        """Subgroups of one group (or all when ``group_id`` is None)."""
        return self._read(
            "list_subgroups", lambda s: ItemSubgroupRepository(s).list_records(group_id)
        )

    def list_products(self) -> list[ProductRecord]:
        """Every product (active or not), sorted by name."""
        return self._read("list_products", lambda s: ProductRepository(s).list_records())

    # --- groups ------------------------------------------------------------

    def create_group(self, name: str) -> CatalogResult:
        """Validate and insert an active group."""
        return self._write(
            "create_group",
            lambda s: ItemGroupRepository(s).create(_clean_name(name)),
            _save_failure("o grupo"),
        )

    def rename_group(self, group_id: int, name: str) -> CatalogResult:
        """Validate and rename a group."""
        return self._write(
            "rename_group",
            lambda s: ItemGroupRepository(s).rename(group_id, _clean_name(name)),
            _save_failure("o grupo"),
            group_id,
        )

    def set_group_active(self, group_id: int, active: bool) -> CatalogResult:
        """Deactivate (hide from new items) or reactivate a group."""
        return self._write(
            "set_group_active",
            lambda s: ItemGroupRepository(s).set_active(group_id, active),
            _status_failure("do grupo"),
            group_id,
        )

    # --- subgroups ---------------------------------------------------------

    def create_subgroup(self, group_id: int, name: str) -> CatalogResult:
        """Validate and insert an active subgroup in ``group_id``."""
        return self._write(
            "create_subgroup",
            lambda s: ItemSubgroupRepository(s).create(group_id, _clean_name(name)),
            _save_failure("o subgrupo"),
        )

    def rename_subgroup(self, subgroup_id: int, name: str) -> CatalogResult:
        """Validate and rename a subgroup."""
        return self._write(
            "rename_subgroup",
            lambda s: ItemSubgroupRepository(s).rename(subgroup_id, _clean_name(name)),
            _save_failure("o subgrupo"),
            subgroup_id,
        )

    def set_subgroup_active(self, subgroup_id: int, active: bool) -> CatalogResult:
        """Deactivate or reactivate a subgroup."""
        return self._write(
            "set_subgroup_active",
            lambda s: ItemSubgroupRepository(s).set_active(subgroup_id, active),
            _status_failure("do subgrupo"),
            subgroup_id,
        )

    # --- products ----------------------------------------------------------

    def create_product(
        self, name: str, unit_family: str, group_id: int, subgroup_id: int
    ) -> CatalogResult:
        """Validate and insert an active product with its default group/subgroup."""
        return self._write(
            "create_product",
            lambda s: ProductRepository(s).create(
                _clean_name(name), unit_family, group_id, subgroup_id
            ),
            _save_failure("o produto"),
        )

    def update_product(
        self, product_id: int, name: str, unit_family: str, group_id: int, subgroup_id: int
    ) -> CatalogResult:
        """Validate and rewrite every editable field of a product."""
        return self._write(
            "update_product",
            lambda s: ProductRepository(s).update(
                product_id, _clean_name(name), unit_family, group_id, subgroup_id
            ),
            _save_failure("o produto"),
            product_id,
        )

    def set_product_active(self, product_id: int, active: bool) -> CatalogResult:
        """Deactivate or reactivate a product."""
        return self._write(
            "set_product_active",
            lambda s: ProductRepository(s).set_active(product_id, active),
            _status_failure("do produto"),
            product_id,
        )

    # --- typed names (items window) ----------------------------------------

    def resolve_item_refs(
        self, product_name: str, group_name: str, subgroup_name: str, unit: str
    ) -> ItemRefsResult:
        """Ids of the typed names, creating the missing ones in ONE unit of work.

        Example:
            >>> vm.resolve_item_refs("Ração", "Pets", "Filhote", "KG").ok
            True
        """

        def resolve(session: Session) -> ItemRefs:
            names = ItemNames(
                _clean_name(product_name), _clean_name(group_name),
                _clean_name(subgroup_name), unit,
            )
            return resolve_item_names(session, names)

        refs, message = self._attempt("resolve_item_refs", resolve, _save_failure("o item"))
        if refs is None:
            return ItemRefsResult(False, message=message)
        return ItemRefsResult(True, refs=refs)

    # --- plumbing ----------------------------------------------------------

    def _read[T](self, operation_name: str, read: Callable[[Session], T]) -> T:
        """Run a read in a unit of work; map any failure to ``CatalogLoadError``."""
        try:
            with unit_of_work(self._session_factory) as session:
                return read(session)
        except Exception as exc:
            _log_failure(operation_name, exc)
            raise CatalogLoadError(LOAD_FAILURE_MESSAGE) from exc

    def _write(
        self,
        operation_name: str,
        operation: Callable[[Session], int | None],
        failure_message: str,
        record_id: int | None = None,
    ) -> CatalogResult:
        """Run ``operation`` in a unit of work (rollback on error).

        ``operation`` returns the new id for a create; updates return None and
        the caller-known ``record_id`` is reported instead.
        """
        created_id, message = self._attempt(operation_name, operation, failure_message)
        if message is not None:
            return CatalogResult(False, message=message)
        return CatalogResult(True, record_id=created_id or record_id)

    def _attempt[T](
        self, operation_name: str, operation: Callable[[Session], T], failure_message: str
    ) -> tuple[T | None, str | None]:
        """Run ``operation`` in a unit of work; only catcher of write failures.

        Returns ``(value, None)`` on success, ``(None, pt-BR message)`` on failure.
        """
        try:
            with unit_of_work(self._session_factory) as session:
                return operation(session), None
        except Exception as exc:
            known = _known_failure(exc)
            if known is None:
                _log_failure(operation_name, exc)
            return None, known or failure_message
