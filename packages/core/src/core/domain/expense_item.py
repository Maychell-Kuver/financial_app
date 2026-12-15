from dataclasses import dataclass, field


@dataclass
class ExpenseItem:
    """One line of a detailed purchase (a note with items).

    ``quantity_base`` is an integer in the product's base unit (grams, millilitres
    or units), so 0,5 KG and 500 g are stored as the same value. ``unit_input``
    is the unit the user typed ("KG", "G", "L", "ML", "UN"), kept to show the
    quantity back the way it was entered. ``amount`` is what was paid for the
    whole line, in centavos (not a price per kg or per unit).

    ``group_id`` and ``subgroup_id`` classify the item (Dieta > Carne). They are
    independent from the expense ``category_id``: the note can be "Mercado" while
    its items are "Dieta" and "Besteira".

    Example:
        >>> ExpenseItem(
        ...     product_id=1, quantity_base=500, unit_input="KG",
        ...     amount=2_000, group_id=1, subgroup_id=2,
        ... )
    """

    product_id: int
    quantity_base: int  # grams, millilitres or units
    unit_input: str
    amount: int  # centavos paid for the whole line
    group_id: int
    subgroup_id: int

    # Optional fields — set once persisted
    id: int | None = field(default=None)
    expense_id: int | None = field(default=None)
