# Implementation Plan: db-repositories-financialapp

## Overview

Fase green do ciclo TDD: os 18 testes em `tests/db/test_repositories.py` já existem e falham
no import de `db.repositories`. Este plano implementa os repositories até a suíte inteira
(core + db) ficar verde, sem alterar nenhum teste. Começa pelos mappers de conversão, depois
os repositories simples, depois os de dataclass, e termina com o pacote `__init__` e o
checkpoint da suíte completa.

Run command: `uv run pytest` a partir da raiz do workspace; `uv run pytest tests/db -x`
durante o TDD para parar no primeiro erro.

---

## Tasks

- [x] 1. Create `_mappers.py` with pure model ↔ dataclass conversions
  - Create `packages/db/src/db/repositories/_mappers.py`
  - Implement `date_to_iso(value: date) -> str` (`value.isoformat()`) and `iso_to_date(value: str) -> date` (`date.fromisoformat`); raise `ValueError` including the offending value on bad input
  - Implement `card_to_model` / `model_to_card`, `expense_to_model` / `model_to_expense`, `installment_to_model` / `model_to_installment`, `payment_to_model` / `model_to_payment`
  - `installment`/`payment` mappers convert `date` ↔ ISO string via the helpers above
  - Import domain dataclasses from `core.domain` and models from `db.models`
  - _Requirements: 2.3, 6.1, 6.2, 7.1, 7.2, 8.1, 8.2, 9.1_

- [x] 2. Implement the simple id-based repositories
  - [x] 2.1 Implement `PersonRepository`
    - Create `packages/db/src/db/repositories/person.py`
    - Constructor takes a `Session`; `add(name) -> int` inserts and flushes, returning the generated id; `get(person_id) -> str | None` returns the name; `list_all() -> list[str]` returns every name
    - _Requirements: 2.1, 2.2, 2.3, 3.1, 3.2, 3.3_

  - [x] 2.2 Implement `CategoryRepository`
    - Create `packages/db/src/db/repositories/category.py`
    - `add(name, requires_debtor: bool) -> int` stores `requires_debtor` as INTEGER 1/0; `requires_debtor(category_id) -> bool` reads the row and returns `value == 1`
    - _Requirements: 2.1, 2.3, 4.1, 4.2, 4.3, 4.4_

  - [x] 2.3 Implement `PaymentMethodRepository`
    - Create `packages/db/src/db/repositories/payment_method.py`
    - `add(name, type) -> int` inserts a payment_method row and returns the generated id
    - _Requirements: 2.1, 2.3, 5.1_

- [x] 3. Implement the dataclass-based repositories
  - [x] 3.1 Implement `CardRepository`
    - Create `packages/db/src/db/repositories/card.py`
    - `add(card: Card) -> Card` returns a Card with populated id; `get(card_id) -> Card | None` returns a domain Card or None
    - Uses `_mappers.card_to_model` / `model_to_card`
    - _Requirements: 2.1, 2.3, 6.1, 6.2, 6.3_

  - [x] 3.2 Implement `ExpenseRepository`
    - Create `packages/db/src/db/repositories/expense.py`
    - `add(expense: Expense) -> Expense` (id populated); `get(expense_id) -> Expense | None`; `list_by_period(year, month) -> list[Expense]` filtering `ref_year`/`ref_month`
    - Preserves `group_id` and `debtor_id` through the round-trip
    - _Requirements: 2.1, 2.3, 7.1, 7.2, 7.3, 7.4, 7.5_

  - [x] 3.3 Implement `InstallmentRepository`
    - Create `packages/db/src/db/repositories/installment.py`
    - `add(installment: Installment) -> Installment` (stores ISO due_date, id populated); `get(installment_id) -> Installment | None` (due_date back as `date`); `list_by_expense(expense_id) -> list[Installment]`
    - _Requirements: 2.1, 2.3, 8.1, 8.2, 8.3_

  - [x] 3.4 Implement `PaymentRepository`
    - Create `packages/db/src/db/repositories/payment.py`
    - `add(payment: Payment) -> Payment` (stores ISO date, id populated); `total_paid_for_installment(installment_id) -> int` using `func.coalesce(func.sum(...), 0)`; `list_by_installment(installment_id) -> list[Payment]`
    - _Requirements: 2.1, 2.3, 9.1, 9.2, 9.3, 9.4_

- [x] 4. Create the package `__init__.py` re-exporting all seven repositories
  - Create `packages/db/src/db/repositories/__init__.py` importing and re-exporting `PersonRepository`, `CategoryRepository`, `PaymentMethodRepository`, `CardRepository`, `ExpenseRepository`, `InstallmentRepository`, `PaymentRepository`
  - Verify no Qt import exists anywhere in `db`
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 10.3_

- [x] 5. Checkpoint — db repository tests green
  - Run `uv run pytest tests/db` and ensure all 29 db tests (migration + models + repositories) pass
  - _Requirements: 1.4, 10.1_

- [x] 6. Bump `db` package version and refresh lockfile
  - Update `packages/db/pyproject.toml` version from `0.1.0` to `0.2.0` (MINOR — new repositories module)
  - Run `uv lock` so `uv.lock` reflects the new version; include it in the same commit
  - _Requirements: 10.2_

- [x] 7. Final checkpoint — full suite green
  - Run `uv run pytest` from the workspace root; ensure the entire suite (core + db) passes with zero failures and no test file was modified
  - _Requirements: 10.1, 10.2_

---

## Notes

- Testes NÃO devem ser alterados — a fase green só adiciona código de produção.
- Cada task referencia os requisitos que satisfaz, para rastreabilidade.
- Checkpoints validam incrementalmente após cada fase.
- `_mappers.py` concentra a conversão de datas e bools, evitando duplicação entre repositories.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2.1", "2.2", "2.3", "3.1", "3.2", "3.3", "3.4"] },
    { "id": 2, "tasks": ["4"] },
    { "id": 3, "tasks": ["5"] },
    { "id": 4, "tasks": ["6"] },
    { "id": 5, "tasks": ["7"] }
  ]
}
```
