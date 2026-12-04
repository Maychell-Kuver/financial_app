from dataclasses import dataclass
from enum import Enum


class PersonType(str, Enum):
    """Kind of person: a household member or a debtor."""

    MEMBER = "member"
    DEBTOR = "debtor"


@dataclass(frozen=True)
class Person:
    """A registered person. Monetary values are integer centavos.

    tithe, offering and net salary are never stored; they are derived by
    core.services.person_pay.

    Example:
        >>> Person(id=1, name="Sueli", type=PersonType.MEMBER, gross_salary=500000,
        ...        salary_deductions=0, is_tither=True, is_offerer=False,
        ...        offering_percent=0, active=True).name
        'Sueli'
    """

    id: int | None
    name: str
    type: PersonType
    gross_salary: int
    salary_deductions: int
    is_tither: bool
    is_offerer: bool
    offering_percent: int
    active: bool
