"""Pieces shared by the card and Vale management viewmodels.

Both register a ``payment_method`` row whose name is the card/Vale nickname, so
they share the case-insensitive uniqueness check and the pt-BR phrases used when
a nickname is taken or a delete is blocked by linked expenses.
"""

from db.repositories import DuplicatePaymentMethodNameError, PaymentMethodRepository


def expenses_phrase(count: int) -> str:
    """Return "1 gasto vinculado" or "N gastos vinculados".

    Example:
        >>> expenses_phrase(3)
        '3 gastos vinculados'
    """
    return "1 gasto vinculado" if count == 1 else f"{count} gastos vinculados"


def duplicate_message(typed_nickname: str) -> str:
    """pt-BR message for a taken nickname, echoing the text as typed.

    Example:
        >>> duplicate_message("Nubank")
        "Já existe uma forma de pagamento com o apelido 'Nubank'."
    """
    return f"Já existe uma forma de pagamento com o apelido '{typed_nickname}'."


def ensure_nickname_free(
    methods: PaymentMethodRepository, nickname: str, own_id: int | None
) -> None:
    """Raise DuplicatePaymentMethodNameError if another method has the name.

    Case-insensitive; ``own_id`` (the item's own payment method) is ignored.
    Example:
        >>> ensure_nickname_free(methods, "Nubank", None)  # raises if taken
    """
    existing_id = methods.find_id_by_name_casefold(nickname)
    if existing_id is not None and existing_id != own_id:
        raise DuplicatePaymentMethodNameError(nickname)
