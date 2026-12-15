"""flatten_legend: the report legend as a two-level dropdown (pure, no Qt)."""

from ui.dto import CategorySlice, GroupShare, SubgroupShare
from ui.legend_tree import LegendRow, flatten_legend

CAT_KEY = ("cat", "Casa")
GROUP_KEY = ("grp", "Casa", "Dieta")


def _sub(label: str, cents: int) -> SubgroupShare:
    return SubgroupShare(label, cents, f"R$ {cents / 100:.2f}".replace(".", ","), "10,0%")


def _casa() -> CategorySlice:
    diet = GroupShare(
        "Dieta", 3_000, "R$ 30,00", "50,0%", (_sub("Carne", 2_000), _sub("Arroz", 1_000))
    )
    loose = GroupShare("Sem itens detalhados", 1_000, "R$ 10,00", "16,7%")
    return CategorySlice("Casa", 6_000, "R$ 60,00", "100,0%", 0, groups=(diet, loose))


def _plain() -> CategorySlice:
    return CategorySlice("Lazer", 1_000, "R$ 10,00", "0,0%", 1)


def _labels(rows: list[LegendRow]) -> list[str]:
    return [row.label for row in rows]


def test_a_category_without_groups_is_a_plain_row() -> None:
    rows = flatten_legend([_plain()], set())

    assert [(r.label, r.key, r.slice) for r in rows] == [("Lazer", None, _plain())]


def test_a_category_with_groups_is_collapsed_by_default() -> None:
    rows = flatten_legend([_casa(), _plain()], set())

    assert _labels(rows) == ["▸ Casa", "Lazer"]
    assert rows[0].key == CAT_KEY
    assert rows[0].slice is not None


def test_an_expanded_category_lists_its_groups_indented() -> None:
    rows = flatten_legend([_casa()], {CAT_KEY})

    assert _labels(rows) == ["▾ Casa", "      ▸ Dieta", "      Sem itens detalhados"]
    assert rows[1].key == GROUP_KEY
    assert rows[2].key is None  # "Sem itens detalhados" cannot be opened
    assert rows[1].slice is None and rows[2].slice is None  # no color swatch


def test_an_expanded_group_lists_its_subgroups_one_level_deeper() -> None:
    rows = flatten_legend([_casa()], {CAT_KEY, GROUP_KEY})

    assert _labels(rows) == [
        "▾ Casa",
        "      ▾ Dieta",
        "            Carne",
        "            Arroz",
        "      Sem itens detalhados",
    ]
    assert rows[2].key is None


def test_group_state_is_ignored_while_its_category_is_collapsed() -> None:
    rows = flatten_legend([_casa()], {GROUP_KEY})

    assert _labels(rows) == ["▸ Casa"]


def test_child_rows_carry_their_amount_and_percent() -> None:
    rows = flatten_legend([_casa()], {CAT_KEY, GROUP_KEY})

    assert (rows[1].amount_display, rows[1].percent_display) == ("R$ 30,00", "50,0%")
    assert rows[0].amount_display == "R$ 60,00"
