"""Pure helpers behind the items window: typed text to ExpenseItem and back.

No Qt and no database: the window converts what the user typed at this boundary
and shows an item as a row of display texts.
"""

from core.domain import ExpenseItem
from core.services.units import format_quantity, to_base_quantity

from ui.formatting import centavos_to_reais_str, reais_str_to_centavos

# pt-BR label of each product unit family, for the catalog table.
FAMILY_LABELS: dict[str, str] = {
    "mass": "Massa",
    "volume": "Volume",
    "count": "Unidade",
}


def build_item(
    *,
    product_id: int,
    quantity_text: str,
    unit: str,
    amount_text: str,
    group_id: int,
    subgroup_id: int,
) -> ExpenseItem:
    """Build an item from the typed quantity (in ``unit``) and amount.

    Raises ``ValueError`` (pt-BR, naming the offending value) when the quantity
    or the amount is not a positive number the app can store.

    Example:
        >>> build_item(product_id=1, quantity_text="0,5", unit="KG",
        ...            amount_text="20,00", group_id=1, subgroup_id=2).quantity_base
        500
    """
    quantity_base = to_base_quantity(quantity_text, unit)
    amount = reais_str_to_centavos(amount_text)
    if amount <= 0:
        raise ValueError(
            f"Valor inválido: {amount_text!r}. Informe um valor maior que zero."
        )
    return ExpenseItem(
        product_id=product_id,
        quantity_base=quantity_base,
        unit_input=unit.strip().upper(),
        amount=amount,
        group_id=group_id,
        subgroup_id=subgroup_id,
    )


def item_form_texts(item: ExpenseItem) -> tuple[str, str]:
    """The quantity and amount of ``item`` as the user would type them in the form.

    The quantity is shown in the unit it was entered in; the amount has no
    "R$" because the field takes just the number. Feeding these texts back to
    ``build_item`` gives the same item.

    Example:
        >>> item_form_texts(item)  # 500 g typed as 0,5 KG, R$ 20,00
        ('0,5', '20,00')
    """
    quantity = format_quantity(item.quantity_base, item.unit_input)
    amount = centavos_to_reais_str(item.amount).removeprefix("R$").strip()
    return quantity, amount


def describe_item(
    item: ExpenseItem, product_name: str, group_name: str, subgroup_name: str
) -> tuple[str, str, str, str, str]:
    """The five display texts of an item row: product, quantity, value, group, subgroup.

    Example:
        >>> describe_item(item, "Arroz", "Dieta", "Carboidrato")
        ('Arroz', '5 KG', 'R$ 10,00', 'Dieta', 'Carboidrato')
    """
    quantity = f"{format_quantity(item.quantity_base, item.unit_input)} {item.unit_input}"
    return (
        product_name,
        quantity,
        centavos_to_reais_str(item.amount),
        group_name,
        subgroup_name,
    )
