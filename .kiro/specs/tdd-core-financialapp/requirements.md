# Requirements Document

## Introduction

Este documento especifica os requisitos para a implementação do núcleo de domínio (`core`)
do FinancialApp usando TDD. O escopo abrange o scaffolding do monorepo UV, as entidades de
domínio puras (sem ORM, sem Qt) e três serviços de regras de negócio: cálculo de vencimento
de parcelas, divisão de gastos entre pessoas e verificação de status de pagamento de parcelas.

Todos os serviços devem ser testáveis com objetos Python puros, sem dependência de banco de
dados ou framework de UI. O projeto usa Python 3.13, pytest e UV monorepo com workspaces.

## Glossary

- **Core**: package `packages/core` — contém domínio e serviços; nunca importa SQLAlchemy nem Qt.
- **Installment**: parcela de um gasto; possui `amount` em centavos e `due_date`.
- **Payment**: registro de um pagamento (parcial ou total) de uma `Installment`.
- **Expense**: gasto central; representa uma compra ou conta lançada.
- **Card**: cartão de crédito/débito; possui `closing_day` e `due_day`.
- **DueDateService**: serviço que calcula datas de vencimento de parcelas.
- **InstallmentStatusService**: serviço que determina se uma parcela está quitada e calcula saldo devedor.
- **ExpenseSplitService**: serviço que divide um gasto entre N pessoas, gerando `Expense` irmãos.
- **group_id**: identificador que agrupa `Expense` irmãos gerados por uma divisão.
- **debtor_id**: FK para `person`; `None` indica que a parte pertence ao próprio responsável.
- **ref_month / ref_year**: mês e ano de competência do gasto (informado pelo usuário; independe do `due_date`).
- **due_day**: dia do mês em que a fatura do cartão vence (campo de `Card`).
- **Centavos**: unidade monetária interna; `R$ 42,50` = `4250` (INTEGER). Conversão para reais ocorre apenas na exibição.

---

## Requirements

### Requirement 1: Scaffolding do Monorepo UV

**User Story:** As a developer, I want a fully configured UV monorepo with workspaces, so that all packages share dependencies consistently and `pytest` runs with a single command.

#### Acceptance Criteria

1. THE Monorepo SHALL contain a root `pyproject.toml` declaring `packages/core` as a UV workspace member.
2. THE Core Package SHALL contain its own `pyproject.toml` declaring `pytest` and `hypothesis` as dev dependencies.
3. THE Core Package SHALL expose its source code under `packages/core/src/core/` following the `src` layout convention.
4. WHEN `uv run pytest` is executed from the workspace root, THE Test Runner SHALL exit with code 0 and discover all test files under `tests/core/` without raising `ModuleNotFoundError` or `ImportError` during collection or execution.
5. THE `conftest.py` at `tests/conftest.py` SHALL expose four factory functions: `make_installment()`, `make_payment()`, `make_expense()`, and `make_card()`, each returning an instance of its corresponding domain class with non-`None` values for all required fields, overridable via keyword argument.

---

### Requirement 2: Entidades de Domínio Puras

**User Story:** As a developer, I want typed, ORM-free domain entities, so that business rules can be tested without database setup.

#### Acceptance Criteria

1. THE `Installment` Entity SHALL be a dataclass or named type with fields: `expense_id: int`, `number: int` (≥ 1), `amount: int` (≥ 1, in centavos), `due_date: date`, and `id: int | None` defaulting to `None`.
2. THE `Payment` Entity SHALL be a dataclass or named type with fields: `installment_id: int`, `date: date`, `amount: int`, and `id: int | None` defaulting to `None`.
3. THE `Expense` Entity SHALL be a dataclass or named type containing all fields mapped from the `expense` table: `id: int | None`, `group_id: int | None`, `name: str` (non-empty), `total_amount: int` (≥ 1, in centavos), `purchase_date: date | None`, `ref_month: int` (1–12), `ref_year: int` (≥ 2000), `person_id: int`, `debtor_id: int | None`, `category_id: int`, `payment_method_id: int`, `modality: Literal["credit", "debit"] | None`, and `total_installments: int` (≥ 1).
4. THE `Card` Entity SHALL be a dataclass or named type with fields: `id: int | None`, `payment_method_id: int`, `nickname: str` (non-empty), `bank: str` (non-empty), `closing_day: int` (1–31), and `due_day: int` (1–31).
5. THE Core Package source tree SHALL contain no static import of any module from `sqlalchemy`, `PySide6`, `PyQt5`, or any Qt binding — verified by running `grep -r "import sqlalchemy\|import PySide6\|import PyQt" packages/core/src/` and asserting the output is empty.

---

### Requirement 3: Status de Pagamento de Parcela

**User Story:** As a developer, I want a service to check if an installment is paid and calculate its outstanding balance, so that the UI and reports can correctly reflect payment state.

#### Acceptance Criteria

1. WHEN `is_paid(installment, payments)` is called and `SUM(p.amount for p in payments) >= installment.amount`, THE `InstallmentStatusService` SHALL return `True`.
2. WHEN `is_paid(installment, payments)` is called and `SUM(p.amount for p in payments) < installment.amount`, THE `InstallmentStatusService` SHALL return `False`.
3. WHEN `is_paid(installment, [])` is called with an empty payment list, THE `InstallmentStatusService` SHALL return `False`.
4. WHEN `outstanding_balance(installment, payments)` is called, THE `InstallmentStatusService` SHALL return `max(0, installment.amount - SUM(p.amount for p in payments))`.
5. WHEN the total paid exceeds `installment.amount` (overpayment), THE `InstallmentStatusService` SHALL return `0` for `outstanding_balance` — the result is never negative.
6. IF `is_paid` or `outstanding_balance` is called with any `Payment` object whose `amount` is outside the range [1, 999_999_999] centavos, THEN THE `InstallmentStatusService` SHALL raise a `ValueError` with a message that includes the offending `amount` value and the accepted range `[1, 999_999_999]`.
7. IF `is_paid` or `outstanding_balance` is called with an `Installment` whose `amount` is outside the range [1, 999_999_999] centavos, THEN THE `InstallmentStatusService` SHALL raise a `ValueError` with a message that includes the offending `amount` value and the accepted range `[1, 999_999_999]`.
8. THE `InstallmentStatusService` SHALL maintain the consistency invariant: for any `Installment` with `amount` in [1, 999_999_999] and any list of `Payment` objects with amounts in [1, 999_999_999], `is_paid` returns `True` if and only if `outstanding_balance` returns `0` — property-based test required.

---

### Requirement 4: Cálculo de Vencimento — Cartão de Crédito

**User Story:** As a developer, I want a service to calculate installment due dates for credit card purchases, so that the system can generate all future due dates automatically when a purchase is recorded.

#### Acceptance Criteria

1. WHEN `calculate_due_dates(ref_month, ref_year, total_installments, card)` is called for a single-installment (`total_installments=1`) credit purchase with `ref_month` between 1 and 11, THE `DueDateService` SHALL return a list with one `date` equal to `date(ref_year, ref_month + 1, min(card.due_day, last_day_of_month(ref_year, ref_month + 1)))`.
2. WHEN `calculate_due_dates` is called for a multi-installment purchase with `total_installments` between 2 and 48 (inclusive), THE `DueDateService` SHALL return a list of length `total_installments` where installment `n` (1-indexed) has `due_date` equal to installment 1's due date advanced by `(n - 1)` months, with the day clamped to `min(card.due_day, last_day_of_that_month)`.
3. WHEN `ref_month = 12` (December), THE `DueDateService` SHALL set installment 1's `due_date` to `date(ref_year + 1, 1, card.due_day)` — rolling over to January of the next year.
4. WHEN `calculate_due_dates` is called with `ref_month = 12` and `total_installments = 3`, THE `DueDateService` SHALL return due dates clamped to their respective month lengths in months January, February, and March of `ref_year + 1`.
5. THE `DueDateService` SHALL maintain the forward invariant: for any `ref_month` between 1 and 12, `ref_year` ≥ 2000, `total_installments` between 1 and 48, and `card.due_day` between 1 and 31, every `due_date` in the returned list SHALL be strictly after `date(ref_year, ref_month, 1)` — property-based test required.
6. THE `DueDateService` SHALL maintain the list-length invariant: for any valid inputs, the length of the returned list SHALL equal `total_installments` — property-based test required.
7. IF `calculate_due_dates` is called with `ref_month` outside [1, 12], `total_installments` outside [1, 48], or `card.due_day` outside [1, 31], THEN THE `DueDateService` SHALL raise a `ValueError` with a message that includes the offending argument name, the received value, and the accepted range.

---

### Requirement 5: Cálculo de Vencimento — Boleto, Pix, Dinheiro e Débito

**User Story:** As a developer, I want the due date service to handle non-credit-card payment methods, so that boleto, pix, cash, and debit transactions have correctly assigned due dates.

#### Acceptance Criteria

1. WHEN `due_date_for_boleto(user_provided_date)` is called with a non-`None` `date` object, THE `DueDateService` SHALL return that same `date` object unchanged.
2. IF `due_date_for_boleto(user_provided_date)` is called with `user_provided_date = None` or a value that is not a `date` object, THEN THE `DueDateService` SHALL raise a `ValueError` with a message identifying the offending value.
3. WHEN `due_date_for_cash_or_pix_or_debit(purchase_date, user_provided_date)` is called with a non-`None` `date` object as `purchase_date`, THE `DueDateService` SHALL return `purchase_date` regardless of the value of `user_provided_date`.
4. WHEN `due_date_for_cash_or_pix_or_debit(None, user_provided_date)` is called with `purchase_date = None` and `user_provided_date` is a non-`None` `date` object, THE `DueDateService` SHALL return `user_provided_date`.
5. IF `due_date_for_cash_or_pix_or_debit(None, None)` is called with both arguments `None`, THEN THE `DueDateService` SHALL raise a `ValueError` with a message identifying that both `purchase_date` and `user_provided_date` are absent.
6. THE `DueDateService` SHALL maintain the boleto identity invariant: for any non-`None` `date` input to `due_date_for_boleto`, the returned date SHALL equal the input date — property-based test required.

---

### Requirement 6: Divisão de Gasto em N Partes Iguais

**User Story:** As a developer, I want a service to split an expense equally among N people, so that shared purchases generate the correct sibling Expense objects with a common group_id.

#### Acceptance Criteria

1. WHEN `split_expense(base_expense, debtor_ids, total_amount)` is called with `N` debtor IDs where `N ≥ 1` and `total_amount` is a positive integer greater than zero, THE `ExpenseSplitService` SHALL return a list of `N + 1` `Expense` objects — one for the responsible person plus one per debtor.
2. WHEN `split_expense` returns sibling expenses, THE `ExpenseSplitService` SHALL assign the same non-`None` `group_id` to every returned `Expense`.
3. WHEN `split_expense` splits `total_amount` equally among `N + 1` parts, THE `ExpenseSplitService` SHALL assign `total_amount // (N + 1)` to each part except the first, and assign the first part the remainder: `total_amount - (total_amount // (N + 1)) * N`.
4. WHEN `split_expense` returns sibling expenses, THE `ExpenseSplitService` SHALL set `debtor_id = None` on the first `Expense` (responsible person's share), assign the corresponding `debtor_id` to each subsequent `Expense`, and copy `person_id`, `category_id`, `payment_method_id`, `ref_month`, and `ref_year` from `base_expense` to all returned `Expense` objects unchanged.
5. IF `split_expense` is called with an empty `debtor_ids` list, THEN THE `ExpenseSplitService` SHALL raise a `ValueError` with a message indicating that at least one debtor ID is required and including the received value `[]`.
6. IF `split_expense` is called with a `total_amount` that is less than or equal to zero, THEN THE `ExpenseSplitService` SHALL raise a `ValueError` with a message indicating that `total_amount` must be a positive integer and including the received value.
7. FOR ALL valid inputs, the sum of `total_amount` across all returned `Expense` objects SHALL equal the original `total_amount` (sum invariant — property-based test required).
8. FOR ALL valid inputs, every returned `Expense` SHALL share the same `group_id` and that `group_id` SHALL not be `None` (group invariant — property-based test required).

---

### Requirement 7: Divisão de Gasto em Partes Desiguais

**User Story:** As a developer, I want a service to split an expense with custom amounts per person, so that unequal cost sharing is supported.

#### Acceptance Criteria

1. WHEN `split_expense_unequal(base_expense, parts)` is called where `parts` is a non-empty list of `(debtor_id, amount)` tuples, THE `ExpenseSplitService` SHALL return one `Expense` per entry in `parts`, preserving the order.
2. WHEN `split_expense_unequal` is called, THE `ExpenseSplitService` SHALL set each `Expense.total_amount` to the corresponding `amount` from the `parts` tuple.
3. WHEN `split_expense_unequal` is called, THE `ExpenseSplitService` SHALL copy `person_id`, `category_id`, `payment_method_id`, `ref_month`, and `ref_year` from `base_expense` to all returned `Expense` objects unchanged.
4. WHEN `split_expense_unequal` is called, THE `ExpenseSplitService` SHALL set `debtor_id = None` on any `Expense` whose corresponding `parts` entry has `debtor_id = None`.
5. IF `split_expense_unequal` is called and `SUM(amount for _, amount in parts) != base_expense.total_amount`, THEN THE `ExpenseSplitService` SHALL raise a `ValueError` with a message that states the received sum, the expected total (`base_expense.total_amount`), and the difference.
6. IF `split_expense_unequal` is called with an empty `parts` list, THEN THE `ExpenseSplitService` SHALL raise a `ValueError` with a message indicating that at least one part is required and including the received value `[]`.
7. IF `split_expense_unequal` is called and any `amount` in `parts` is less than or equal to zero, THEN THE `ExpenseSplitService` SHALL raise a `ValueError` with a message that includes the offending amount value and specifies that each part must be a positive integer.
8. FOR ALL valid inputs to `split_expense_unequal`, the sum of `total_amount` across returned expenses SHALL equal `base_expense.total_amount` (sum invariant — property-based test required).

---

### Requirement 8: Cenário de Aceitação End-to-End

**User Story:** As a developer, I want an integration test covering the full canonical scenario, so that all three services are verified working together correctly.

#### Acceptance Criteria

1. WHEN `ExpenseSplitService.split_expense` is called with the canonical "Airbnb Chalé" base expense (total_amount=50000 centavos, ref_month=9, ref_year=2026) and `debtor_ids=[2]` (Pai), THE `ExpenseSplitService` SHALL return exactly 2 sibling `Expense` objects, each with `total_amount = 25000` and the same non-`None` `group_id`.
2. WHEN `DueDateService.calculate_due_dates(ref_month=9, ref_year=2026, total_installments=1, card)` is called with `card.due_day = 10`, THE `DueDateService` SHALL return a list containing exactly 1 element: `date(2026, 10, 10)`.
3. WHEN Sueli's installment (amount=25000) receives two payments of 10000 and 15000, THE `InstallmentStatusService` SHALL return `is_paid = True` and `outstanding_balance = 0`.
4. WHEN Pai's installment (amount=25000) receives no payments, THE `InstallmentStatusService` SHALL return `is_paid = False` and `outstanding_balance = 25000`.
