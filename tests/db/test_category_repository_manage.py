"""CategoryRepository management API (category registration, RED phase).

``create`` / ``get`` / ``list_records`` / ``rename`` / ``set_active`` /
``find_id_by_name`` do not exist yet. The built-in category "Devem" is
identified by name (``BUILTIN_CATEGORY_NAME``) and can be neither renamed nor
deactivated. Names are unique ignoring case and surrounding spaces.
"""

import pytest
from sqlalchemy.orm import Session

from db.repositories import (
    BUILTIN_CATEGORY_NAME,
    BuiltinCategoryError,
    CategoryRecord,
    CategoryRepository,
    DuplicateCategoryNameError,
    RecordNotFoundError,
)


@pytest.fixture
def repo(session: Session) -> CategoryRepository:
    return CategoryRepository(session)


def test_builtin_name_is_devem() -> None:
    assert BUILTIN_CATEGORY_NAME == "Devem"


def test_create_inserts_active_category_without_debtor(
    repo: CategoryRepository,
) -> None:
    category_id = repo.create("  Pets ")

    assert repo.get(category_id) == CategoryRecord(
        id=category_id, name="Pets", requires_debtor=False, active=True
    )


def test_create_rejects_duplicate_ignoring_case_and_spaces(
    repo: CategoryRepository,
) -> None:
    repo.create("Pets")

    with pytest.raises(DuplicateCategoryNameError, match="pets"):
        repo.create("  pets ")


def test_create_rejects_the_builtin_name(repo: CategoryRepository) -> None:
    repo.add(name="Devem", requires_debtor=True)

    with pytest.raises(DuplicateCategoryNameError):
        repo.create("devem")


def test_get_unknown_id_returns_none(repo: CategoryRepository) -> None:
    assert repo.get(999) is None


def test_record_flags_only_devem_as_builtin(repo: CategoryRepository) -> None:
    devem_id = repo.add(name="Devem", requires_debtor=True)
    pets_id = repo.create("Pets")

    assert repo.get(devem_id).is_builtin is True
    assert repo.get(pets_id).is_builtin is False


def test_list_records_includes_inactive_sorted_by_name_ignoring_case(
    repo: CategoryRepository,
) -> None:
    zeta = repo.create("zeta")
    alfa = repo.create("Alfa")
    repo.set_active(zeta, False)

    records = repo.list_records()

    assert [(r.name, r.active) for r in records] == [("Alfa", True), ("zeta", False)]
    assert records[0].id == alfa


def test_rename_changes_the_name(repo: CategoryRepository) -> None:
    category_id = repo.create("Pets")

    repo.rename(category_id, " Animais ")

    assert repo.get(category_id).name == "Animais"


def test_rename_to_its_own_name_with_other_case_is_allowed(
    repo: CategoryRepository,
) -> None:
    category_id = repo.create("pets")

    repo.rename(category_id, "Pets")

    assert repo.get(category_id).name == "Pets"


def test_rename_to_another_category_name_is_rejected(
    repo: CategoryRepository,
) -> None:
    repo.create("Pets")
    other = repo.create("Casa")

    with pytest.raises(DuplicateCategoryNameError):
        repo.rename(other, "PETS")
    assert repo.get(other).name == "Casa"


def test_rename_to_devem_is_rejected_as_duplicate(repo: CategoryRepository) -> None:
    repo.add(name="Devem", requires_debtor=True)
    other = repo.create("Casa")

    with pytest.raises(DuplicateCategoryNameError):
        repo.rename(other, "Devem")


def test_rename_unknown_id_raises_not_found(repo: CategoryRepository) -> None:
    with pytest.raises(RecordNotFoundError):
        repo.rename(999, "X")


def test_builtin_cannot_be_renamed(repo: CategoryRepository) -> None:
    devem_id = repo.add(name="Devem", requires_debtor=True)

    with pytest.raises(BuiltinCategoryError, match=str(devem_id)):
        repo.rename(devem_id, "Outro")
    assert repo.get(devem_id).name == "Devem"


def test_builtin_cannot_be_deactivated(repo: CategoryRepository) -> None:
    devem_id = repo.add(name="Devem", requires_debtor=True)

    with pytest.raises(BuiltinCategoryError):
        repo.set_active(devem_id, False)
    assert repo.get(devem_id).active is True


def test_set_active_toggles_a_regular_category(repo: CategoryRepository) -> None:
    category_id = repo.create("Pets")

    repo.set_active(category_id, False)
    assert repo.get(category_id).active is False

    repo.set_active(category_id, True)
    assert repo.get(category_id).active is True


def test_set_active_unknown_id_raises_not_found(repo: CategoryRepository) -> None:
    with pytest.raises(RecordNotFoundError):
        repo.set_active(999, False)


def test_find_id_by_name_ignores_case_and_spaces(repo: CategoryRepository) -> None:
    category_id = repo.create("Pets")

    assert repo.find_id_by_name("  pETS ") == category_id
    assert repo.find_id_by_name("Nada") is None


def test_list_all_keeps_its_shape_and_includes_inactive(
    repo: CategoryRepository,
) -> None:
    category_id = repo.create("Pets")
    repo.set_active(category_id, False)

    assert repo.list_all() == [(category_id, "Pets", False)]
