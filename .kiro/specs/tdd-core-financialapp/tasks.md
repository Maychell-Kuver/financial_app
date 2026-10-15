# Implementation Plan: tdd-core-financialapp

## Overview

TDD outside-in implementation of the `core` package: scaffolding first, then domain entities,
then each service with its happy path, then edge cases and property-based tests, then the
end-to-end canonical scenario. Every task ends with `uv run pytest` passing green.

---

## Tasks

- [x] 1. Scaffold UV monorepo and verify pytest discovers zero tests
  - Create root `pyproject.toml` with `[tool.uv.workspace]` declaring `members = ["packages/core"]`
  - Add `[tool.pytest.ini_options]` to root `pyproject.toml` with `testpaths = ["tests"]` and `pythonpath = ["packages/core/src"]`
  - Create `packages/core/pyproject.toml`: `name = "core"`, `requires-python = ">=3.13"`, `hatchling` build backend, `packages = ["src/core"]`, dev deps `pytest>=8.0` and `hypothesis>=6.100`
  - Create directory tree: `packages/core/src/core/domain/`, `packages/core/src/core/services/`, `tests/core/`
  - Add `__init__.py` to each package level: `packages/core/src/core/__init__.py`, `packages/core/src/core/domain/__init__.py`, `packages/core/src/core/services/__init__.py`
  - Create empty `tests/__init__.py`, `tests/core/__init__.py`, and `tests/conftest.py` with a placeholder comment
  - Verify: `uv run pytest --collect-only` exits with code 0 and reports 0 tests
  - _Requirements: 1.1, 1.2, 1.3, 1.4_

- [x] 2. Implement domain entities and conftest factories
  - [x] 2.1 Create the four domain entity dataclasses
    - Write `packages/core/src/core/domain/installment.py` with `Installment` dataclass (fields: `expense_id: int`, `number: int`, `amount: int`, `due_date: date`, `id: int | None = None`)
    - Write `packages/core/src/core/domain/payment.py` with `Payment` dataclass (fields: `installment_id: int`, `date: date`, `amount: int`, `id: int | None = None`)
    - Write `packages/core/src/core/domain/expense.py` with `Expense` dataclass (all fields from `expense` table: `name: str`, `total_amount: int`, `ref_month: int`, `ref_year: int`, `person_id: int`, `category_id: int`, `payment_method_id: int`, `total_installments: int`, plus optional fields defaulting to `None`)
    - Write `packages/core/src/core/domain/card.py` with `Card` dataclass (fields: `payment_method_id: int`, `nickname: str`, `bank: str`, `closing_day: int`, `due_day: int`, `id: int | None = None`)
    - Write `packages/core/src/core/domain/__init__.py` re-exporting all four classes
    - _Requirements: 2.1, 2.2, 2.3, 2.4_

  - [x] 2.2 Write domain entity smoke tests and isolation check
    - Write `tests/core/test_domain.py` — instantiate each entity via factory, assert field types and default values, verify `id` defaults to `None`
    - Add `test_no_forbidden_imports` using `subprocess.run` to assert `grep -r "import sqlalchemy\|import PySide6\|import PyQt" packages/core/src/` returns empty output
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5_

  - [x] 2.3 Populate conftest factories
    - Replace placeholder in `tests/conftest.py` with `make_installment()`, `make_payment()`, `make_expense()`, and `make_card()` factory functions matching the defaults defined in the design document
    - _Requirements: 1.5_

- [x] 3. Checkpoint — Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 4. Implement InstallmentStatusService — happy path
  - [x] 4.1 Write `installment_status.py` with core logic
    - Create `packages/core/src/core/services/installment_status.py`
    - Implement `_validate_amounts(installment, payments)` — raises `ValueError` if any amount is outside `[1, 999_999_999]` with message including offending value and accepted range
    - Implement `is_paid(installment, payments) -> bool` — returns `True` when `SUM(payments) >= installment.amount`
    - Implement `outstanding_balance(installment, payments) -> int` — returns `max(0, installment.amount - SUM(payments))`
    - Both public functions call `_validate_amounts` before any calculation
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5_

  - [x] 4.2 Write happy-path unit tests for InstallmentStatusService
    - Write `tests/core/test_installment_status.py` with:
      - `test_single_payment_fully_pays_installment`
      - `test_no_payments_is_open`
      - `test_exact_payment_is_paid`
    - _Requirements: 3.1, 3.2, 3.3_

- [x] 5. Implement DueDateService — credit card path
  - [x] 5.1 Write `due_date.py` with credit card logic and internal helpers
    - Create `packages/core/src/core/services/due_date.py`
    - Implement `_last_day_of_month(year, month) -> int` using `calendar.monthrange`
    - Implement `_clamp_day(day, year, month) -> int` returning `min(day, _last_day_of_month(year, month))`
    - Implement `_advance_month(year, month, months) -> tuple[int, int]` — advances `months` months without touching the day (avoids re-clamping ambiguity)
    - Implement `_validate_due_date_args(ref_month, total_installments, due_day)` — raises `ValueError` with offending arg name, value, and accepted range
    - Implement `calculate_due_dates(ref_month, ref_year, total_installments, card) -> list[date]` — first due date is the month following `ref_month`, day clamped to `card.due_day`; each subsequent installment advances by 1 month
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.7_

  - [x] 5.2 Write credit card due date unit tests
    - Write `tests/core/test_due_date.py` with:
      - `test_credit_card_single_installment_september` → `date(2026, 10, 10)`
      - `test_credit_card_12_installments_september` → parcela 1 = `2026-10-10`, parcela 12 = `2027-09-10`
      - `test_credit_card_single_installment_december_rolls_to_january` → `date(2027, 1, due_day)`
    - _Requirements: 4.1, 4.2, 4.3_

- [x] 6. Implement ExpenseSplitService — equal split
  - [x] 6.1 Write `expense_split.py` with equal-split logic
    - Create `packages/core/src/core/services/expense_split.py`
    - Implement `_generate_group_id() -> int` using `uuid.uuid4().int & 0x7FFF_FFFF`
    - Implement `_build_expense_part(base, debtor_id, amount, group_id) -> Expense` — copies shared fields from `base`; if `base.group_id` is already set, reuse it
    - Implement `_validate_split_args(debtor_ids, total_amount)` — raises `ValueError` if `debtor_ids` is empty or `total_amount <= 0`
    - Implement `split_expense(base_expense, debtor_ids, total_amount) -> list[Expense]` — equal split; integer remainder goes to first part; first expense has `debtor_id=None`
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6_

  - [x] 6.2 Write equal-split unit tests
    - Write `tests/core/test_split.py` with:
      - `test_split_two_people_equal` — 50000 ÷ 2 → `[25000, 25000]`
      - `test_split_three_people_remainder_goes_to_first` — 50000 ÷ 3 → `[16668, 16666, 16666]`
      - `test_split_preserves_group_id` — all returned expenses share the same non-`None` `group_id`
      - `test_split_sets_debtor_id_correctly` — first is `None`, rest match `debtor_ids`
    - _Requirements: 6.1, 6.2, 6.3, 6.4_

- [x] 7. Checkpoint — Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 8. Extend InstallmentStatusService — edge cases and property tests
  - [x] 8.1 Add edge-case and validation tests to `test_installment_status.py`
    - Add:
      - `test_partial_payment_is_open`
      - `test_two_partial_payments_sum_to_full`
      - `test_overpayment_is_paid`
      - `test_outstanding_balance_no_payments`
      - `test_outstanding_balance_clamps_to_zero_on_overpayment`
      - `test_invalid_installment_amount_raises` — verifies `ValueError` message contains offending value and range
      - `test_invalid_payment_amount_raises` — verifies `ValueError` message contains offending value and range
    - _Requirements: 3.4, 3.5, 3.6, 3.7_

  - [x] 8.2 Write property test for `outstanding_balance` never-negative invariant
    - **Property 2: `outstanding_balance` is never negative**
    - **Validates: Requirements 3.4, 3.5**
    - Use Hypothesis `st.integers(min_value=1, max_value=999_999_999)` for amounts, `st.lists` for payments, `@settings(max_examples=200)`
    - Annotate with `# Feature: tdd-core-financialapp, Property 2: outstanding_balance is never negative`
    - _Requirements: 3.4, 3.5_

  - [x] 8.3 Write property test for `is_paid` ↔ `outstanding_balance == 0` consistency invariant
    - **Property 1: `is_paid` ↔ `outstanding_balance == 0`**
    - **Validates: Requirements 3.8**
    - Use same Hypothesis strategies as Property 2; assert `is_paid(i, p) == (outstanding_balance(i, p) == 0)`
    - Annotate with `# Feature: tdd-core-financialapp, Property 1: is_paid ↔ outstanding_balance == 0`
    - _Requirements: 3.8_

- [x] 9. Extend DueDateService — edge cases, non-credit paths, and property tests
  - [x] 9.1 Add `due_date_for_boleto` and `due_date_for_cash_or_pix_or_debit` to `due_date.py`
    - Implement `due_date_for_boleto(user_provided_date: date) -> date` — returns `user_provided_date` unchanged; raises `ValueError` if it is `None` or not a `date` object (message includes offending value and expected type)
    - Implement `due_date_for_cash_or_pix_or_debit(purchase_date: date | None, user_provided_date: date | None) -> date` — returns `purchase_date` if non-`None`, else `user_provided_date`; raises `ValueError` if both are `None`
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_

  - [x] 9.2 Write edge-case and non-credit unit tests for DueDateService
    - Extend `tests/core/test_due_date.py` with:
      - `test_boleto_returns_user_date`
      - `test_boleto_raises_on_none`
      - `test_pix_uses_purchase_date`
      - `test_debit_falls_back_to_user_date_when_no_purchase_date`
      - `test_debit_raises_when_both_dates_missing`
      - `test_credit_card_november_plus_3_installments_rolls_year` → `date(2026,12,due_day)`, `date(2027,1,due_day)`, `date(2027,2,due_day)`
      - `test_due_day_31_clamps_in_february`
      - `test_invalid_ref_month_raises`
    - _Requirements: 4.4, 4.7, 5.1, 5.2, 5.3, 5.4, 5.5_

  - [x] 9.3 Write property test for due date list length invariant
    - **Property 3: `len(calculate_due_dates(...))` equals `total_installments`**
    - **Validates: Requirements 4.6**
    - Annotate with `# Feature: tdd-core-financialapp, Property 3: list length == total_installments`
    - _Requirements: 4.6_

  - [x] 9.4 Write property test for all due dates strictly after ref month start
    - **Property 4: Every due date is strictly after `date(ref_year, ref_month, 1)`**
    - **Validates: Requirements 4.5**
    - Annotate with `# Feature: tdd-core-financialapp, Property 4: all due dates strictly after ref month start`
    - _Requirements: 4.5_

  - [x] 9.5 Write property test for boleto identity invariant
    - **Property 5: `due_date_for_boleto(d)` returns `d` unchanged**
    - **Validates: Requirements 5.6**
    - Use `st.dates()` from Hypothesis
    - Annotate with `# Feature: tdd-core-financialapp, Property 5: boleto identity`
    - _Requirements: 5.6_

- [x] 10. Extend ExpenseSplitService — unequal split, validation errors, and property tests
  - [x] 10.1 Add `split_expense_unequal` and `_validate_unequal_parts` to `expense_split.py`
    - Implement `_validate_unequal_parts(parts, expected_total)` — raises `ValueError` if `parts` is empty, any amount ≤ 0, or `sum(amounts) != expected_total` (message includes received sum, expected total, and difference)
    - Implement `split_expense_unequal(base_expense, parts) -> list[Expense]` — one `Expense` per `(debtor_id, amount)` entry preserving order; calls `_validate_unequal_parts`; group_id reuse logic same as `split_expense`
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7_

  - [x] 10.2 Write unequal-split and validation unit tests
    - Extend `tests/core/test_split.py` with:
      - `test_unequal_split_custom_amounts`
      - `test_unequal_split_raises_if_sum_mismatch`
      - `test_unequal_split_raises_if_parts_empty`
      - `test_unequal_split_raises_if_amount_nonpositive`
      - `test_split_single_person_no_debtor` — `debtor_ids=[]` raises `ValueError`
    - _Requirements: 7.1, 7.2, 7.4, 7.5, 7.6, 7.7_

  - [x] 10.3 Write property test for equal-split sum invariant
    - **Property 6: sum of all parts equals `total_amount`**
    - **Validates: Requirements 6.7**
    - Annotate with `# Feature: tdd-core-financialapp, Property 6: equal split sum invariant`
    - _Requirements: 6.7_

  - [x] 10.4 Write property test for equal-split group invariant
    - **Property 7: every returned `Expense` shares the same non-`None` `group_id`**
    - **Validates: Requirements 6.8**
    - Annotate with `# Feature: tdd-core-financialapp, Property 7: equal split group invariant`
    - _Requirements: 6.8_

  - [x] 10.5 Write property test for unequal-split sum invariant
    - **Property 8: sum of returned `total_amount` values equals `base_expense.total_amount`**
    - **Validates: Requirements 7.8**
    - Use a Hypothesis strategy that generates a non-empty list of positive integers and constructs `parts` tuples where amounts sum to `base_expense.total_amount`
    - Annotate with `# Feature: tdd-core-financialapp, Property 8: unequal split sum invariant`
    - _Requirements: 7.8_

- [x] 11. Checkpoint — Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 12. Implement end-to-end canonical acceptance test
  - [x] 12.1 Write `tests/core/test_acceptance.py` covering the full "Airbnb Chalé" scenario
    - `test_airbnb_split_produces_two_expenses_with_correct_amounts` — `split_expense(base, [2], 50000)` returns 2 expenses each with `total_amount=25000` and the same non-`None` `group_id`
    - `test_airbnb_split_due_dates` — `calculate_due_dates(9, 2026, 1, card)` with `due_day=10` returns `[date(2026, 10, 10)]`
    - `test_airbnb_sueli_paid_in_two_steps` — Sueli's installment (amount=25000) receives payments of 10000 and 15000; `is_paid=True`, `outstanding_balance=0`
    - `test_airbnb_pai_still_owes` — Pai's installment (amount=25000) receives no payments; `is_paid=False`, `outstanding_balance=25000`
    - `test_12_installments_full_calendar` — `calculate_due_dates(9, 2026, 12, card)` with `due_day=10` returns parcela 1 = `date(2026, 10, 10)`, parcela 12 = `date(2027, 9, 10)`
    - Verify: `uv run pytest tests/ -v` — all 25+ tests across all files pass
    - _Requirements: 8.1, 8.2, 8.3, 8.4_

- [x] 13. Final checkpoint — Full suite green
  - Ensure all tests pass, ask the user if questions arise.

---

## Notes

- Tasks marked with `*` are optional and can be skipped for a faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation after each major phase
- Property tests use Hypothesis with `@settings(max_examples=200)` and `--hypothesis-seed=0` in CI
- Unit tests and property tests are complementary — unit tests cover named examples, property tests cover universal invariants
- Run command: `uv run pytest` from workspace root; add `-x` flag to stop on first failure during TDD (`uv run pytest -x`)

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2.1"] },
    { "id": 2, "tasks": ["2.2", "2.3"] },
    { "id": 3, "tasks": ["4.1", "5.1", "6.1"] },
    { "id": 4, "tasks": ["4.2", "5.2", "6.2"] },
    { "id": 5, "tasks": ["8.1", "9.1", "10.1"] },
    { "id": 6, "tasks": ["8.2", "8.3", "9.2", "10.2"] },
    { "id": 7, "tasks": ["9.3", "9.4", "9.5", "10.3", "10.4", "10.5"] },
    { "id": 8, "tasks": ["12.1"] }
  ]
}
```
