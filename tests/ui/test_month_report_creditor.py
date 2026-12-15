"""MonthReportViewModel grouped by creditor: the "Quem devo (em aberto)" donut.

One slice per creditor with the open amount of the installments whose
competence is the selected month (like every other report); paid installments
and creditors with nothing open that month are left out. The salary/Vale
"unused" slices do not belong to this grouping. Each slice opens into a first
"Como pagar" row (the creditor's payment info) and one row per open installment.
"""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.creditor_support import seed_debt
from ui.legend_tree import flatten_legend
from ui.unit_of_work import unit_of_work
from ui.viewmodels.month_report import MonthReport, MonthReportViewModel, ReportGrouping

SessionFactory = sessionmaker[Session]


def _report(session_factory: SessionFactory, month: int, year: int = 2037) -> MonthReport:
    with unit_of_work(session_factory) as session:
        return MonthReportViewModel(session, {}).report_for_period(
            year, month, False, ReportGrouping.CREDITOR
        )


def test_grouping_value_is_creditor() -> None:
    assert ReportGrouping.CREDITOR.value == "creditor"


def test_one_slice_per_creditor_for_the_selected_month_only(
    session_factory: SessionFactory,
) -> None:
    seed_debt(session_factory, creditor="Matheus", months=(1, 2, 3), amount=30_000)
    seed_debt(session_factory, creditor="Ana", name="Curso", months=(2,), amount=10_000)

    report = _report(session_factory, month=2)

    assert [(s.category_label, s.amount_cents) for s in report.slices] == [
        ("Matheus", 30_000),
        ("Ana", 10_000),
    ]
    assert [s.percent_display for s in report.slices] == ["75,0%", "25,0%"]
    assert report.warnings == []


def test_paid_installments_and_empty_months_leave_no_slice(
    session_factory: SessionFactory,
) -> None:
    seed_debt(session_factory, creditor="Matheus", months=(1, 2), paid_numbers=(1,))

    assert [s.category_label for s in _report(session_factory, month=1).slices] == []
    assert [s.category_label for s in _report(session_factory, month=2).slices] == ["Matheus"]
    assert _report(session_factory, month=7).slices == []


def test_slice_opens_into_payment_info_and_installments(
    session_factory: SessionFactory,
) -> None:
    ids = seed_debt(
        session_factory, payment_info="Pix: 123", name="Moto", months=(2,), amount=30_000
    )

    [slice_] = _report(session_factory, month=2).slices

    assert [(g.label, g.installment_id) for g in slice_.groups] == [
        ("Como pagar: Pix: 123", None),
        ("Moto (11/02/2037)", ids[0]),
    ]
    assert slice_.groups[1].amount_display == "R$ 300,00"
    assert slice_.groups[1].percent_display == "100,0%"


def test_slice_without_payment_info_has_only_installment_rows(
    session_factory: SessionFactory,
) -> None:
    seed_debt(session_factory, payment_info="", months=(2,))

    [slice_] = _report(session_factory, month=2).slices

    assert [g.label.startswith("Como pagar") for g in slice_.groups] == [False]


def test_multi_line_payment_info_is_shown_on_one_line(
    session_factory: SessionFactory,
) -> None:
    seed_debt(session_factory, payment_info="Pix: 123\nBanco X", months=(2,))

    [slice_] = _report(session_factory, month=2).slices

    assert slice_.groups[0].label == "Como pagar: Pix: 123 / Banco X"


def test_plan_installments_are_labelled_number_of_total(
    session_factory: SessionFactory,
) -> None:
    seed_debt(session_factory, name="Moto", months=(1, 2, 3), payment_info="")

    [slice_] = _report(session_factory, month=3).slices

    assert slice_.groups[0].label == "Moto 3/3 (11/03/2037)"


def test_each_creditor_keeps_its_color_across_months(
    session_factory: SessionFactory,
) -> None:
    seed_debt(session_factory, creditor="Ana", name="A", months=(1, 2))
    seed_debt(session_factory, creditor="Beto", name="B", months=(2,))

    january = {s.category_label: s.color_index for s in _report(session_factory, 1).slices}
    february = {s.category_label: s.color_index for s in _report(session_factory, 2).slices}

    assert january["Ana"] == february["Ana"]
    assert february["Ana"] != february["Beto"]


def test_legend_rows_carry_the_installment_id(session_factory: SessionFactory) -> None:
    ids = seed_debt(session_factory, payment_info="", months=(2,))

    report = _report(session_factory, month=2)
    rows = flatten_legend(report.slices, {("cat", "Matheus")})

    assert [(r.label.strip(), r.installment_id) for r in rows[1:]] == [
        ("Moto (11/02/2037)", ids[0])
    ]
    assert rows[0].installment_id is None
