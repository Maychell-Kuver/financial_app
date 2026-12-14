"""Grouping of rateio parts into one expandable summary row (pure logic, RED-first).

A rateio is saved as one expense per participant sharing a ``group_id``. The main
table shows one summary row per (rateio, installment number); the parts become
its children. Filtering happens BEFORE grouping, so a summary only covers the
parts that passed the filter.
"""

from datetime import date

from ui.dto import InstallmentRow
from ui.expense_grouping import flatten, group_key, group_rows, is_summary
from ui.expense_sort import COL_STATUS, SortCriterion, SortDirection, sort_rows
from ui.formatting import centavos_to_reais_str


def _part(
    *,
    group_id: int | None = 7,
    number: int = 1,
    cents: int = 25_000,
    debtor: str = "",
    participant: str = "Maychell",
    status: str = "Pago",
    due: date = date(2030, 3, 10),
    installment_id: int = 1,
    name: str = "Airbnb",
) -> InstallmentRow:
    return InstallmentRow(
        name=name,
        installment_label=f"{number}/3",
        amount_display=centavos_to_reais_str(cents),
        due_date_display=due.strftime("%d/%m/%Y"),
        payment_method_label="Pix",
        category_label="Casamento",
        status=status,
        debtor_label=debtor,
        expense_id=installment_id,
        installment_id=installment_id,
        amount_cents=cents,
        due_date=due,
        installment_number=number,
        group_id=group_id,
        participant_label=participant,
    )


def _airbnb() -> list[InstallmentRow]:
    """Owner part + two debtor parts of one rateio, in id order."""
    return [
        _part(installment_id=1, participant="Maychell", debtor=""),
        _part(installment_id=2, participant="Vitória", debtor="Vitória", status="Vencido"),
        _part(installment_id=3, participant="Richard", debtor="Richard"),
    ]


def test_group_key_is_none_without_group_id() -> None:
    assert group_key(_part(group_id=None)) is None


def test_group_key_pairs_group_and_installment_number() -> None:
    assert group_key(_part(group_id=7, number=2)) == (7, 2)


def test_rows_without_group_pass_through_untouched() -> None:
    plain = _part(group_id=None)

    assert group_rows([plain]) == [plain]
    assert not is_summary(group_rows([plain])[0])


def test_parts_of_one_rateio_become_one_summary() -> None:
    entries = group_rows(_airbnb())

    assert len(entries) == 1
    assert is_summary(entries[0])
    assert [p.installment_id for p in entries[0].parts] == [1, 2, 3]


def test_summary_amount_is_the_sum_of_the_parts() -> None:
    summary = group_rows(_airbnb())[0]

    assert summary.amount_cents == 75_000
    assert summary.amount_display == centavos_to_reais_str(75_000)


def test_summary_due_date_is_the_earliest() -> None:
    parts = [
        _part(installment_id=1, due=date(2030, 3, 20)),
        _part(installment_id=2, due=date(2030, 3, 5)),
    ]

    summary = group_rows(parts)[0]

    assert summary.due_date == date(2030, 3, 5)
    assert summary.due_date_display == "05/03/2030"


def test_summary_debtors_are_joined_with_semicolon_and_skip_the_owner() -> None:
    assert group_rows(_airbnb())[0].debtor_label == "Vitória; Richard"


def test_summary_status_counts_paid_parts() -> None:
    assert group_rows(_airbnb())[0].status == "2 de 3 pagas"


def test_summary_keeps_shared_fields_and_first_part_identity() -> None:
    summary = group_rows(_airbnb())[0]

    assert (summary.name, summary.category_label) == ("Airbnb", "Casamento")
    assert summary.payment_method_label == "Pix"
    assert summary.installment_id == 1
    assert summary.group_id == 7


def test_different_installments_or_groups_make_separate_summaries() -> None:
    rows = [
        _part(group_id=7, number=1, installment_id=1),
        _part(group_id=7, number=2, installment_id=2),
        _part(group_id=8, number=1, installment_id=3),
    ]

    assert [group_key(e) for e in group_rows(rows)] == [(7, 1), (7, 2), (8, 1)]


def test_summary_sits_where_its_first_part_was() -> None:
    plain_before = _part(group_id=None, installment_id=10, name="Antes")
    plain_after = _part(group_id=None, installment_id=11, name="Depois")

    entries = group_rows([plain_before, *_airbnb(), plain_after])

    assert [e.name for e in entries] == ["Antes", "Airbnb", "Depois"]


def test_a_filtered_rateio_still_shows_as_a_summary_of_its_visible_part() -> None:
    only_vitoria = [_airbnb()[1]]

    summary = group_rows(only_vitoria)[0]

    assert is_summary(summary)
    assert summary.amount_cents == 25_000
    assert summary.status == "0 de 1 pagas"
    assert summary.debtor_label == "Vitória"
    assert len(summary.parts) == 1


def test_sorting_by_status_uses_the_worst_status_of_the_parts() -> None:
    summary = group_rows(_airbnb())[0]  # text "2 de 3 pagas", worst part: Vencido
    pending = _part(group_id=None, installment_id=20, status="Pendente", name="Solto")
    state = (SortCriterion(COL_STATUS, SortDirection.ASC),)

    ordered = sort_rows([pending, summary], state)

    assert [r.name for r in ordered] == ["Airbnb", "Solto"]


def test_flatten_collapsed_lists_only_the_top_rows() -> None:
    entries = group_rows([*_airbnb(), _part(group_id=None, installment_id=9, name="Solto")])

    assert [r.name for r in flatten(entries, set())] == ["Airbnb", "Solto"]


def test_flatten_expands_only_the_marked_groups() -> None:
    other = [_part(group_id=8, installment_id=30, name="Outro")]
    entries = group_rows([*_airbnb(), *other])

    flat = flatten(entries, {(7, 1)})

    assert [r.installment_id for r in flat] == [1, 1, 2, 3, 30]
    assert [is_summary(r) for r in flat] == [True, False, False, False, True]
