"""Person integration with the expense form (Requirement 7.1, 7.2, 7.6, 7.7).

RED-phase tests:

- ``ExpenseFormViewModel.save`` rejects an owner that is not an active member
  and a debtor that is not an active debtor, with a pt-BR field error and no
  write (Req 7.7, Property 17).
- ``ExpenseDialog`` fills the owner/debtor combos from the filtered lists
  (Req 7.1-7.3), discards a previously chosen debtor when the category stops
  requiring one (Req 7.6), and keeps the dialog open with values preserved when
  the chosen owner became invalid before OK (Req 7.7).

Anything that needs new production code (``add_person``, ``owners``/``debtors``)
fails at call time, not at collection.
"""

from datetime import date

from hypothesis import HealthCheck, given
from hypothesis import strategies as st

from tests.pbt import pbt_settings
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from tests.ui.person_support import reset_person_tables, seed_person

from ui.dto import ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel
from ui.windows.expense_dialog import ExpenseDialog

_PBT_SETTINGS = pbt_settings(
    100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)

PLAIN_CATEGORY = "Mercado (pessoas)"
DEBTOR_CATEGORY = "Devem (pessoas)"
PIX_METHOD = "Pix (pessoas)"
_TODAY = date.today()

# (type, active) kinds a selected person can have.
_KINDS: dict[str, tuple[str, bool]] = {
    "active_member": ("member", True),
    "inactive_member": ("member", False),
    "active_debtor": ("debtor", True),
    "inactive_debtor": ("debtor", False),
}


def _ensure_refs(session_factory: sessionmaker[Session]) -> dict[str, int]:
    """Find-or-create the categories and pix method; return their ids by label."""
    with unit_of_work(session_factory) as session:
        categories = {n: i for i, n, _ in CategoryRepository(session).list_all()}
        methods = {n: i for i, n, _ in PaymentMethodRepository(session).list_all()}
        if PLAIN_CATEGORY not in categories:
            categories[PLAIN_CATEGORY] = CategoryRepository(session).add(
                name=PLAIN_CATEGORY, requires_debtor=False
            )
        if DEBTOR_CATEGORY not in categories:
            categories[DEBTOR_CATEGORY] = CategoryRepository(session).add(
                name=DEBTOR_CATEGORY, requires_debtor=True
            )
        if PIX_METHOD not in methods:
            methods[PIX_METHOD] = PaymentMethodRepository(session).add(
                name=PIX_METHOD, type="pix"
            )
    return {
        "plain": categories[PLAIN_CATEGORY],
        "debtor": categories[DEBTOR_CATEGORY],
        "pix": methods[PIX_METHOD],
    }


def _draft(refs: dict[str, int], owner_id: int, debtor_id: int | None) -> ExpenseDraft:
    """A valid single-installment pix draft for the given owner and debtor."""
    return ExpenseDraft(
        name="Compra",
        total_amount=10_000,
        ref_month=_TODAY.month,
        ref_year=_TODAY.year,
        person_id=owner_id,
        category_id=refs["debtor"] if debtor_id is not None else refs["plain"],
        payment_method_id=refs["pix"],
        payment_method_type="pix",
        total_installments=1,
        purchase_date=_TODAY,
        user_due_date=None,
        modality=None,
        debtor_id=debtor_id,
        split=False,
        split_debtor_ids=[],
        card=None,
    )


def _expenses_count(session_factory: sessionmaker[Session]) -> int:
    with unit_of_work(session_factory) as session:
        return len(ExpenseRepository(session).list_by_period(_TODAY.year, _TODAY.month))


def _deactivate(session_factory: sessionmaker[Session], person_id: int) -> None:
    with unit_of_work(session_factory) as session:
        PersonRepository(session).set_active(person_id, False)


def _combo_ids(combo: object) -> list[int]:
    return [combo.itemData(i) for i in range(combo.count())]


def _select(combo: object, value: int) -> None:
    index = combo.findData(value)
    assert index >= 0, f"no combo entry for {value}"
    combo.setCurrentIndex(index)


def _fill_basic(dialog: ExpenseDialog, refs: dict[str, int], category: str) -> None:
    """Fill every non-person field of the dialog for a valid pix expense."""
    dialog.name_edit.setText("Compra")
    dialog.amount_edit.setText("100,00")
    dialog.installments_spin.setValue(1)
    _select(dialog.category_combo, refs[category])
    _select(dialog.payment_method_combo, refs["pix"])
    dialog.purchase_date_edit.setText(f"15/{_TODAY.month:02d}/{_TODAY.year}")


# ---------------------------------------------------------------------------
# Combos (Req 7.1-7.3)
# ---------------------------------------------------------------------------


def test_dialog_combos_hold_only_active_members_and_active_debtors(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """person_combo = active members; debtor_combo = active debtors."""
    reset_person_tables(session_factory)
    _ensure_refs(session_factory)
    member_id = seed_person(session_factory, "Membro Ativo", type="member")
    seed_person(session_factory, "Membro Inativo", type="member", active=False)
    debtor_id = seed_person(session_factory, "Devedor Ativo", type="debtor")
    seed_person(session_factory, "Devedor Inativo", type="debtor", active=False)

    dialog = ExpenseDialog(session_factory=session_factory)

    assert _combo_ids(dialog.person_combo) == [member_id]
    assert _combo_ids(dialog.debtor_combo) == [debtor_id]


def test_dialog_combos_empty_when_no_person_qualifies(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Only inactive people and a wrong-type person leave both combos empty."""
    reset_person_tables(session_factory)
    _ensure_refs(session_factory)
    seed_person(session_factory, "Membro Inativo", type="member", active=False)
    seed_person(session_factory, "Devedor Inativo", type="debtor", active=False)

    dialog = ExpenseDialog(session_factory=session_factory)

    assert dialog.person_combo.count() == 0
    assert dialog.debtor_combo.count() == 0


# ---------------------------------------------------------------------------
# Debtor discarded on category change (Req 7.6)
# ---------------------------------------------------------------------------


def test_debtor_discarded_when_category_no_longer_requires_one(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Picking a debtor then switching to a plain category saves with no debtor."""
    reset_person_tables(session_factory)
    refs = _ensure_refs(session_factory)
    owner_id = seed_person(session_factory, "Dona", type="member")
    debtor_id = seed_person(session_factory, "Devedor", type="debtor")
    dialog = ExpenseDialog(session_factory=session_factory)
    _fill_basic(dialog, refs, "debtor")
    _select(dialog.person_combo, owner_id)
    _select(dialog.debtor_combo, debtor_id)

    _select(dialog.category_combo, refs["plain"])
    assert not dialog.debtor_combo.isVisibleTo(dialog)
    dialog.on_accept()

    with unit_of_work(session_factory) as session:
        saved = ExpenseRepository(session).list_by_period(_TODAY.year, _TODAY.month)
    assert len(saved) == 1
    assert saved[0].debtor_id is None
    assert saved[0].person_id == owner_id


def test_debtor_kept_when_category_requires_one(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """With a requires_debtor category the chosen active debtor is persisted."""
    reset_person_tables(session_factory)
    refs = _ensure_refs(session_factory)
    owner_id = seed_person(session_factory, "Dona", type="member")
    debtor_id = seed_person(session_factory, "Devedor", type="debtor")
    dialog = ExpenseDialog(session_factory=session_factory)
    _fill_basic(dialog, refs, "debtor")
    _select(dialog.person_combo, owner_id)
    _select(dialog.debtor_combo, debtor_id)

    dialog.on_accept()

    with unit_of_work(session_factory) as session:
        saved = ExpenseRepository(session).list_by_period(_TODAY.year, _TODAY.month)
    assert [e.debtor_id for e in saved] == [debtor_id]


# ---------------------------------------------------------------------------
# Rejection of invalid owner / debtor (Req 7.7)
# ---------------------------------------------------------------------------


def test_save_rejects_inactive_owner(
    session_factory: sessionmaker[Session],
) -> None:
    """An inactive owner is rejected with an owner error naming the id; nothing saved."""
    reset_person_tables(session_factory)
    refs = _ensure_refs(session_factory)
    owner_id = seed_person(session_factory, "Inativa", type="member", active=False)

    result = ExpenseFormViewModel(session_factory).save(_draft(refs, owner_id, None))

    assert result.ok is False
    assert any("dono" in e.lower() and str(owner_id) in e for e in result.errors)
    assert _expenses_count(session_factory) == 0


def test_save_rejects_debtor_as_owner(
    session_factory: sessionmaker[Session],
) -> None:
    """A person of type debtor cannot be the owner."""
    reset_person_tables(session_factory)
    refs = _ensure_refs(session_factory)
    owner_id = seed_person(session_factory, "Devedor", type="debtor")

    result = ExpenseFormViewModel(session_factory).save(_draft(refs, owner_id, None))

    assert result.ok is False
    assert any("dono" in e.lower() for e in result.errors)
    assert _expenses_count(session_factory) == 0


def test_save_rejects_member_as_debtor(
    session_factory: sessionmaker[Session],
) -> None:
    """A member cannot be the debtor; the error names the debtor field."""
    reset_person_tables(session_factory)
    refs = _ensure_refs(session_factory)
    owner_id = seed_person(session_factory, "Dona", type="member")
    wrong_id = seed_person(session_factory, "Outro Membro", type="member")

    result = ExpenseFormViewModel(session_factory).save(_draft(refs, owner_id, wrong_id))

    assert result.ok is False
    assert any("devedor" in e.lower() and str(wrong_id) in e for e in result.errors)
    assert _expenses_count(session_factory) == 0


def test_save_rejects_inactive_debtor(
    session_factory: sessionmaker[Session],
) -> None:
    """An inactive debtor is rejected."""
    reset_person_tables(session_factory)
    refs = _ensure_refs(session_factory)
    owner_id = seed_person(session_factory, "Dona", type="member")
    debtor_id = seed_person(session_factory, "Devedor", type="debtor", active=False)

    result = ExpenseFormViewModel(session_factory).save(_draft(refs, owner_id, debtor_id))

    assert result.ok is False
    assert any("devedor" in e.lower() for e in result.errors)
    assert _expenses_count(session_factory) == 0


def test_save_accepts_active_member_and_active_debtor(
    session_factory: sessionmaker[Session],
) -> None:
    """The valid combination is still persisted (guards against over-rejecting)."""
    reset_person_tables(session_factory)
    refs = _ensure_refs(session_factory)
    owner_id = seed_person(session_factory, "Dona", type="member")
    debtor_id = seed_person(session_factory, "Devedor", type="debtor")

    result = ExpenseFormViewModel(session_factory).save(_draft(refs, owner_id, debtor_id))

    assert result.ok is True
    assert _expenses_count(session_factory) == 1


def test_dialog_keeps_values_and_stays_open_when_owner_became_inactive(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Owner deactivated after the dialog opened: OK is rejected, form preserved."""
    reset_person_tables(session_factory)
    refs = _ensure_refs(session_factory)
    owner_id = seed_person(session_factory, "Dona", type="member")
    dialog = ExpenseDialog(session_factory=session_factory)
    _fill_basic(dialog, refs, "plain")
    _select(dialog.person_combo, owner_id)
    _deactivate(session_factory, owner_id)

    dialog.on_accept()

    assert dialog.result() == 0  # not accepted: dialog stays open
    assert dialog.error_label.text() != ""
    assert dialog.name_edit.text() == "Compra"
    assert dialog.amount_edit.text() == "100,00"
    assert _expenses_count(session_factory) == 0


# ---------------------------------------------------------------------------
# Property 17
# ---------------------------------------------------------------------------


# Feature: person-registration, Property 17: Salvamento rejeita dono ou devedor inválido
# **Validates: Requirements 7.7**
@_PBT_SETTINGS
@given(
    owner_kind=st.sampled_from(sorted(_KINDS)),
    debtor_kind=st.sampled_from([None, *sorted(_KINDS)]),
)
def test_property_17_save_rejects_invalid_owner_or_debtor(
    session_factory: sessionmaker[Session],
    owner_kind: str,
    debtor_kind: str | None,
) -> None:
    """ok iff owner is an active member and the debtor is absent or an active debtor."""
    reset_person_tables(session_factory)
    refs = _ensure_refs(session_factory)
    owner_type, owner_active = _KINDS[owner_kind]
    owner_id = seed_person(session_factory, "Pessoa Dono", owner_type, active=owner_active)
    debtor_id = None
    if debtor_kind is not None:
        d_type, d_active = _KINDS[debtor_kind]
        debtor_id = seed_person(session_factory, "Pessoa Devedor", d_type, active=d_active)
    expected_ok = owner_kind == "active_member" and debtor_kind in (None, "active_debtor")

    result = ExpenseFormViewModel(session_factory).save(_draft(refs, owner_id, debtor_id))

    assert result.ok is expected_ok
    assert _expenses_count(session_factory) == (1 if expected_ok else 0)
    if not expected_ok:
        assert result.errors
