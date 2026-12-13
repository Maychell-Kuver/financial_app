# Implementation Plan

## Overview

Fix the main window opening at its minimum size instead of maximized. The filter bar moves the summary, the total and the "Limpar filtros" link to a second row, and the total label wraps, so the total text no longer raises the window's minimum width during `show`.

## Tasks

- [x] 1. Baseline and exploration test (RED)
  - [x] 1.1 Confirm the suite is green before any change
    - Run `uv run pytest` at the repository root and confirm every test passes
    - Known baseline: `tests/ui/test_main_window_size.py::test_window_minimum_size_fits_the_screen` fails (1168x238 against the 800x800 offscreen screen) because the combo row alone is wider than 800 px. Task 1.3 resolves it, with the user's approval of option 2
    - _Requirements: 3.5_
  - [x] 1.3 Replace the 800 px offscreen screen assumption in the minimum size test
    - User-approved assertion change. In `tests/ui/test_main_window_size.py`, make `test_window_minimum_size_fits_the_screen` compare the window's `minimumSizeHint()` with a named constant `_SMALLEST_SUPPORTED_SCREEN = QSize(1280, 720)` instead of the offscreen screen size, and add a comment saying why (the offscreen screen is 800x800 and does not stand in for a real monitor)
    - Run `uv run pytest tests/ui/test_main_window_size.py` and the full `tests/ui` folder and confirm the suite is green
    - _Requirements: 3.5_
  - [x] 1.2 Write the bug exploration test for the filter bar width
    - In `tests/ui/test_expense_filter_bar.py`, add a `_LONG_TOTAL` built with `format_totals(TotalsSummary(...))` for Vencido, Pendente and Pago at 99_999_999 centavos each, and a short total `TotalsSummary(0, ())`
    - Add `test_a_long_total_does_not_widen_the_bar`: fill the bar with `_OPTIONS`, call `set_totals` with each summary and assert `minimumSizeHint().width()` is the same for both
    - Run it with `uv run pytest tests/ui/test_expense_filter_bar.py` and confirm it fails on a width difference (not on an import or setup error)
    - **Property 1: Fix checking, the bar's minimum width ignores the total text**
    - **Validates: Requirements 2.2, 2.3**
    - _Requirements: 1.2, 2.2, 2.3_

- [x] 2. Remaining fix checking tests (RED)
  - [x] 2.1 Write the second-row layout test
    - In `tests/ui/test_expense_filter_bar.py`, add `test_summary_total_and_link_sit_below_the_combos`: pick "Pix" in `payment_combo`, call `set_result_count(1, 3, ExpenseFilter(payment_method="Pix"))` so the link is visible, `show()` the bar, process events, then assert the top of `summary_label`, `total_label` and `clear_button` is at or below the bottom of `payment_combo`
    - _Requirements: 2.2_
  - [x] 2.2 Write the window minimum width tests
    - In `tests/ui/test_main_window_size.py`, save one expense through `ExpenseFormViewModel` (reuse `edit_draft` and the `refs` fixture from `tests/ui/edit_support.py`) so the total label is not empty
    - Add `test_a_long_total_does_not_raise_the_window_minimum_width`: set the short and then the long total on `window.filter_bar` and assert the window's `minimumSizeHint().width()` is the same
    - Add `test_window_minimum_width_with_a_long_total_fits_the_screen`: with the long total, assert the window's minimum width is at most `screen().availableGeometry().width()`
    - **Property 2: Fix checking, the window's minimum width ignores the total text**
    - **Validates: Requirements 2.1, 2.3**
    - _Requirements: 1.1, 1.3, 2.1, 2.3_
  - [x] 2.3 Pin the PATCH version in the version test
    - In `tests/test_versions.py`, change the `packages/ui/pyproject.toml` pin from 0.36.0 to 0.36.1 and add a history comment line for the filter bar maximize fix
    - _Requirements: 3.5_
  - [x] 2.4 Checkpoint: confirm the full RED
    - Run `uv run pytest` and confirm the only failures are the new tests from 1.2, 2.1 and 2.2 (width or position assertions) and the version pin from 2.3, and that every existing test still passes
    - **Property 3: Preservation checking, behavior outside the layout is unchanged**
    - **Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5**
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5_

- [x] 3. Implement the two-row filter bar (GREEN)
  - [x] 3.1 Split the bar layout into two rows
    - In `packages/ui/src/ui/widgets/expense_filter_bar.py`, read the whole file first, then make `_build_layout()` create a `QVBoxLayout` holding `_build_combo_row()` (titles, combos, stretch) and `_build_result_row()` (`summary_label`, `total_label`, stretch, `clear_button`)
    - Keep every public attribute and method and their behavior, and preserve the existing comments
    - Update the module and class docstrings to describe the two rows
    - _Requirements: 2.2, 3.1, 3.2, 3.3_
  - [x] 3.2 Turn on word wrap for the total label
    - Call `self.total_label.setWordWrap(True)` right after the label is created, with a comment explaining that its full text width raised the window's minimum width during `show` and cancelled `showMaximized` on Windows
    - _Requirements: 2.1, 2.2_
  - [x] 3.3 Run the filter bar and window tests
    - Run `uv run pytest tests/ui/test_expense_filter_bar.py tests/ui/test_main_window_size.py tests/ui/test_main_window_filter.py` and confirm they pass
    - _Requirements: 2.1, 2.2, 2.3, 3.1, 3.2, 3.3, 3.4_

- [x] 4. Version bump and final validation
  - [x] 4.1 Bump the ui version and refresh the lockfile
    - Change `version` in `packages/ui/pyproject.toml` from 0.36.0 to 0.36.1 and run `uv sync` so `uv.lock` records ui 0.36.1
    - _Requirements: 3.5_
  - [x] 4.2 Checkpoint: run the full suite
    - Run `uv run pytest` and confirm every test passes, with no existing assertion deleted or weakened
    - _Requirements: 2.1, 2.2, 2.3, 3.1, 3.2, 3.3, 3.4, 3.5_
  - [x] 4.3 Manual check on Windows
    - Ask the user to run `uv run financas` and confirm the window opens filling the screen (it opened at 1388×639 on a 2560×1032 available screen before the fix)
    - _Requirements: 2.1_

- [ ] 5. Follow-up: total on the right of the combo row (user feedback from 4.3)
  - [x] 5.1 Update the layout test and the version pin (RED)
    - User-approved assertion change. In `tests/ui/test_expense_filter_bar.py`, replace `test_summary_total_and_link_sit_below_the_combos` with `test_total_sits_right_of_the_combos_and_summary_below`: after `show()` and processing events, assert `total_label` is on the same row as `payment_combo` (its vertical center lies within the combo's top and bottom) and its left edge is at or right of the right edge of the last combo, and assert `summary_label` and `clear_button` tops are at or below the bottom of `payment_combo`
    - In `tests/test_versions.py`, change the `packages/ui/pyproject.toml` pin from 0.36.1 to 0.36.2 and extend the history comment
    - Run `uv run pytest` and confirm the new test and the version pin fail for the right reason, and the width tests still pass
    - _Requirements: 2.2, 3.5_
  - [x] 5.2 Move the total label to the combo row (GREEN)
    - In `packages/ui/src/ui/widgets/expense_filter_bar.py` (read it fully first), put `total_label` at the right end of `_build_combo_row()` after the stretch, right-aligned, keeping `setWordWrap(True)`. Give it a horizontal size policy of `Ignored` so its text width never counts toward the bar's or the window's minimum width. `_build_result_row()` keeps only `summary_label`, a stretch and `clear_button`
    - Keep the comment about why the total must not raise the minimum width, and update the docstrings
    - Run `uv run pytest tests/ui/test_expense_filter_bar.py tests/ui/test_main_window_size.py tests/ui/test_main_window_filter.py`; the long-total width tests must still pass
    - _Requirements: 2.1, 2.2, 2.3, 3.1_
  - [x] 5.3 Bump the ui version and run the full suite
    - Change `version` in `packages/ui/pyproject.toml` from 0.36.1 to 0.36.2, run `uv sync`, then `uv run pytest` and confirm everything passes
    - _Requirements: 3.5_
  - [~] 5.4 Manual check on Windows
    - Ask the user to run `uv run financas` and confirm the window is maximized and the total appears at the right of the combo row, not squeezed
    - _Requirements: 2.1_

- [ ] 6. Follow-up: one-line result summary on the left, clear link on the right (user feedback on 5.4)
  - [ ] 6.1 Write the tests for the one-line summary (RED)
    - User-approved assertion changes. Target text, for example: `50 de 50 gastos - R$ 1.000,00 (R$ 500,00 pagos e R$ 500,00 pendentes)`: count, total, then the per-status amounts in parentheses joined with " e ". Read `ui/expense_filter.py` (`format_totals`, `TotalsSummary`) and the existing tests first, keep the status order and the Vencido status, and omit statuses with zero amount. Update only the assertions that check the old text format, and say which ones changed
    - In `tests/ui/test_expense_filter_bar.py`, add tests: the count and total appear in one label (`summary_label`) on the second row, left aligned; `total_label` no longer sits in the combo row (it is removed or hidden, whichever the design keeps simplest); `clear_button` is at the right end of the second row and visible only when a filter is active; the long-total width tests still pass (the long text must not raise the bar's or the window's minimum width)
    - In `tests/test_versions.py`, change the `packages/ui` pin from 0.36.2 to 0.36.3 and extend the history comment
    - Run `uv run pytest` and confirm only these new or updated tests fail, for the right reason
    - _Requirements: 2.2, 3.5_
  - [ ] 6.2 Implement the one-line summary (GREEN)
    - In `packages/ui/src/ui/widgets/expense_filter_bar.py` and `ui/expense_filter.py` (read both fully first), build the single text, show it in `summary_label` on the second row with size policy `Ignored` horizontally and no word wrap, keep `clear_button` at the right end, and remove the total label from the combo row. Keep existing comments and update docstrings. Fix callers in `main_window.py` if needed
    - Run `uv run pytest tests/ui` and confirm it passes
    - _Requirements: 2.1, 2.2, 2.3, 3.1_
  - [ ] 6.3 Bump the ui version and run the full suite
    - Change `version` in `packages/ui/pyproject.toml` from 0.36.2 to 0.36.3, run `uv sync`, then `uv run pytest` and confirm everything passes
    - _Requirements: 3.5_
  - [ ] 6.4 Manual check on Windows
    - Ask the user to run `uv run financas` and confirm the layout
    - _Requirements: 2.1_

## Notes

- Tasks run in order. The whole RED (tasks 1 and 2) comes before any production code, as the project TDD rule requires.
- Tests compare a short and a long total on the same widget, because offscreen font metrics differ from Windows.
- No existing assertion is changed. The only edited pin is the ui version in `tests/test_versions.py`.
- Commit title in English, ending with ` - AI Generated`, with `uv.lock` in the same commit as the bump.
