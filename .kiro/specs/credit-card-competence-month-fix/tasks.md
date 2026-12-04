# Implementation Plan

## Overview

Fixes the credit card competence month and due date. Strict TDD: baseline green (1), the whole new test suite written first (2 to 4), a RED checkpoint (5), then implementation in order: core, domain/model/mapper/repositories, migration 002, backup, migration 003, form, list, spec wording, versions, final checkpoint.

## Tasks

- [x] 1. Confirm the existing suite is green (baseline)
  - Run `uv run pytest` at the repository root before touching anything
  - **EXPECTED OUTCOME**: whole suite passes. If anything fails, stop and report; do not start the feature on a red baseline
  - Record the number of passing tests to compare at the RED checkpoint and at the end
  - _Requirements: 3.7_

- [x] 2. Write bug condition exploration tests (core schedule + listing + form + CardRef)
  - **Property 1: Bug Condition** - Credit schedule and competence follow the closing rules
  - **CRITICAL**: These tests MUST FAIL on unfixed code - failure confirms the bug exists
  - **DO NOT attempt to fix the tests or the code when they fail**
  - **GOAL**: Surface counterexamples that demonstrate the bug exists
  - **Scoped PBT Approach**: concrete failing cases first, then Hypothesis generalization
  - Create `tests/core/test_credit_schedule.py`:
    - Example: `calculate_credit_schedule(date(2026,11,10), 11, 2026, 1, 3, 11)` gives due 11/12/2026, competence 11/2026
    - Example: purchase 01/11/2026, closing 3, due 11 gives due 11/11/2026, competence November
    - Example: purchase 10/11/2026, closing 25, due 5, 3x gives due 05/12/2026, 05/01/2027, 05/02/2027 and competence 11/2026, 12/2026, 01/2027
    - Boundary `day == closing_day` (closes in the purchase month) and `day == closing_day + 1` (next month)
    - `due_day > closing_day` versus `due_day <= closing_day`, year rollover, February clamp (due_day=31, leap and non-leap year)
    - Missing `purchase_date` falls back to day 1 of `ref_month/ref_year`
    - Invalid `closing_day`, `due_day`, `total_installments`, `ref_month` raise `ValueError` whose message contains the offending value and the accepted range
    - **Hypothesis**: for any valid purchase date (2000..2100), closing_day 1..31, due_day 1..31, installments 1..48, the result equals the reference oracle from the design (Fix Checking pseudocode) and due dates strictly increase by one month
  - Create `tests/ui/test_credit_competence_flow.py`:
    - `ReferencesViewModel.cards()` returns the real `closing_day` in `CardRef`
    - Form preview: card closing 3 / due 11, purchase 01/11/2026 previews 11/11/2026 (unfixed code gives 11/12) and carries `reference_month/reference_year`
    - Integration: `ExpenseFormViewModel.save` for 10/11/2026 (closing 3, due 11) then `InstallmentListViewModel.rows_for_period(2026, 11)` shows it with due date 11/12/2026, and December does not show installment 1
  - Run `uv run pytest` on UNFIXED code
  - **EXPECTED OUTCOME**: new tests FAIL (this is correct - it proves the bug exists)
  - Document counterexamples (e.g., missing `calculate_credit_schedule`, missing `closing_day` in `CardRef`, 01/11/2026 purchase gets due 11/12)
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 2.1, 2.2, 2.3, 2.4, 2.6_

- [x] 3. Write preservation property tests (BEFORE implementing fix)
  - **Property 2: Preservation** - Non-credit behavior and existing contracts unchanged
  - **IMPORTANT**: Follow observation-first methodology
  - Observe on UNFIXED code: `calculate_due_dates`, `due_date_for_boleto`, `due_date_for_cash_or_pix_or_debit`, pix/boleto/cash/card-debit previews, `classify_installment_status`, `due_date_display`
  - Create `tests/ui/test_noncredit_preservation.py` and `tests/core/test_due_date_preservation.py`:
    - **Hypothesis**: for all non-credit configurations, preview due dates equal the original helpers (pinned from observed outputs)
    - Saved non-credit rows (pix, boleto, cash, card debit) have competence equal to the `due_date` month (assert via `list_by_reference_period` in task 4, here assert preview/domain level where possible)
    - Status (Pago, Pendente, Vencido) and the due date column still derive from `due_date`
    - Day clamping to the month length is unchanged
  - Existing `tests/core/test_due_date.py` stays untouched
  - Run on UNFIXED code
  - **EXPECTED OUTCOME**: preservation tests that exercise only existing behavior PASS (baseline). Assertions that depend on the new competence fields are written in task 4 and are RED
  - _Requirements: 3.1, 3.4, 3.5, 3.7_

- [x] 4. Write the remaining new tests (db, mapper, migrations, backup, desktop, expense list)
  - Write ALL tests below before any production code. Use named fake classes for external I/O, no inline stubs

  - [x] 4.1 Mapper and domain tests (`tests/db/test_installment_mapper_competence.py`)
    - `Installment` accepts `reference_month/reference_year` (default `None`)
    - `installment_to_model` keeps domain competence when present and derives it from `due_date` when `None`
    - `model_to_installment` fills both fields
    - _Requirements: 2.3, 3.1_

  - [x] 4.2 `InstallmentRepository.list_by_reference_period` tests (`tests/db/test_installment_reference_period.py`)
    - Filters by competence, not by due month (due 11/12/2026 with competence November appears in November only)
    - Orders by `due_date` then `number`; empty period returns `[]`
    - Non-credit row saved without competence gets competence equal to the due month
    - `list_by_due_period` keeps working (existing tests untouched)
    - _Requirements: 2.3, 3.1, 3.4_

  - [x] 4.3 `CardRepository.list_all` contract test (`tests/db/test_card_list_all_closing_day.py`)
    - Returns `(id, nickname, payment_method_id, due_day, closing_day)`
    - Write this contract test BEFORE touching existing tests that build `CardRef` positionally or assert the 4-tuple. Later setup adjustments are limited to setup, never assertions
    - _Requirements: 1.4, 2.4_

  - [x] 4.4 Migration 002 tests (`tests/db/test_migration_002.py`)
    - Upgrade a database built at revision 001 with installments; columns exist, backfill equals due month and year, NOT NULL, index `idx_installment_reference` present
    - Downgrade drops index and columns
    - _Requirements: 2.5_

  - [x] 4.5 Migration 003 tests (`tests/db/test_migration_003.py`)
    - Credit expense with `purchase_date` is recalculated (due date and competence) against fixed expected values, pinning the rule independently of `core`
    - Pix, boleto, cash, debit and credit without `purchase_date` keep their stored `due_date` (competence from 002 only)
    - Installment ids and `payment.installment_id` are identical before and after
    - Running 003 a second time yields identical data (idempotence); rows with `number > total_installments` or missing card are skipped and logged with ids
    - **Hypothesis**: for generated credit installment sets, applying 003 twice equals applying once, and the id set is unchanged
    - Downgrade of 003 is a no-op
    - _Requirements: 2.5, 3.2, 3.3, 3.6_

  - [x] 4.6 Backup tests (`tests/db/test_backup_before_migrations.py`)
    - Pending revisions: creates `<dbname>.bak-YYYYMMDD-HHMMSS` in the same directory and logs structured JSON with `source`, `backup`, `from_revision`, `to_revision`
    - Database already at head: returns `None`, no file
    - Fresh install (no file) and in-memory URL: returns `None`
    - Copy failure aborts: `run_migrations` raises and no migration is applied
    - `run_migrations` signature unchanged
    - Backup content opens as a valid SQLite database with the pre-migration data
    - _Requirements: 2.5_

  - [x] 4.7 Expense form preview/save tests (`tests/ui/test_expense_form_competence.py`)
    - Credit preview and save use the real `closing_day`; persisted rows carry `reference_month/reference_year`
    - Credit with `card is None` keeps the current fallback path
    - Non-credit save persists competence equal to the due month
    - `InstallmentPreviewLine` competence fields default to `None`
    - _Requirements: 2.1, 2.2, 2.6, 3.1_

  - [x] 4.8 Expense list by competence tests (`tests/ui/test_installment_list_competence.py`)
    - `rows_for_period` groups by competence month (6x purchase in June shows the 4th installment in September, by competence)
    - Due date column and status still come from `due_date`
    - Empty period returns `[]`
    - _Requirements: 2.3, 3.4_

  - [x] 4.9 Desktop bootstrap tests (`tests/desktop/test_bootstrap_backup.py`)
    - Existing database at revision 001: `bootstrap_database` creates a backup and migrates
    - Fresh database: seeds without creating a backup
    - Full upgrade integration: database at 001 with credit and non-credit expenses and payments goes through `run_migrations`; backup exists, data corrected, payments still resolve to the same installments
    - _Requirements: 2.5, 3.3_

- [x] 5. RED checkpoint - run the whole suite before any production code
  - Run `uv run pytest`
  - **EXPECTED OUTCOME**: all new tests FAIL for the right reason (missing import `calculate_credit_schedule`, missing `list_by_reference_period`, missing `reference_month` column, missing `closing_day` in `CardRef`/`list_all`, assertion mismatch on dates, missing backup function). Not typos or broken setup
  - **EXPECTED OUTCOME**: every test that existed in task 1 still passes (compare the count)
  - If a new test fails for the wrong reason, fix the test setup and re-run. Do not write production code yet
  - Do not skip this checkpoint: it is the first one after new tests are written
  - _Requirements: 3.7_

- [x] 6. Implement core `calculate_credit_schedule`
  - [x] 6.1 Implement the pure function in `packages/core/src/core/services/due_date.py`
    - Add frozen dataclass `CreditInstallmentSchedule(due_date, reference_month, reference_year)`
    - Add `calculate_credit_schedule(purchase_date, ref_month, ref_year, total_installments, closing_day, due_day)` with helpers `_effective_purchase_date`, `_closing_month`, `_due_base_month`, reusing `_advance_month` and `_clamp_day`
    - Add a new validation helper; leave `_validate_due_date_args`, `calculate_due_dates` and the non-credit helpers untouched
    - Error messages include the value and accepted range; docstring with usage example
    - Export `CreditInstallmentSchedule` where `core.services` exports are consumed
    - _Bug_Condition: isBugCondition(input) where payment_method_type = 'card' AND modality != 'debit'_
    - _Expected_Behavior: expectedBehavior(result, input) from design_
    - _Preservation: calculate_due_dates unchanged_
    - _Requirements: 2.1, 2.2, 2.6, 3.5_

  - [x] 6.2 Verify core exploration tests now pass
    - **Property 1: Expected Behavior** - Credit schedule follows the closing rules
    - **IMPORTANT**: Re-run the SAME core tests from task 2 (`tests/core/test_credit_schedule.py`) - do NOT write new tests
    - Run `uv run pytest tests/core`
    - **EXPECTED OUTCOME**: tests PASS, including `tests/core/test_due_date.py` and the preservation tests from task 3
    - _Requirements: 2.1, 2.2, 2.6_

- [x] 7. Implement domain, model, mapper and repositories
  - [x] 7.1 Domain and ORM model
    - `core/domain/installment.py`: add `reference_month: int | None = None` and `reference_year: int | None = None` after `id`; update docstring example
    - `db/models/installment.py`: add `reference_month` and `reference_year` (`nullable=False`) with a context-sensitive `default` derived from `due_date`, add `Index("idx_installment_reference", "reference_year", "reference_month")`, update module docstring
    - _Requirements: 2.3, 2.5, 3.1_

  - [x] 7.2 Mapper (`db/repositories/_mappers.py`)
    - `installment_to_model` passes competence, derived from `due_date` via `_competence_or_due_month` when `None`
    - `model_to_installment` fills both fields
    - _Requirements: 2.3, 3.1_

  - [x] 7.3 `InstallmentRepository.list_by_reference_period` (`db/repositories/installment.py`)
    - Add `list_by_reference_period(year: int, month: int) -> list[Installment]` ordered by `due_date` then `number`, with docstring and example. Keep `list_by_due_period`
    - _Requirements: 2.3_

  - [x] 7.4 `CardRepository.list_all` and `CardRef`
    - `db/repositories/card.py`: return `list[tuple[int, str, int, int, int]]` with `closing_day` appended last
    - `ui/dto.py`: add `closing_day: int` to `CardRef` (last, required); add optional `reference_month`/`reference_year` to `InstallmentPreviewLine`; update `InstallmentRow` docstring to "competence month"
    - `ui/viewmodels/references.py`: `cards()` unpacks the new tuple and passes `closing_day`
    - Contract tests from 4.3 and 4.1 to 4.2 drive this. Adjust ONLY setup of existing tests that build `CardRef` positionally or assert the 4-tuple (add the new argument/element); never change an assertion's meaning. List each setup change in the final report
    - _Bug_Condition: isBugCondition(input) from design_
    - _Expected_Behavior: CardRepository.list_all and CardRef carry the real closing_day_
    - _Preservation: card CRUD (add, update, delete, get, get_by_payment_method, list_all_full) unchanged_
    - _Requirements: 1.4, 2.3, 2.4, 3.7_

  - [x] 7.5 Run db and ui reference tests
    - Run `uv run pytest tests/db tests/ui`
    - **EXPECTED OUTCOME**: 4.1, 4.2, 4.3 tests and the CardRef test from task 2 PASS; migration, backup and form/list tests may still be RED
    - Every pre-existing test passes

- [x] 8. Implement migration 002
  - Create `packages/db/src/db/migrations/versions/002_installment_reference.py` (revision `002`, down `001`)
  - `upgrade`: `batch_alter_table("installment")` adds nullable `reference_month` and `reference_year`; one SQL `UPDATE` backfills with `CAST(substr(due_date, 6, 2) AS INTEGER)` and `CAST(substr(due_date, 1, 4) AS INTEGER)`; second batch step sets both `nullable=False`; `op.create_index("idx_installment_reference", ...)`
  - `downgrade`: drop index and both columns
  - Run `uv run pytest tests/db/test_migration_002.py`
  - **EXPECTED OUTCOME**: PASS
  - _Requirements: 2.5_

- [x] 9. Implement backup before migrations in `packages/db/src/db/bootstrap.py`
  - Add `backup_database_before_migrations(database_url: str | None = None) -> Path | None`
    - Resolve file path (default `get_database_path()`); in-memory or non-file URL returns `None`
    - Return `None` when the file is missing or current revision equals head (`MigrationContext.get_current_revision()` vs `ScriptDirectory.get_current_head()`)
    - Copy with the `sqlite3` backup API to `<dbname>.bak-YYYYMMDD-HHMMSS`, log structured JSON (`source`, `backup`, `from_revision`, `to_revision`), return the path
    - On failure log and raise so migrations never run without a backup
  - `run_migrations` calls the backup first, then `command.upgrade(config, "head")`; signature unchanged; `database_exists()` unchanged
  - `apps/desktop/src/desktop/bootstrap.py`: only adjust the log text to say migrations and backup are handled by `run_migrations`; behavior unchanged
  - Run `uv run pytest tests/db/test_backup_before_migrations.py tests/desktop`
  - **EXPECTED OUTCOME**: PASS
  - _Requirements: 2.5, 3.7_

- [x] 10. Implement migration 003
  - Create `packages/db/src/db/migrations/versions/003_recalculate_credit_schedule.py` (revision `003`, down `002`)
  - `upgrade`: select credit installments joined with expense, payment_method and card (`payment_method.type = 'card'`, `modality = 'credit'` or `NULL`, `purchase_date IS NOT NULL`); group by expense and call `calculate_credit_schedule` with stored `purchase_date`, `ref_month`, `ref_year`, `total_installments`, card `closing_day`/`due_day`
  - Per row: `UPDATE installment SET due_date=?, reference_month=?, reference_year=? WHERE id=? AND (due_date != ? OR reference_month != ? OR reference_year != ?)`; never touch `id`
  - Skip and log (ids and values) rows with `number > total_installments` or expenses with no card row
  - Never select non-credit or purchase-less credit expenses
  - `downgrade`: no-op with a comment explaining the backup is the rollback path
  - Keep functions 4-20 lines; split helpers; file under 500 lines
  - Run `uv run pytest tests/db/test_migration_003.py`
  - **EXPECTED OUTCOME**: PASS, including idempotence property and payment link checks
  - _Requirements: 2.5, 3.2, 3.3, 3.6_

- [x] 11. Implement expense form changes (`packages/ui/src/ui/viewmodels/expense_form.py`)
  - `_card_from_ref` uses `card.closing_day` instead of hardcoded `1`; fix stale docstring
  - Replace `_due_dates_for` with `_schedule_for(draft, card)` returning due dates and competence; credit branch calls `calculate_credit_schedule(...)`; non-credit branch keeps current helpers and sets competence to the due date month
  - `build_preview` fills `reference_month` and `reference_year` on each `InstallmentPreviewLine`
  - `_persist_installments` passes line competence to `Installment`
  - Credit with `card is None` keeps the current fallback path
  - Keep every function 4-20 lines and the file under 500 lines (split a helper module if needed)
  - Run `uv run pytest tests/ui/test_expense_form_competence.py tests/ui/test_noncredit_preservation.py` and existing form/save tests
  - **EXPECTED OUTCOME**: PASS
  - _Bug_Condition: isBugCondition(input) from design_
  - _Expected_Behavior: expectedBehavior(result, input) from design_
  - _Preservation: non-credit preview/save unchanged_
  - _Requirements: 1.2, 2.1, 2.2, 2.6, 3.1_

- [x] 12. Implement expense list by competence (`packages/ui/src/ui/viewmodels/expense_list.py`)
  - `rows_for_period` calls `list_by_reference_period`
  - `map_installment_to_row`, `classify_installment_status` and the due date column keep using `installment.due_date`
  - Update module docstring to "grouped by competence month"
  - Run `uv run pytest tests/ui/test_installment_list_competence.py tests/ui/test_credit_competence_flow.py`
  - **EXPECTED OUTCOME**: PASS, including the 10/11/2026 end-to-end example
  - _Requirements: 1.1, 1.3, 2.1, 2.3, 3.4_

- [x] 13. Update the spec wording of Req 8.1 (documentation, no test)
  - `.kiro/specs/ui-minimal-financialapp/requirements.md`: Glossary "Período" (filters by due date), "Listagem por parcela", and Requirement 8 criterion 1 and 2 now say the listing is grouped by competence month (`reference_month`/`reference_year`), while the due date column and status still derive from `due_date`. The "6x purchase in June shows 4th installment in September" example stays valid by competence
  - `.kiro/specs/ui-minimal-financialapp/design.md`: update the `list_by_due_period` description and the listing flow (section on Requirement 8.1) to `list_by_reference_period`
  - `.kiro/specs/card-management/`: add a short note in `design.md` (and `requirements.md` if it states listing behavior) that the monthly listing is grouped by competence month; do not rewrite completed tasks in its `tasks.md`
  - Do not alter checked boxes or historical task text in any `tasks.md`
  - _Requirements: 2.7_

- [x] 14. Bump versions and refresh lockfile
  - Read each current version first, then bump: `packages/core/pyproject.toml` 0.2.0 to 0.3.0, `packages/db/pyproject.toml` 0.5.0 to 0.6.0, `packages/ui/pyproject.toml` 0.7.0 to 0.8.0, `apps/desktop/pyproject.toml` 0.3.0 to 0.3.1
  - Update `__version__` in `apps/desktop/src/desktop/__init__.py` from "0.3.0" to "0.3.1" (the only `__version__` found so far)
  - Grep the repository (excluding `.venv`, `.git`, `.hypothesis`) for each old version string (`0.2.0`, `0.5.0`, `0.7.0`, `0.3.0`) and update every real project-version occurrence (docs, entrypoints, tests that assert the version); leave unrelated dependency versions alone. The root `pyproject.toml` has no `version` field
  - Run `uv sync` and confirm `uv.lock` records the new versions
  - Keep `uv.lock` in the same commit as the version bump
  - _Requirements: 3.7_

- [x] 15. Final checkpoint - Ensure all tests pass
  - Run the full `uv run pytest`
  - **Property 1: Expected Behavior** and **Property 2: Preservation** - confirm the exploration tests from task 2 and the preservation tests from task 3 pass, with no regressions
  - Compare against the task 1 count: every original test still present and passing; none deleted, commented out or weakened (check `git diff` on `tests/` for removed or changed assertion lines)
  - In the final report, list every existing-test setup change (for example `CardRef` positional construction, `list_all` tuple setup) and state that no assertion was touched
  - Ask the user if questions arise
  - _Requirements: 3.7_

## Second Round: Preview Refresh and Invoice Competence Rule

Tasks 16 to 31 cover two new defects (A: preview not refreshed when dates change; B: competence rule for purchases on day <= closing_day). Tasks 1 to 15 stay as they are. Strict TDD again: baseline (16), all new and changed tests (17 to 21), RED checkpoint (22), implementation (23 to 28), versions (29), final checkpoint (30).

- [x] 16. Confirm the suite is green before the second round (baseline)
  - Run `uv run pytest` at the repository root before touching anything
  - **EXPECTED OUTCOME**: whole suite passes. If anything fails, stop and report
  - Record the number of passing tests to compare at the RED checkpoint and at the end
  - _Requirements: 3.7_

- [x] 17. Write bug condition exploration tests for defect A (preview refresh)
  - **Property 5: Bug Condition** - Preview refreshes when the dates change
  - **CRITICAL**: This test MUST FAIL on unfixed code - failure confirms the bug exists
  - **DO NOT attempt to fix the test or the code when it fails**
  - **Scoped PBT Approach**: the case is deterministic, scope it to the concrete example
  - Add to `tests/ui/test_expense_dialog.py` (follow the existing Qt dialog tests there; do not remove or edit existing tests) or to a new `tests/ui/test_expense_dialog_preview_refresh.py` if the file would pass 500 lines:
    - Credit card Nubank with closing_day=3 and due_day=11, empty purchase date, preview computed; then type `10/11/2026` in `purchase_date_edit`; assert the preview label contains `11/12/2026`
    - Changing `due_date_edit` text refreshes the preview (use a boleto or non-credit method where the user due date drives the preview)
    - Typing a partial date such as `10/1` does not raise and leaves a valid preview
  - Run `uv run pytest` on UNFIXED code
  - **EXPECTED OUTCOME**: the refresh tests FAIL (preview still shows the stale value because `textChanged` is not connected). Document the counterexample
  - _Requirements: 1.6, 2.8_

- [x] 18. Write preservation tests for defect A (BEFORE implementing fix)
  - **Property 2: Preservation** - Existing preview refresh signals unchanged
  - **IMPORTANT**: Follow observation-first methodology
  - Observe on UNFIXED code that changing amount, installments, current installment, value type, modality and payment method refreshes the preview, and that save recomputes the schedule from the current fields
  - Write tests pinning that behavior (new file `tests/ui/test_expense_dialog_refresh_preservation.py`)
  - **EXPECTED OUTCOME**: tests PASS on unfixed code
  - _Requirements: 3.9_

- [x] 19. Write bug condition exploration tests for defect B (core rule) and update old-rule assertions in core
  - **Property 6: Bug Condition** - Competence follows the invoice rule
  - **CRITICAL**: These tests MUST FAIL on unfixed code - failure confirms the bug exists
  - **DO NOT attempt to fix the tests or the code when they fail**

  - [x] 19.1 Add new core cases in `tests/core/test_credit_schedule.py`
    - closing_day=3, due_day=11: 10/11/2026 gives competence 11/2026 and due 11/12/2026
    - 02/11/2026 gives competence 10/2026 and due 11/11/2026
    - 03/12/2026 gives competence 11/2026 and due 11/12/2026 (boundary `day == closing_day`)
    - 04/12/2026 gives competence 12/2026 (boundary `day == closing_day + 1`)
    - 01/11/2026 gives competence 10/2026 and due 11/11/2026
    - January purchase on day <= closing_day gives competence December of the previous year (year rollover)
    - closing_day=31 and due_day=5, purchase on the 31st gives competence of the previous month
    - Multi-installment: 02/11/2026, 3x gives competences 10/2026, 11/2026, 12/2026 and dues 11/11, 11/12, 11/01/2027
    - Fallback without purchase date, ref 11/2026, closing 3, due 11: competence 11/2026, due 11/12/2026; with closing_day=31 the fallback still works (no synthetic purchase day)
    - _Requirements: 2.9, 2.10_

  - [x] 19.2 Update existing assertions that encode the old rule in `tests/core/test_credit_schedule.py` (explicit user-authorized contract change)
    - Example purchase 01/11/2026, closing 3, due 11: competence November becomes October (due 11/11/2026 unchanged)
    - Boundary test `day == closing_day`: competence expectation changes to the previous month; the due date expectation is unchanged
    - Fallback test (no purchase date): expected due date and competence change to the fallback definition in the design (competence = ref month)
    - Hypothesis oracle: replace the competence part and the fallback part by `expectedBehavior2` from the design; keep the due-date strictly increasing check
    - Change only expected values; each edit is listed in the final report with before and after
    - _Requirements: 2.9, 2.10, 3.7_

  - [x] 19.3 Run on UNFIXED code
    - **EXPECTED OUTCOME**: 19.1 and 19.2 tests FAIL for the right reason (competence mismatch, old fallback), not typos
    - _Requirements: 1.7_

- [x] 20. Write preservation property tests for defect B (BEFORE implementing fix)
  - **Property 2: Preservation** - Due dates unchanged and competence unchanged for day > closing_day
  - **IMPORTANT**: Follow observation-first methodology
  - Create `tests/core/test_credit_schedule_preservation.py`
    - Keep a test-local copy of the first-round due date computation as the oracle (purchase date present only)
    - **Hypothesis**: for any purchase date, closing_day, due_day and installments, `due_date` equals the old oracle; when `day > closing_day`, competence equals the purchase month plus N-1
    - Non-credit schedules (`calculate_due_dates`, boleto, cash, pix, debit) unchanged
  - Run on UNFIXED code
  - **EXPECTED OUTCOME**: tests PASS (baseline)
  - _Requirements: 3.1, 3.5, 3.8_

- [x] 21. Write the remaining new and changed tests (ui, migrations, desktop)
  - Write ALL tests below before any production code

  - [x] 21.1 Update old-rule assertions in `tests/ui/test_credit_competence_flow.py` (explicit user-authorized contract change)
    - Form preview for purchase 01/11/2026 (closing 3, due 11): `reference_month` becomes 10 (competence October); due 11/11/2026 is unchanged
    - Integration flow assertions that rely on competence of purchases on day <= closing_day: expected listing month changes accordingly
    - Add: save a credit expense on 02/11/2026 (closing 3, due 11), then `rows_for_period(2026, 10)` shows it with due 11/11/2026 and November does not show installment 1
    - Change only expected values; list each edit
    - _Requirements: 2.9, 3.7_

  - [x] 21.2 Update old-rule assertions in `tests/ui/test_expense_form_competence.py` (explicit user-authorized contract change)
    - Persisted `reference_month/reference_year` for credit purchases on day <= closing_day follow the new rule
    - Credit without purchase date: preview and saved rows use competence = reference month and the new fallback due date
    - Non-credit assertions untouched
    - Change only expected values; list each edit
    - _Requirements: 2.9, 2.10, 3.7_

  - [x] 21.3 Update old-rule assertions in `tests/db/test_migration_003.py` (explicit user-authorized contract change)
    - Expected `reference_month/reference_year` after 003 for purchases on day <= closing_day follow the new rule (003 imports the core function through the shared helper)
    - The Hypothesis idempotence property uses the new oracle; the id set and payment links assertions are untouched
    - Any assertion of the head revision or revision chain is adjusted in 21.5
    - Change only expected values; list each edit
    - _Requirements: 2.11, 3.7_

  - [x] 21.4 Write migration 004 tests (`tests/db/test_migration_004.py`)
    - Build a database at revision 003 whose credit installments hold competence from the OLD rule (for example purchase 02/11/2026 stored with competence 11/2026), then upgrade to 004: competence is 10/2026, due 11/11/2026; installments with `day > closing_day` are unchanged
    - Pix, boleto, cash, debit and credit without `purchase_date` keep their data
    - Installment ids and `payment.installment_id` are identical before and after
    - Second run of the shared recalculation yields identical data (idempotence); rows with `number > total_installments` or missing card are skipped and logged with ids
    - **Hypothesis**: for generated credit installment sets, applying 004 twice equals applying once, and the id set is unchanged
    - Fresh upgrade 001 to 004 gives the same data as 001 to 003 with the new rule (004 is a no-op)
    - Downgrade of 004 is a no-op
    - _Requirements: 2.11, 3.3, 3.10, 1.8_

  - [x] 21.5 Update revision-head assertions and desktop bootstrap tests
    - `tests/desktop/test_bootstrap_backup.py`: expected competence after the full upgrade for purchases on day <= closing_day follows the new rule; head revision `003` becomes `004`; add a case: database at 003 with old-rule data goes through `bootstrap_database`, creates a backup and ends corrected with payments linked
    - Grep `tests/` for `"003"` and the migration revision list (for example in `tests/db/test_migration_002.py`, `tests/db/test_backup_before_migrations.py`) and update only the expected head/revision values, never the intent of the assertion
    - Change only expected values; list each edit
    - _Requirements: 2.11, 3.3, 3.7_

- [x] 22. RED checkpoint - run the whole suite before any production code
  - Run `uv run pytest`
  - **EXPECTED OUTCOME**: the new and changed tests from tasks 17, 19, 21 FAIL for the right reason (stale preview, competence mismatch, missing revision 004, old fallback). Not typos or broken setup
  - **EXPECTED OUTCOME**: tests from tasks 18 and 20 and every test not listed as changed still pass (compare the count with task 16)
  - If a new test fails for the wrong reason, fix the test setup and re-run. Do not write production code yet
  - Do not skip this checkpoint
  - _Requirements: 3.7_

- [x] 23. Fix defect A: connect date fields to the preview refresh
  - [x] 23.1 Implement in `packages/ui/src/ui/windows/expense_dialog.py`
    - In `_connect_signals`, connect `purchase_date_edit.textChanged` and `due_date_edit.textChanged` to `refresh_preview`
    - Make sure `refresh_preview` tolerates partial text while typing (no exception, valid preview); change only what the test requires
    - Keep functions 4-20 lines and the file under 500 lines
    - _Bug_Condition: text of purchase_date_edit or due_date_edit changes AND preview not recomputed_
    - _Expected_Behavior: preview equals the schedule computed from the current fields_
    - _Preservation: other refresh signals and save unchanged_
    - _Requirements: 1.6, 2.8, 3.9_

  - [x] 23.2 Verify defect A tests now pass
    - **Property 5: Expected Behavior** - Preview refreshes when the dates change
    - **IMPORTANT**: Re-run the SAME tests from tasks 17 and 18 - do NOT write new tests
    - Run `uv run pytest tests/ui/test_expense_dialog.py tests/ui/test_expense_dialog_preview_refresh.py tests/ui/test_expense_dialog_refresh_preservation.py` (only the files that exist)
    - **EXPECTED OUTCOME**: PASS
    - _Requirements: 2.8, 3.9_

- [x] 24. Fix defect B in core: new competence rule
  - [x] 24.1 Implement in `packages/core/src/core/services/due_date.py`
    - Replace `_closing_month` by `_competence_month(purchase_date, ref_month, ref_year, closing_day)` returning (year, month): `(ref_year, ref_month)` without purchase date; the purchase month if `day > closing_day`; otherwise the previous month
    - Feed `_due_base_month` with the competence plus 1 month (the closing month); its `due_day > closing_day` logic stays
    - `calculate_credit_schedule` builds competence from the competence month plus `step`; signature and return type unchanged; remove `_effective_purchase_date` if unused
    - Do not touch `calculate_due_dates` or the non-credit helpers; update docstrings and examples
    - _Bug_Condition: credit expense with day(purchase) <= closing_day, or without purchase_date_
    - _Expected_Behavior: expectedBehavior2(result, input) from design_
    - _Preservation: due dates for purchases with purchase_date unchanged_
    - _Requirements: 1.7, 2.9, 2.10, 3.8_

  - [x] 24.2 Verify core tests now pass
    - **Property 6: Expected Behavior** and **Property 2: Preservation**
    - **IMPORTANT**: Re-run the SAME tests from tasks 19 and 20 - do NOT write new tests
    - Run `uv run pytest tests/core`
    - **EXPECTED OUTCOME**: PASS, including `tests/core/test_due_date.py`
    - _Requirements: 2.9, 2.10, 3.8_

- [x] 25. Extract the shared recalculation helper for migrations 003 and 004
  - Create `packages/db/src/db/migrations/_credit_recalc.py` with `recalculate_credit_installments(connection, logger) -> RecalcReport` holding the selection, grouping, skip/log and idempotent `UPDATE` logic currently inside `003_recalculate_credit_schedule.py`
  - `003_recalculate_credit_schedule.py` calls the helper; its selection, skip, log and idempotence semantics stay identical; it keeps using the core function (not frozen)
  - Functions 4-20 lines, file under 500 lines, explicit types, structured JSON logs
  - Run `uv run pytest tests/db/test_migration_003.py`
  - **EXPECTED OUTCOME**: PASS with the updated expectations from 21.3
  - _Requirements: 2.11, 3.6_

- [x] 26. Implement migration 004
  - Create `packages/db/src/db/migrations/versions/004_fix_credit_competence.py` (revision `004`, down `003`)
  - `upgrade` calls `recalculate_credit_installments`; `downgrade` is a no-op with a comment that the pre-migration backup is the rollback path
  - Backup is handled by the existing `backup_database_before_migrations`; do not change its code
  - Run `uv run pytest tests/db tests/desktop`
  - **EXPECTED OUTCOME**: PASS, including the 004 tests, idempotence property, payment link checks and the head revision `004` assertions
  - _Requirements: 2.11, 3.3, 3.10, 1.8_

- [x] 27. Verify the ui layer with the new core rule
  - Run `uv run pytest tests/ui`
  - **EXPECTED OUTCOME**: PASS, including the updated tests from 21.1 and 21.2. `expense_form.py` already delegates to `calculate_credit_schedule`; change it only if a test proves a gap (for example the fallback path), and keep the change minimal
  - _Requirements: 2.9, 2.10, 3.1_

- [x] 28. Update spec wording of the competence rule (documentation, no test)
  - `.kiro/specs/ui-minimal-financialapp/requirements.md` and `design.md`, and `.kiro/specs/card-management/` (only where they describe competence as the purchase month): state the rule "competence month M covers purchases from day closing_day+1 of M through closing_day of M+1"
  - Do not alter checked boxes or historical task text in any `tasks.md`
  - _Requirements: 2.7, 2.9_

- [x] 29. Bump versions and refresh lockfile (PATCH)
  - Read each current version first, then bump: `packages/core/pyproject.toml` 0.3.0 to 0.3.1, `packages/db/pyproject.toml` 0.6.0 to 0.6.1, `packages/ui/pyproject.toml` 0.8.0 to 0.8.1, `apps/desktop/pyproject.toml` 0.3.1 to 0.3.2
  - Update `__version__` in `apps/desktop/src/desktop/__init__.py` from "0.3.1" to "0.3.2"
  - Grep the repository (excluding `.venv`, `.git`, `.hypothesis`) for each old version string and update every real project-version occurrence (including tests that assert the version); leave unrelated dependency versions alone
  - Run `uv sync` and confirm `uv.lock` records the new versions; keep `uv.lock` in the same commit as the bump
  - _Requirements: 3.7_

- [x] 30. Final checkpoint - Ensure all tests pass
  - Run the full `uv run pytest`
  - **Property 5: Expected Behavior**, **Property 6: Expected Behavior**, **Property 7: Expected Behavior** and **Property 2: Preservation** - confirm tests from tasks 17 to 21 pass with no regressions
  - Compare against the task 16 count: no test deleted, commented out or weakened; check `git diff` on `tests/` so that only the expected values listed in 19.2, 21.1, 21.2, 21.3 and 21.5 changed
  - In the final report, list every changed existing assertion (before and after) as the explicit user-authorized contract change
  - Ask the user if questions arise
  - _Requirements: 3.7_

## Notes

- All Python commands go through `uv run`. Strict TDD (RED before GREEN). No existing test may be deleted, commented out or weakened.
- Functions 4-20 lines, files under 500 lines, explicit types. Commit titles are in English and end with ` - AI Generated`. Do not commit until the user asks.
- The RED checkpoint (5) and the baseline (1) are never skipped. The final checkpoint (15) may be skipped only under the "skip-redundant-test-checkpoints" rule.
- Only test setup of existing tests may change for the `CardRef` and `list_all` contract change, never assertions.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2"] },
    { "id": 2, "tasks": ["3"] },
    { "id": 3, "tasks": ["4.1", "4.2", "4.3", "4.4", "4.5", "4.6", "4.7", "4.8", "4.9"] },
    { "id": 4, "tasks": ["5"] },
    { "id": 5, "tasks": ["6.1"] },
    { "id": 6, "tasks": ["6.2"] },
    { "id": 7, "tasks": ["7.1"] },
    { "id": 8, "tasks": ["7.2"] },
    { "id": 9, "tasks": ["7.3", "7.4"] },
    { "id": 10, "tasks": ["7.5"] },
    { "id": 11, "tasks": ["8"] },
    { "id": 12, "tasks": ["9"] },
    { "id": 13, "tasks": ["10"] },
    { "id": 14, "tasks": ["11"] },
    { "id": 15, "tasks": ["12"] },
    { "id": 16, "tasks": ["13"] },
    { "id": 17, "tasks": ["14"] },
    { "id": 18, "tasks": ["15"] },
    { "id": 19, "tasks": ["16"] },
    { "id": 20, "tasks": ["17", "18", "19.1", "19.2", "20"] },
    { "id": 21, "tasks": ["19.3", "21.1", "21.2", "21.3", "21.4", "21.5"] },
    { "id": 22, "tasks": ["22"] },
    { "id": 23, "tasks": ["23.1", "24.1"] },
    { "id": 24, "tasks": ["23.2", "24.2"] },
    { "id": 25, "tasks": ["25"] },
    { "id": 26, "tasks": ["26"] },
    { "id": 27, "tasks": ["27"] },
    { "id": 28, "tasks": ["28"] },
    { "id": 29, "tasks": ["29"] },
    { "id": 30, "tasks": ["30"] }
  ]
}
```
