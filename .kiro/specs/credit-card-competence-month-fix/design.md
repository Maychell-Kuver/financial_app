# Credit Card Competence Month Bugfix Design

## Overview

A credit card purchase is listed in the wrong month. A purchase on 10/11/2026 on a card with `closing_day=3` and `due_day=11` shows up in December instead of November. Two defects combine:

1. `installment` has no competence month, so `InstallmentRepository.list_by_due_period` (used by `InstallmentListViewModel`) groups by the `due_date` month.
2. `core.services.due_date.calculate_due_dates` always puts installment 1 in `ref_month + 1` and never reads `closing_day`. The expense form hides this by building the core `Card` with a hardcoded `closing_day=1` (`_card_from_ref`), because `CardRef` and `CardRepository.list_all` do not carry `closing_day`.

Fix strategy (bottom-up, pure core first):

- **core**: add the pure function `calculate_credit_schedule` that returns, per installment, the due date and the competence (reference month and year) from the purchase date and the card `closing_day` and `due_day`. `calculate_due_dates` stays untouched for backward compatibility.
- **domain, model, mapper**: `Installment` gets `reference_month` and `reference_year`. The mapper fills them from the `due_date` month when they are absent, which preserves the non-credit rule (Req 3.1).
- **db**: new `InstallmentRepository.list_by_reference_period`. `CardRepository.list_all` returns `closing_day`.
- **migrations**: `002` adds and backfills the columns. `003` recalculates credit installments in place, keeping ids, and is idempotent. A timestamped, logged backup of the database file runs before any pending migration.
- **ui**: `CardRef` carries `closing_day`. The expense form uses the real schedule for credit and persists the competence. The listing groups by competence and still derives due date and status from `due_date`.
- **process**: strict TDD. The whole new test suite is written first and must be RED before any production code. Versions are bumped and `uv.lock` is updated.

Files read to build this design: `core/services/due_date.py`, `core/domain/installment.py`, `db/models/installment.py`, `db/repositories/{installment,card,_mappers}.py`, `db/bootstrap.py`, `db/session.py`, `db/migrations/{env.py,versions/001_initial_schema.py}`, `desktop/bootstrap.py`, `ui/dto.py`, `ui/viewmodels/{expense_form,expense_list,references}.py`.

## Glossary

- **Bug_Condition (C)**: the expense is a credit card expense (`payment_method.type = 'card'` and `modality != 'debit'`). For these, competence and due date ignore the purchase date and the closing day.
- **Property (P)**: for every credit installment N, `due_date` and competence follow the closing rules, and the listing groups by competence.
- **Preservation**: non-credit due dates, status calculation from `due_date`, payment links by installment id, day clamping and all existing tests stay unchanged.
- **Competence month**: the month in which the expense is listed. For installment N it is the purchase month plus N-1. Stored as `reference_month` and `reference_year`.
- **Closing month**: purchase month if `day(purchase) <= closing_day`, otherwise the next month.
- **Due base month**: closing month if `due_day > closing_day`, otherwise the month after it. Installment N adds N-1 months. The day is clamped to the month length.
- **Effective purchase date**: `purchase_date`, or the first day of `ref_month/ref_year` when it is missing (Req 2.6).
- **calculate_credit_schedule**: new pure function in `packages/core/src/core/services/due_date.py`.
- **CreditInstallmentSchedule**: frozen dataclass `(due_date, reference_month, reference_year)` returned by that function.
- **InstallmentRepository.list_by_reference_period**: new query filtering by `reference_year` and `reference_month`.
- **CardRef**: UI read DTO in `packages/ui/src/ui/dto.py`, now carrying `closing_day`.
- **Backup**: copy of `financas.db` made before `alembic upgrade head` when revisions are pending.

## Bug Details

### Bug Condition

The bug manifests for every credit card expense. `calculate_due_dates` ignores the purchase date and `closing_day`. The installment row stores no competence, so the listing falls back to the `due_date` month. The form never receives the real `closing_day`. Existing credit installments with a `purchase_date` keep the wrong dates in the database.

**Formal Specification:**
```
FUNCTION isBugCondition(input)
  INPUT: input of type ExpenseInput
         (payment_method_type, modality, purchase_date, ref_month, ref_year,
          closing_day, due_day, total_installments)
  OUTPUT: boolean

  RETURN input.payment_method_type = 'card'
         AND input.modality != 'debit'
END FUNCTION
```

### Examples

- Purchase 10/11/2026, closing_day=3, due_day=11, 1x. Expected: due 11/12/2026, listed in November 2026. Actual: listed in December (due month), and the old rule gives due 11/12 only by coincidence of `ref_month+1`.
- Purchase 01/11/2026, closing_day=3, due_day=11. Expected: due 11/11/2026, competence November. Actual: due 11/12/2026, listed in December.
- Purchase 10/11/2026, closing_day=25, due_day=5, 3x. Closing month is November (10 <= 25). `due_day <= closing_day`, so the due base is December. Expected: due 05/12/2026, 05/01/2027, 05/02/2027. Competence November 2026, December 2026, January 2027.
- Edge: due_day=31, due month February 2027. Expected: due 28/02/2027 (clamped, Req 3.5).
- Edge: credit expense without `purchase_date`, ref 11/2026. Expected: effective purchase date 01/11/2026.
- Non-credit (pix, boleto, cash, debit): competence equals the `due_date` month and due dates are unchanged.

## Expected Behavior

### Preservation Requirements

**Unchanged Behaviors:**
- Pix, boleto, cash and debit due dates (`due_date_for_boleto`, `due_date_for_cash_or_pix_or_debit`, `_advance_months_from`) stay as they are. Their competence equals the `due_date` month (3.1).
- Status (Pago, Pendente, Vencido) and the due date column are derived from `due_date` (3.4).
- Payments stay linked to the same installment ids after migrations (3.3).
- The day is clamped to the month length (3.5).
- Running migration 003 twice yields the same data (3.6).
- Expenses that are not credit, or are credit without `purchase_date`, keep their stored `due_date` through 003 (3.2). Only the competence backfill from 002 applies to them.
- The public signature and behavior of `calculate_due_dates` stay the same, so `tests/core/test_due_date.py` keeps passing. All existing tests keep their assertions (3.7).

**Scope:**
All inputs that are not credit card expenses, plus all reads of `due_date`, are unaffected. This includes:
- Pix, boleto, cash and debit expenses (including debit on a card).
- Payment registration and status classification.
- Card CRUD (`add`, `update`, `delete`, `get`, `get_by_payment_method`, `list_all_full`).

## Hypothesized Root Cause

1. **Missing competence in the data model**: `installment` has only `due_date`. `list_by_due_period` is the only period query, so `InstallmentListViewModel.rows_for_period` can only group by due month.
2. **Due date rule ignores the card closing**: `calculate_due_dates(ref_month, ref_year, n, card)` computes `_advance_month(ref_year, ref_month, i)`, which is always `ref_month + i`. It never takes `purchase_date` or `card.closing_day`.
3. **Hardcoded closing day in the form**: `_card_from_ref` sets `closing_day=1` because `CardRef` has no such field.
4. **Read path drops the field**: `CardRepository.list_all` returns `(id, nickname, payment_method_id, due_day)` and `ReferencesViewModel.cards` builds `CardRef` from that, so the real `closing_day` never reaches the UI.
5. **No data correction**: installments saved before the fix keep wrong due dates and have no competence.

Root cause 1 and 2 are confirmed by reading the code. The exploratory tests below confirm the observable effect.

## Correctness Properties

Property 1: Bug Condition - Credit schedule follows the closing rules

_For any_ credit card expense input where the bug condition holds (isBugCondition returns true), the fixed `calculate_credit_schedule` SHALL return, for each installment N in 1..total_installments, a due date equal to the due base month plus N-1 months with the day clamped to the month length, and a competence equal to the month of the effective purchase date plus N-1. The expense form SHALL persist these values, `CardRepository.list_all` and `CardRef` SHALL carry the real `closing_day`, and `InstallmentListViewModel` SHALL list each installment in its competence month while showing `due_date` and deriving status from it.

**Validates: Requirements 2.1, 2.2, 2.3, 2.4, 2.6**

Property 2: Bug Condition - Migrations correct existing data safely

_For any_ database upgraded from revision 001, migration 002 SHALL add `reference_month` and `reference_year` backfilled from the `due_date` month and year, and migration 003 SHALL recalculate `due_date` and competence only for credit expenses with a `purchase_date`, keeping installment ids, so that running 003 again produces identical data. A timestamped, logged backup of the database file SHALL exist before pending migrations run.

**Validates: Requirements 2.5**

Property 3: Preservation - Non-credit behavior unchanged

_For any_ input where the bug condition does NOT hold (isBugCondition returns false), the fixed code SHALL produce the same due dates as the original code, with competence equal to the `due_date` month, preserving pix, boleto, cash and debit behavior, status derivation from `due_date`, day clamping, payment links by installment id, and the unchanged data of non-credit or purchase-less credit expenses after migration 003.

**Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7**

Property 4: Documentation - Specs describe the competence grouping

The card-management and expense specs SHALL state that the monthly listing is grouped by competence month and no longer by `due_date`.

**Validates: Requirements 2.7**

Property 5: Bug Condition - Preview refreshes when the dates change

_For any_ text typed in the purchase date or due date field of the expense dialog, the fixed dialog SHALL recompute the installment preview, so the preview shown always equals the schedule that saving would compute from the current field values.

**Validates: Requirements 2.8, 3.9**

Property 6: Bug Condition - Competence follows the invoice rule (second round)

_For any_ credit card expense, the fixed `calculate_credit_schedule` SHALL set the competence of installment 1 to the purchase month when `day(purchase) > closing_day`, otherwise to the previous month (or to `ref_month/ref_year` when there is no purchase date), SHALL set installment N to that competence plus N-1, and SHALL keep the due dates of every expense with a purchase date identical to the previous rule.

**Validates: Requirements 2.9, 2.10, 3.8**

Property 7: Bug Condition - Migration 004 corrects stored competence idempotently

_For any_ database that already ran migration 003, migration 004 SHALL recalculate `reference_month`, `reference_year` and `due_date` of credit installments with a purchase date using Property 6, keeping installment ids and payment links, and running it twice SHALL produce the same data as running it once.

**Validates: Requirements 2.11, 3.10, 1.8**

## Fix Implementation

### Changes Required

Assuming the root cause analysis is correct. Each unit follows the repo limits: functions of 4 to 20 lines, files under 500 lines, explicit types, error messages with the offending value.

**File**: `packages/core/src/core/services/due_date.py`

1. **New dataclass and function** `CreditInstallmentSchedule` and `calculate_credit_schedule`:
   ```python
   @dataclass(frozen=True)
   class CreditInstallmentSchedule:
       due_date: date
       reference_month: int
       reference_year: int

   def calculate_credit_schedule(
       purchase_date: date | None,
       ref_month: int,
       ref_year: int,
       total_installments: int,
       closing_day: int,
       due_day: int,
   ) -> list[CreditInstallmentSchedule]: ...
   ```
   Pure, no I/O. Steps: resolve effective purchase date (`purchase_date or date(ref_year, ref_month, 1)`); `closing = (y, m)` if `day <= closing_day` else `_advance_month(y, m, 1)`; `due_base = closing` if `due_day > closing_day` else `_advance_month(*closing, 1)`; for N build `due_date` from `_advance_month(*due_base, N-1)` with `_clamp_day`, and competence from `_advance_month(purchase_y, purchase_m, N-1)`.
2. **Validation**: extend the argument validation (new helper, `_validate_due_date_args` stays as is) for `closing_day` in 1..31, `due_day` in 1..31, `total_installments >= 1`, `ref_month` in 1..12. Messages include the value and the accepted range, in the existing style.
3. **Small helpers** (`_effective_purchase_date`, `_closing_month`, `_due_base_month`) keep each function short and individually testable.
4. `calculate_due_dates` and the non-credit helpers are not modified.

**File**: `packages/core/src/core/domain/installment.py`

1. Add `reference_month: int | None = None` and `reference_year: int | None = None` after `id`. Defaults keep every existing constructor call valid. Update the docstring example. Export `CreditInstallmentSchedule` where `core.services` exports are consumed.

**File**: `packages/db/src/db/models/installment.py`

1. Add `reference_month: Mapped[int]` and `reference_year: Mapped[int]`, `nullable=False`, with a context-sensitive column `default` that derives the value from the `due_date` being inserted (`int(due_date[5:7])` and `int(due_date[0:4])`). This keeps existing tests that build `models.Installment(...)` directly valid and guarantees the NOT NULL rule.
2. Add `Index("idx_installment_reference", "reference_year", "reference_month")` in `__table_args__`, matching migration 002.
3. Update the module docstring to describe the competence columns.

**File**: `packages/db/src/db/repositories/_mappers.py`

1. `installment_to_model` passes `reference_month` and `reference_year`. When the domain values are `None`, it derives them from `installment.due_date` (single helper `_competence_or_due_month`), so non-credit rows get competence equal to the due month (3.1).
2. `model_to_installment` fills the two new fields from the model.

**File**: `packages/db/src/db/repositories/installment.py`

1. Add `list_by_reference_period(year: int, month: int) -> list[Installment]` filtering on `reference_year` and `reference_month`, ordered by `due_date` then `number`. Docstring with example. `list_by_due_period` stays (still tested, still valid).

**File**: `packages/db/src/db/repositories/card.py`

1. `list_all` returns `list[tuple[int, str, int, int, int]]` as `(id, nickname, payment_method_id, due_day, closing_day)`. `closing_day` is appended at the end so existing positional unpacking of the first four values keeps working. Existing assertions on the exact tuple shape are a contract change, so the new contract test is written first and the affected setup is adjusted explicitly.

**File**: `packages/db/src/db/migrations/versions/002_installment_reference.py` (revision `002`, down `001`)

1. `upgrade`: `batch_alter_table("installment")` adds `reference_month` and `reference_year` as nullable integers.
2. Backfill with one SQL `UPDATE` using `CAST(substr(due_date, 6, 2) AS INTEGER)` and `CAST(substr(due_date, 1, 4) AS INTEGER)`.
3. Second batch step sets both columns `nullable=False`, then `op.create_index("idx_installment_reference", ...)`.
4. `downgrade`: drop the index and both columns.

**File**: `packages/db/src/db/migrations/versions/003_recalculate_credit_schedule.py` (revision `003`, down `002`)

1. `upgrade`: select credit installments joined with expense, payment_method and card: `payment_method.type = 'card'`, `expense.modality = 'credit'` (or `NULL` modality on a card, treated as credit like the form does), `expense.purchase_date IS NOT NULL`. Group by expense, call `calculate_credit_schedule` with the stored `purchase_date`, `ref_month`, `ref_year`, `total_installments` and the card `closing_day`/`due_day`.
2. For each existing installment row, `UPDATE installment SET due_date=?, reference_month=?, reference_year=? WHERE id=? AND (due_date != ? OR reference_month != ? OR reference_year != ?)`. The `id` is never touched, so `payment.installment_id` stays valid (3.3). The `WHERE` clause on differing values makes the migration idempotent (3.6).
3. Rows whose `number` exceeds `total_installments`, or expenses with no card row, are skipped and logged with their ids and values.
4. Expenses that are not credit or have no `purchase_date` are never selected (3.2).
5. `downgrade`: no-op with a comment, because the old dates cannot be restored. The pre-migration backup is the rollback path.
6. Design choice: the migration imports `core.services.due_date` instead of copying the rule, to avoid duplication. The risk is that a future change to the rule alters what 003 computes on a fresh upgrade. A test pins 003 against fixed expected values to catch that.

**File**: `packages/db/src/db/bootstrap.py`

1. New `backup_database_before_migrations(database_url: str | None = None) -> Path | None`:
   - Resolve the database file path (default `get_database_path()`; for an override URL, only file-based SQLite URLs; in-memory returns `None`).
   - Return `None` if the file does not exist (fresh install) or if the current revision already equals head (compare `MigrationContext.get_current_revision()` with `ScriptDirectory.get_current_head()`).
   - Otherwise copy using the `sqlite3` backup API to `<dbname>.bak-YYYYMMDD-HHMMSS` in the same directory, log structured JSON with `source`, `backup`, `from_revision`, `to_revision`, and return the path.
   - On failure, log and raise, so migrations do not run without a backup.
2. `run_migrations` calls the backup first, then `command.upgrade(config, "head")`. Signature unchanged.
3. `database_exists()` is unchanged. The ordering rule in `desktop.bootstrap` (read `database_exists()` before migrating) is untouched.

**File**: `apps/desktop/src/desktop/bootstrap.py`

1. No new flow. Adjust the log line to say migrations and backup were handled by `run_migrations`. Behavior stays the same.

**File**: `packages/ui/src/ui/dto.py`

1. `CardRef` gets `closing_day: int` (appended last, required). Docstring says it carries the closing day and the due day.
2. `InstallmentPreviewLine` gets optional `reference_month: int | None = None` and `reference_year: int | None = None`. `InstallmentRow` docstring is updated from "due_date falls in the month" to "competence month".

**File**: `packages/ui/src/ui/viewmodels/references.py`

1. `cards()` unpacks the new tuple and passes `closing_day` to `CardRef`.

**File**: `packages/ui/src/ui/viewmodels/expense_form.py`

1. `_card_from_ref` uses `card.closing_day` instead of the hardcoded `1`. The stale docstring is updated.
2. `_due_dates_for` becomes `_schedule_for(draft, card)` returning due dates and competence. The credit branch calls `calculate_credit_schedule(draft.purchase_date, draft.ref_month, draft.ref_year, draft.total_installments, card.closing_day, card.due_day)`. The non-credit branch keeps the current helpers and sets competence to the due date month.
3. `build_preview` fills `reference_month` and `reference_year` on each `InstallmentPreviewLine`.
4. `_persist_installments` passes the line competence to `Installment`.
5. Credit with `card is None` keeps the current fallback path, unchanged.

**File**: `packages/ui/src/ui/viewmodels/expense_list.py`

1. `rows_for_period` calls `list_by_reference_period`. `map_installment_to_row`, `classify_installment_status` and the due date column keep using `installment.due_date`.
2. Module docstring and the Req 8.1 wording are updated to "grouped by competence month".

**Specs**: `.kiro/specs/card-management/` and the expense spec (the one that defines Req 8.1) are edited so the listing is described as grouped by competence month (Req 2.7). This is a documentation edit and is covered by a checklist task, not a test.

**Versions** (the `versioning` rule; current values read from each `pyproject.toml`):

- `packages/core` 0.2.0 to 0.3.0 (new function, MINOR)
- `packages/db` 0.5.0 to 0.6.0 (new columns, migrations, repository method, MINOR)
- `packages/ui` 0.7.0 to 0.8.0 (new DTO field and behavior, MINOR)
- `apps/desktop` 0.3.0 to 0.3.1 (log text only, PATCH)
- Root `pyproject.toml` and any `__version__`: grep for the current version string and update every occurrence.
- Run `uv sync` and commit `uv.lock` with the change.

## Testing Strategy

### Validation Approach

Two phases: surface counterexamples on the unfixed code, then verify the fix and preservation. All commands go through `uv`. The order is fixed by the TDD rules:

1. Run `uv run pytest` on the untouched repository. The suite MUST be green before anything else.
2. Write the **entire** new test suite for the feature first (core, db, migrations, ui, desktop). Run `uv run pytest` as a checkpoint and confirm the new tests are RED for the right reason (missing import `calculate_credit_schedule`, missing `list_by_reference_period`, missing `reference_month` column, missing `closing_day` in `CardRef`, assertion mismatch on dates). Existing tests must still pass at this checkpoint.
3. Only then implement, task by task (core, domain/model/mapper, repositories, migrations 002 and 003, backup, CardRef and list_all, form, listing) until green.
4. Run the full suite again. No existing test is deleted, commented out or weakened. If a contract change forces a setup edit (for example a test that builds `CardRef` positionally or asserts the 4-tuple of `list_all`), the new contract test comes first, and the final report states which setup changed and that no assertion was touched.
5. Bump versions, run `uv sync`, include `uv.lock`.

### Exploratory Bug Condition Checking

**Goal**: Surface counterexamples that demonstrate the bug BEFORE implementing the fix and confirm the root cause.

**Test Plan**: Write tests for the pure schedule, the listing and the form, and run them on the UNFIXED code.

**Test Cases**:
1. **Schedule example**: `calculate_credit_schedule(date(2026,11,10), 11, 2026, 1, 3, 11)` returns due 11/12/2026, competence 11/2026 (fails: function missing).
2. **Before-closing example**: purchase 01/11/2026 gives due 11/11/2026 (fails: function missing).
3. **Listing by competence**: save an installment with due 11/12/2026 and competence November, and assert it is listed for November and not December (fails: no competence column or query).
4. **CardRef closing day**: `ReferencesViewModel.cards()` returns the real `closing_day` (fails: field missing, hardcoded 1).
5. **Form preview**: purchase 10/11/2026, card closing 3, due 11 previews 11/12/2026 (may pass by coincidence); purchase 01/11/2026 previews 11/11/2026 (fails on unfixed code, which gives 11/12).

**Expected Counterexamples**:
- Credit installments are listed in the due month, and 01/11/2026 purchases get a December due date.
- Possible causes: missing competence column, `calculate_due_dates` ignoring `purchase_date` and `closing_day`, hardcoded `closing_day=1`.

### Fix Checking

**Goal**: For all credit inputs, the fixed code produces the expected schedule and listing.

**Pseudocode:**
```
FUNCTION expectedBehavior(result, input)
  purchase := input.purchase_date OR date(input.ref_year, input.ref_month, 1)
  closing  := month(purchase) IF day(purchase) <= input.closing_day ELSE month(purchase) + 1
  due_base := closing IF input.due_day > input.closing_day ELSE closing + 1
  FOR n IN 1..input.total_installments DO
    ASSERT result[n].due_date = clamp_day(due_base + (n-1), input.due_day)
    ASSERT (result[n].reference_month, result[n].reference_year) = month(purchase) + (n-1)
  END FOR
  RETURN true
END FUNCTION

FOR ALL input WHERE isBugCondition(input) DO
  result := calculate_credit_schedule'(input)
  ASSERT expectedBehavior(result, input)
END FOR
```

### Preservation Checking

**Goal**: For all non-credit inputs, results match the original code.

**Pseudocode:**
```
FOR ALL input WHERE NOT isBugCondition(input) DO
  ASSERT originalDueDates(input) = fixedDueDates(input)
  ASSERT fixedCompetence(input) = month(fixedDueDates(input))
END FOR
```

**Testing Approach**: Property-based testing with Hypothesis (already used in the repo) generates many dates, closing days and due days. It catches calendar edge cases (leap years, due_day 31, year rollover) that hand-written cases miss.

**Test Plan**: Observe the unfixed behavior of `calculate_due_dates`, pix, boleto, cash and debit previews and the status classification, then pin it with tests that must stay green after the fix.

**Test Cases**:
1. **Non-credit preview preservation**: pix, boleto, cash and card debit previews keep their due dates, and saved rows get competence equal to the due month.
2. **calculate_due_dates preservation**: the existing `tests/core/test_due_date.py` stays unchanged and green.
3. **Status and due column preservation**: `classify_installment_status` and `due_date_display` still come from `due_date`.
4. **Payment link preservation**: after migration 003, `payment.installment_id` values and installment ids are identical.

### Unit Tests

- `calculate_credit_schedule`: both spec examples, closing_day boundary (`day == closing_day`), `due_day > closing_day` and `<=`, year rollover, February clamping with leap year, missing purchase date fallback, invalid arguments with messages containing the value.
- Mapper: competence taken from the domain when present, derived from `due_date` when `None`.
- `InstallmentRepository.list_by_reference_period`: filters by competence, orders by `due_date` then `number`, returns `[]` for empty periods.
- `CardRepository.list_all`: includes `closing_day`. `CardRef` carries it through `ReferencesViewModel.cards()`.
- Backup: creates a timestamped file and a log record when revisions are pending, does nothing when the database is at head, does nothing for a fresh install, aborts the migration if the copy fails.
- Migration 002: columns exist, backfill equals the `due_date` month and year, NOT NULL and index present.
- Migration 003: credit with `purchase_date` is recalculated, other expenses untouched, ids and payments preserved, second run is a no-op.

### Property-Based Tests

- For any valid purchase date, `closing_day`, `due_day` and installment count, `calculate_credit_schedule` matches the reference oracle in Fix Checking, and due dates are strictly increasing by month.
- For any non-credit configuration, competence equals the due date month and due dates equal the original helpers.
- For any generated set of credit installments, migration 003 applied twice equals applied once (idempotence), and the set of installment ids is unchanged.

### Integration Tests

- Full flow: save a credit expense on 10/11/2026 (closing 3, due 11) through `ExpenseFormViewModel.save`, then `InstallmentListViewModel.rows_for_period(2026, 11)` shows it with due date 11/12/2026, and December does not show installment 1.
- Upgrade a database built at revision 001 containing credit and non-credit expenses and payments through `run_migrations`, and assert the backup file exists, data is corrected, and payments still resolve to the same installments.
- Desktop `bootstrap_database` on an existing database at 001 creates a backup and migrates, and on a fresh database seeds without creating a backup.

## Second Round: Preview Refresh and Invoice Competence Rule

Two defects were reported after the first round (tasks 1 to 15, completed). This section extends the design; the text above stays as history. Where it conflicts with this section (competence = purchase month, and the fallback to day 1 of the reference month), this section wins by explicit user authorization.

### Defect A: preview not refreshed when dates change

**Root cause (confirmed by reading code):** in `packages/ui/src/ui/windows/expense_dialog.py`, `_connect_signals` connects amount, installments, current installment, value type, modality and payment method to `refresh_preview`, but not `purchase_date_edit.textChanged` nor `due_date_edit.textChanged`. A preview computed with an empty purchase date (fallback) stays on screen after the user types 10/11/2026. Save recomputes, so persisted data is correct.

**Fix:** connect `purchase_date_edit.textChanged` and `due_date_edit.textChanged` to `refresh_preview` in `_connect_signals`. No change to view models. `refresh_preview` must tolerate partial text while typing (for example "10/1"); the existing date parsing path already treats unparseable text as empty, and the test pins this (no exception while typing).

### Defect B: competence rule

**Authoritative definition (user):** competence month M of a card covers purchases from day `closing_day+1` of M through `closing_day` of M+1. The invoice of M closes on `closing_day` of M+1 and is due on `due_day` after that closing.

**Formal rule** (`C` = competence of installment 1, months as (year, month)):

```
FUNCTION competenceOf(purchase_date, ref_month, ref_year, closing_day)
  IF purchase_date IS NULL THEN RETURN (ref_year, ref_month)
  IF day(purchase_date) > closing_day THEN RETURN (year, month)(purchase_date)
  RETURN (year, month)(purchase_date) - 1 month
END FUNCTION

FUNCTION expectedBehavior2(result, input)
  C        := competenceOf(input.purchase_date, input.ref_month, input.ref_year, input.closing_day)
  closing  := C + 1 month
  due_base := closing IF input.due_day > input.closing_day ELSE closing + 1 month
  FOR n IN 1..input.total_installments DO
    ASSERT result[n].(reference_year, reference_month) = C + (n-1) months
    ASSERT result[n].due_date = clamp_day(due_base + (n-1) months, input.due_day)
  END FOR
  RETURN true
END FUNCTION
```

**Equivalence with the previous due dates (purchase_date present):** previously the closing month was the purchase month if `day <= closing_day`, otherwise the next month. With the new rule the closing month is `C + 1`. For `day <= closing_day`, `C = purchase month - 1`, so `C + 1 = purchase month`. For `day > closing_day`, `C = purchase month`, so `C + 1 = purchase month + 1`. Both match the old closing month, so due dates do not change (Req 3.8). Only the competence changes, and only for `day <= closing_day`.

**Cases (closing_day=3, due_day=11):**

| Purchase | Competence | Closing | Due |
|---|---|---|---|
| 10/11/2026 | 11/2026 | 03/12/2026 | 11/12/2026 |
| 02/11/2026 | 10/2026 | 03/11/2026 | 11/11/2026 |
| 03/12/2026 | 11/2026 | 03/12/2026 | 11/12/2026 |
| 01/11/2026 | 10/2026 | 03/11/2026 | 11/11/2026 |
| none, ref 11/2026 | 11/2026 | 03/12/2026 | 11/12/2026 |

**Fallback definition (no purchase_date):** the user chose a reference month, so the competence is exactly `ref_month/ref_year` and the due date is the invoice of that competence (closing on `closing_day` of `ref_month + 1`). This is defined directly from the competence, not through a synthetic purchase date, because a synthetic day `closing_day + 1` does not exist when `closing_day` is 31. Consequence: the fallback due date can differ from the first-round fallback (day 1 of the reference month gave due 11/11 for closing 3, now 11/12). This is intended and covered by tests. Migration 003/004 never select rows without a purchase date, so stored data is not affected.

**File:** `packages/core/src/core/services/due_date.py`
- Replace `_closing_month(purchase, closing_day)` by `_competence_month(purchase, ref_month, ref_year, closing_day) -> tuple[int, int]` (year, month) implementing `competenceOf`, with the early return for the missing purchase date.
- `_due_base_month` now receives the closing month `_advance_month(*competence, 1)`; its logic (`due_day > closing_day`) is unchanged.
- `calculate_credit_schedule` builds competence from `_competence_month` plus `step`, and due dates from the due base plus `step`. Signature and return type unchanged. `_effective_purchase_date` is removed if unused, with a test pinning the new fallback instead.
- Update docstrings and examples (the existing example `date(2026, 11, 10)` stays valid: competence 11/2026, due 11/12/2026).

**File:** `packages/db/src/db/migrations/versions/004_fix_credit_competence.py` (revision `004`, down `003`)
- Selection, skip, log and idempotence semantics are the same as migration 003: credit installments (`payment_method.type = 'card'`, modality `credit` or `NULL`) of expenses with `purchase_date IS NOT NULL`, grouped by expense, calling `calculate_credit_schedule` with the stored values and the card `closing_day`/`due_day`. Rows with `number > total_installments` or without a card are skipped and logged with ids and values. Updates use `WHERE id=? AND (due_date != ? OR reference_month != ? OR reference_year != ?)`; ids never change, so payments stay linked.
- `downgrade`: no-op with a comment; the pre-migration backup (`backup_database_before_migrations`) is the rollback path.
- **Shared helper decision:** the recalculation code of 003 moves to a private module `packages/db/src/db/migrations/_credit_recalc.py` (function `recalculate_credit_installments(connection, logger) -> RecalcReport`), imported by 003 and 004. Revision modules start with digits and should not import each other. Behavior of 003 changes only through the core function it already imports.
- **Choice for 003:** 003 keeps importing the core function (no frozen copy of the old rule). On a fresh upgrade, 003 therefore writes the new rule and 004 finds nothing to change (idempotent no-op). On the user database, where 003 already ran with the old rule, 004 corrects the data. The cost is that the 003 test expectations change to the new rule (listed in the tasks); a frozen 003 would keep the wrong rule in the code path for no benefit. Alembic does not re-run 003 on the user database.

**Existing tests that encode the old rule (explicit contract change, user authorized):**
1. `tests/core/test_credit_schedule.py`: example purchase 01/11/2026 (closing 3, due 11) competence November becomes October; boundary `day == closing_day` competence; the fallback without purchase date (due date and competence); the Hypothesis oracle (competence part and fallback) is replaced by the oracle in `expectedBehavior2`.
2. `tests/ui/test_credit_competence_flow.py`: preview 01/11/2026 competence/`reference_month`, and the integration flow expectations that depend on competence of purchases on day <= closing_day.
3. `tests/ui/test_expense_form_competence.py`: persisted `reference_month/reference_year` for purchases on day <= closing_day and the credit-without-purchase-date preview/save.
4. `tests/db/test_migration_003.py`: expected `reference_month/reference_year` after 003 for purchases on day <= closing_day (the recalculation now uses the new rule); the Hypothesis idempotence property uses the new oracle.
5. `tests/desktop/test_bootstrap_backup.py`: expected competence after the full upgrade for purchases on day <= closing_day, and any assertion of head revision `003` (becomes `004`).
6. Any db test asserting the Alembic head or revision list (`"003"`) is updated to `"004"`. Only the expected values change, never the intent of the assertion.

Due-date assertions for purchases with a purchase_date do not change. The fallback due-date assertions change as described above.

### Versions (second round)

Read the current values first. Expected: `packages/core` 0.3.0 to 0.3.1, `packages/db` 0.6.0 to 0.6.1, `packages/ui` 0.8.0 to 0.8.1, `apps/desktop` 0.3.1 to 0.3.2 including `apps/desktop/src/desktop/__init__.py` `__version__`. All PATCH, per the user instruction. Run `uv sync` and keep `uv.lock` in the same commit.

### Testing Strategy (second round)

TDD order is the same as the first round: baseline green, write ALL new and changed tests (RED), RED checkpoint with `uv run pytest`, then implementation, version bump, final checkpoint.

**Exploratory tests (RED on current code):**
- Qt dialog test in `tests/ui` following `test_expense_dialog.py`: card Nubank closing 3 / due 11, empty purchase date, then type `10/11/2026`; assert the preview label contains `11/12/2026`. Fails on current code because `textChanged` is not connected.
- Core cases from the table above (02/11, 03/12, 01/11 competence; fallback).
- Migration 004 on a database that ran 003 with the old rule.

**Fix checking:** Hypothesis oracle `expectedBehavior2` for any purchase date 2000..2100, closing_day 1..31, due_day 1..31, installments 1..48, with and without purchase date. Includes closing_day=31 and February clamping.

**Preservation checking:** for any purchase date, due dates equal the previous rule (oracle copied from the first-round implementation, kept as a test-local function); competence equals the old value when `day > closing_day`; non-credit schedules unchanged; other signals still refresh the preview; migration 004 twice equals once, ids and payments unchanged, non-credit and purchase-less rows untouched.

**Unit tests:** `refresh_preview` while typing a partial date does not raise; `_connect_signals` wiring for both date fields; 004 skip/log behavior; 003 and 004 produce identical data when run in sequence on a fresh database.

**Integration tests:** save a credit expense on 02/11/2026 (closing 3, due 11) and list: competence October, due 11/11/2026; upgrade a database that ran 003 with the old rule through `run_migrations` and check backup, corrected data and payment links.
