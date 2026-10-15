# Requirements Document

## Introduction

Este documento especifica os requisitos para a camada de **repositories** do pacote `db` do
FinancialApp. Os repositories implementam a persistência SQLite das entidades de domínio
definidas no pacote `core`, traduzindo entre as dataclasses puras de `core.domain` e os
models SQLAlchemy de `db.models`.

Esta é a **fase green** de um ciclo TDD: os testes já existem em `tests/db/test_repositories.py`
(fase red, falhando no import de `db.repositories`) e definem o contrato. O objetivo é
implementar os repositories até que os 18 testes fiquem verdes, sem alterar os testes.

O `core` nunca importa SQLAlchemy — a fronteira de conversão (dataclass ↔ model) mora
exclusivamente no `db`. Cada repository recebe uma `Session` por injeção de dependência.
Valores monetários em centavos (INTEGER); datas de domínio são objetos `date` convertidos
de/para strings ISO (`YYYY-MM-DD`) no banco.

## Glossary

- **Repository**: classe em `db.repositories` que encapsula operações de persistência de uma entidade.
- **Domain dataclass**: entidade pura de `core.domain` (`Expense`, `Installment`, `Payment`, `Card`).
- **Model**: entidade SQLAlchemy de `db.models` mapeada para uma tabela.
- **Session**: `sqlalchemy.orm.Session` injetada no construtor do repository.
- **Centavos**: unidade monetária interna (INTEGER); conversão para reais só na exibição.
- **ISO date**: data no formato `YYYY-MM-DD` armazenada como TEXT no banco.
- **ref_month / ref_year**: mês e ano de competência de um `Expense`.
- **total_paid**: soma dos `amount` de todos os `Payment` de uma `Installment`.

---

## Requirements

### Requirement 1: Pacote `db.repositories` importável

**User Story:** As a developer, I want a `db.repositories` package exposing all seven repositories, so that the application and tests can import them from a single, predictable location.

#### Acceptance Criteria

1. THE `db` Package SHALL expose a `db.repositories` module importable without `ModuleNotFoundError`.
2. THE `db.repositories` module SHALL re-export seven classes: `PersonRepository`, `CategoryRepository`, `PaymentMethodRepository`, `CardRepository`, `ExpenseRepository`, `InstallmentRepository`, and `PaymentRepository`.
3. THE `db.repositories` module SHALL NOT import any module from `PySide6`, `PyQt5`, or any Qt binding.
4. WHEN `uv run pytest tests/db` is executed, THE Test Runner SHALL collect `tests/db/test_repositories.py` without raising `ImportError` during collection.

---

### Requirement 2: Injeção de dependência da sessão

**User Story:** As a developer, I want every repository to receive its Session via the constructor, so that the database connection is injected rather than imported globally and tests can supply an in-memory session.

#### Acceptance Criteria

1. THE Each Repository SHALL accept a `sqlalchemy.orm.Session` as its single constructor argument.
2. THE Each Repository SHALL NOT create its own engine or session internally — the session is always supplied by the caller.
3. WHEN a repository method persists a row, THE Repository SHALL flush the session so server-generated primary keys are populated, without committing the transaction (commit is the caller's responsibility).

---

### Requirement 3: PersonRepository

**User Story:** As a developer, I want to persist and read people, so that expenses can reference a responsible person and debtors.

#### Acceptance Criteria

1. WHEN `add(name)` is called, THE `PersonRepository` SHALL insert a `person` row and return its generated `id` as an `int`.
2. WHEN `get(person_id)` is called for an existing person, THE `PersonRepository` SHALL return that person's `name` as a `str`.
3. WHEN `list_all()` is called, THE `PersonRepository` SHALL return the `name` of every persisted person.

---

### Requirement 4: CategoryRepository

**User Story:** As a developer, I want to persist categories with their requires_debtor flag, so that the UI can decide whether to show the debtor field.

#### Acceptance Criteria

1. WHEN `add(name, requires_debtor)` is called, THE `CategoryRepository` SHALL insert a `category` row and return its generated `id` as an `int`.
2. WHEN `add(name, requires_debtor=True)` persists a category and `requires_debtor(category_id)` is later called, THE `CategoryRepository` SHALL return `True`.
3. WHEN `add(name, requires_debtor=False)` persists a category and `requires_debtor(category_id)` is later called, THE `CategoryRepository` SHALL return `False`.
4. THE `CategoryRepository` SHALL store `requires_debtor` as the INTEGER values `1` (True) or `0` (False) to match the schema, and expose it to callers as a Python `bool`.

---

### Requirement 5: PaymentMethodRepository

**User Story:** As a developer, I want to persist payment methods, so that expenses and cards can reference them.

#### Acceptance Criteria

1. WHEN `add(name, type)` is called with `type` in {`cash`, `pix`, `boleto`, `card`}, THE `PaymentMethodRepository` SHALL insert a `payment_method` row and return its generated `id` as an `int`.

---

### Requirement 6: CardRepository

**User Story:** As a developer, I want to persist and read cards as domain Card objects, so that due date calculation can use closing_day and due_day.

#### Acceptance Criteria

1. WHEN `add(card)` is called with a `core.domain.Card`, THE `CardRepository` SHALL insert a `card` row and return a `Card` whose `id` is populated (non-`None`).
2. WHEN `get(card_id)` is called for an existing card, THE `CardRepository` SHALL return a `core.domain.Card` with all fields (`nickname`, `bank`, `closing_day`, `due_day`, `payment_method_id`, `id`) populated from the stored row.
3. WHEN `get(card_id)` is called for a non-existent `card_id`, THE `CardRepository` SHALL return `None`.

---

### Requirement 7: ExpenseRepository

**User Story:** As a developer, I want to persist and query expenses as domain Expense objects, so that the application can record purchases and list them by period.

#### Acceptance Criteria

1. WHEN `add(expense)` is called with a `core.domain.Expense`, THE `ExpenseRepository` SHALL insert an `expense` row and return an `Expense` whose `id` is populated (non-`None`).
2. WHEN `get(expense_id)` is called for an existing expense, THE `ExpenseRepository` SHALL return a `core.domain.Expense` preserving `name`, `total_amount`, `ref_month`, `ref_year`, `person_id`, `category_id`, `payment_method_id`, and `total_installments`.
3. WHEN `get(expense_id)` persists an expense that had a non-`None` `group_id` and `debtor_id`, THE `ExpenseRepository` SHALL return those exact values on the retrieved `Expense`.
4. WHEN `list_by_period(year, month)` is called, THE `ExpenseRepository` SHALL return only the `Expense` objects whose `ref_year == year` and `ref_month == month`.
5. WHEN `get(expense_id)` is called for a non-existent `expense_id`, THE `ExpenseRepository` SHALL return `None`.

---

### Requirement 8: InstallmentRepository

**User Story:** As a developer, I want to persist installments with ISO date conversion, so that due dates round-trip correctly between the domain and the database.

#### Acceptance Criteria

1. WHEN `add(installment)` is called with a `core.domain.Installment`, THE `InstallmentRepository` SHALL insert an `installment` row (storing `due_date` as an ISO `YYYY-MM-DD` string) and return an `Installment` whose `id` is populated.
2. WHEN `get(installment_id)` is called for an existing installment, THE `InstallmentRepository` SHALL return a `core.domain.Installment` whose `due_date` is a Python `date` object equal to the originally stored date.
3. WHEN `list_by_expense(expense_id)` is called, THE `InstallmentRepository` SHALL return every `Installment` belonging to that `expense_id`.

---

### Requirement 9: PaymentRepository

**User Story:** As a developer, I want to persist payments and compute the total paid per installment, so that installment settlement status can be derived.

#### Acceptance Criteria

1. WHEN `add(payment)` is called with a `core.domain.Payment`, THE `PaymentRepository` SHALL insert a `payment` row (storing `date` as an ISO string) and return a `Payment` whose `id` is populated.
2. WHEN `total_paid_for_installment(installment_id)` is called and one or more payments exist, THE `PaymentRepository` SHALL return the integer sum of their `amount` values in centavos.
3. WHEN `total_paid_for_installment(installment_id)` is called and no payments exist for that installment, THE `PaymentRepository` SHALL return `0`.
4. WHEN `list_by_installment(installment_id)` is called, THE `PaymentRepository` SHALL return every `Payment` belonging to that `installment_id`.

---

### Requirement 10: Fase green sem alterar os testes

**User Story:** As a developer following TDD, I want the implementation to satisfy the pre-written tests without modifying them, so that the red-green cycle stays honest.

#### Acceptance Criteria

1. THE Implementation SHALL make all tests in `tests/db/test_repositories.py` pass without any change to that test file.
2. WHEN `uv run pytest` is executed from the workspace root, THE Full Test Suite (core + db) SHALL pass with zero failures.
3. THE Implementation SHALL keep the `db` package free of any import from `PySide6`, `PyQt5`, or any Qt binding.
