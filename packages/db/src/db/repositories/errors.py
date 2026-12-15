"""Domain errors raised by repositories so callers never import sqlalchemy."""


class RecordNotFoundError(LookupError):
    """No row exists for the identifier.

    Example:
        >>> RecordNotFoundError("card", 42)
        RecordNotFoundError("card id 42 not found")
    """

    def __init__(self, entity: str, identifier: int) -> None:
        super().__init__(f"{entity} id {identifier!r} not found")
        self.entity: str = entity
        self.identifier: int = identifier


class InvalidRecordValueError(ValueError):
    """A value violates a repository-level contract (length or day range).

    Example:
        >>> InvalidRecordValueError("due_day", 32, "integer between 1 and 31")
        InvalidRecordValueError('invalid due_day: 32; expected integer between 1 and 31')
    """

    def __init__(self, field: str, value: object, expected: str) -> None:
        super().__init__(f"invalid {field}: {value!r}; expected {expected}")
        self.field: str = field
        self.value: object = value
        self.expected: str = expected


class DuplicatePaymentMethodNameError(ValueError):
    """A payment method with the same name already exists (UNIQUE backstop).

    Example:
        >>> DuplicatePaymentMethodNameError("Nubank")
        DuplicatePaymentMethodNameError("payment method name 'Nubank' already exists")
    """

    def __init__(self, name: str) -> None:
        super().__init__(f"payment method name {name!r} already exists")
        self.name: str = name


class DuplicateCategoryNameError(ValueError):
    """A category with the same name (ignoring case and spaces) already exists.

    Example:
        >>> DuplicateCategoryNameError("Pets")
        DuplicateCategoryNameError("category name 'Pets' already exists")
    """

    def __init__(self, name: str) -> None:
        super().__init__(f"category name {name!r} already exists")
        self.name: str = name


class DuplicateItemNameError(ValueError):
    """A group, subgroup or product with this name already exists.

    ``kind`` is 'group', 'subgroup' or 'product'; names compare ignoring case
    and surrounding spaces (a subgroup name only clashes inside its own group).

    Example:
        >>> DuplicateItemNameError("group", "Dieta")
        DuplicateItemNameError("group name 'Dieta' already exists")
    """

    def __init__(self, kind: str, name: str) -> None:
        super().__init__(f"{kind} name {name!r} already exists")
        self.kind: str = kind
        self.name: str = name


class BuiltinCategoryError(PermissionError):
    """The built-in category cannot be renamed or deactivated.

    Example:
        >>> BuiltinCategoryError(2, "rename")
        BuiltinCategoryError('category id 2 is built-in; cannot rename')
    """

    def __init__(self, category_id: int, operation: str) -> None:
        super().__init__(
            f"category id {category_id!r} is built-in; cannot {operation}"
        )
        self.category_id: int = category_id
        self.operation: str = operation


class PaymentMethodInUseError(RuntimeError):
    """The payment method is referenced by expenses and cannot be deleted.

    Example:
        >>> PaymentMethodInUseError(7)
        PaymentMethodInUseError('payment method id 7 is referenced by expenses')
    """

    def __init__(self, payment_method_id: int) -> None:
        super().__init__(
            f"payment method id {payment_method_id!r} is referenced by expenses"
        )
        self.payment_method_id: int = payment_method_id
