from dataclasses import dataclass


@dataclass(frozen=True)
class Person:
    """A registered person. Monetary values are integer centavos.

    ``can_own``, ``can_be_debtor`` and ``can_be_creditor`` are independent
    roles: the household member who owns an expense may also be the debtor of
    another owner's expense (e.g. a spouse), and a creditor is someone the user
    owes. At least one of them must be true; the database CHECK
    ``ck_person_has_role`` enforces it.

    tithe, offering and net salary are never stored; they are derived by
    core.services.person_pay.

    Example:
        >>> Person(id=1, name="Sueli", can_own=True, can_be_debtor=False,
        ...        gross_salary=500000, salary_deductions=0, is_tither=True,
        ...        is_offerer=False, offering_percent=0, active=True).name
        'Sueli'
    """

    id: int | None
    name: str
    can_own: bool
    can_be_debtor: bool
    gross_salary: int
    salary_deductions: int
    is_tither: bool
    is_offerer: bool
    offering_percent: int
    active: bool
    # Creditor role: someone the user owes. Defaulted so every existing
    # constructor call stays valid. ``payment_info`` is free text on how to pay
    # ("Pix para CPF: ...", "Depositar na conta X").
    can_be_creditor: bool = False
    payment_info: str = ""
