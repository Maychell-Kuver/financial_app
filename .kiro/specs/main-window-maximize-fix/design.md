# Main Window Maximize Bugfix Design

## Overview

The filter bar of the expenses page (`ExpenseFilterBar`) is a single `QHBoxLayout`. It holds the four "label + combo" pairs, a stretch, the summary label, the total label and the "Limpar filtros" link. Since the total label arrived (ui 0.36.0), its text adds about 420 px to the row's minimum width. During `show` the window's minimum width rises from 1198 px to 1388 px, Qt resizes the window to that minimum, and Windows drops the maximized geometry (Current Behavior 1.1 and 1.2).

The fix splits the bar into two rows. Row 1 holds the combos. Row 2 holds the summary, the total and the link. The total label also turns on word wrap, so its minimum width is one word instead of its whole text. The bar's minimum width then comes from row 1 alone, the window keeps the minimum it had before `show`, and the maximize goes through (Expected Behavior 2.1 and 2.2).

### Key decisions

- **Two rows instead of an elided label.** The user chose this option. The total and its breakdown stay fully readable, and no text hides in a tooltip.
- **Word wrap on the total label.** Row 2 alone would only move the problem, because summary + long total + link could still exceed row 1 on narrow screens or with large fonts. With word wrap, the bar's minimum width no longer depends on the total text. On a wide screen the text still fits on one line.
- **Summary label unchanged.** Its texts and behavior stay the same (Unchanged Behavior 3.1). It was already on the single row before 0.36.0 without breaking the maximize, so it is out of scope.
- **No change to `MainWindow` or `desktop.main`.** `showMaximized()` was correct. The window only stopped honoring it because its minimum size grew during `show`.
- **Version.** Bug fix with no new feature or interface: PATCH bump of `ui` from 0.36.0 to 0.36.1. `desktop` stays at 0.13.0.

## Glossary

- **Filter bar**: `ExpenseFilterBar`, the widget between the month selector and the expenses table.
- **Total text**: the text of `total_label`, produced by `format_totals`, for example `Total: R$ 3.728,39 (Pendente R$ 2.673,70 · Pago R$ 1.054,69)`.
- **Short total**: `Total: R$ 0,00` (no rows).
- **Long total**: `Total: R$ 999.999,99 (Vencido R$ 999.999,99 · Pendente R$ 999.999,99 · Pago R$ 999.999,99)`, built with `format_totals`.
- **Minimum width**: `minimumSizeHint().width()` of a widget, the width its layout cannot go below.
- **Available screen**: `screen().availableGeometry()`, the screen minus the taskbar.

## Bug Details

### Bug Condition

The bug happens when the window is shown with a total text whose width pushes the filter bar's single row past the window's minimum width computed before `show`.

```pascal
FUNCTION isBugCondition(T)
  INPUT: T, the total text shown in total_label
  OUTPUT: boolean

  RETURN minimumWidth(filter_bar with T) > minimumWidth(filter_bar with short total)
END FUNCTION
```

On the unfixed code this holds for every total text with a status breakdown, because the label sits on the combos' row and cannot shrink.

### Examples

Measured with the real Windows platform, base font 12 pt, the user's database (53 installments) and a 2560×1032 available screen:

| Case | Bar minimum width | Window minimum width | Window after `showMaximized()` |
|---|---|---|---|
| Total shown (0.36.0) | 1370 px | 1388 px | 1388×639, `isMaximized()` True |
| Total label hidden | 945 px | 1198 px | 2560×1009 |

The event trace of the failing case shows the order: `WindowStateChange` to maximized at 1198×639, `Show` with the minimum already at 1388, then `Resize` to 1388×639 with the window state briefly back to normal.

## Expected Behavior

- The window shown with `showMaximized()` fills the available screen whatever the total text (2.1).
- The filter bar's minimum width with the long total equals its minimum width with the short total. The summary, the total and the link sit on a second row below the combos (2.2).
- The regression tests fail when a long total raises the bar's or the window's minimum width, or makes the window's minimum width exceed the available screen width (2.3).

### Preservation Requirements

- Summary and total texts, and when they change (filter, clear, month change), stay the same (3.1).
- The "Limpar filtros" link stays hidden without an active filter and visible with one (3.2).
- Combos emit `filter_changed` with the same `ExpenseFilter`, and `set_options` stays silent (3.3).
- On the offscreen platform the window still opens maximized and no larger than the screen (3.4).
- The existing ui and desktop tests pass without deleted or weakened assertions (3.5).

## Hypothesized Root Cause

Confirmed by measurement, not only hypothesized:

1. `total_label` is added to the same `QHBoxLayout` as the combos and the summary (`_build_layout` in `expense_filter_bar.py`).
2. A `QLabel` without word wrap reports its full text width as its minimum width, so the row cannot shrink below combos + summary + total + link.
3. The labels' final size hint is only known once the widget is polished during `show`. The window's minimum width therefore rises after `showMaximized()` has set the maximized state.
4. Qt then resizes the window to the new minimum. On Windows that resize replaces the maximized geometry, while Qt's window state flag still says maximized.
5. The test added afterwards did not catch it: the offscreen platform ignores the minimum size during maximize, and the empty test database renders the short total.

## Correctness Properties

Hypothesis-style generated tests do not fit this defect: it is a widget layout regression whose outcome depends on font metrics, not a pure function over generated inputs. Each property below is checked by example tests on the offscreen platform, comparing the same widget with a short and a long total.

### Property 1: Fix checking, the bar's minimum width ignores the total text

*For the* filter bar filled with realistic options, its minimum width with the long total equals its minimum width with the short total.

**Validates: Requirements 2.2, 2.3**

### Property 2: Fix checking, the window's minimum width ignores the total text

*For the* main window with at least one saved expense, its minimum width with the long total equals its minimum width with the short total, and is at most the available screen width.

**Validates: Requirements 2.1, 2.3**

### Property 3: Preservation checking, behavior outside the layout is unchanged

*For every* existing filter bar, filter and window size test, the result is the same before and after the fix.

**Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5**

## Fix Implementation

### Changes Required

#### `packages/ui/src/ui/widgets/expense_filter_bar.py`

- `_build_layout()` builds a `QVBoxLayout` with two rows, using two helpers so each function stays within 4 to 20 lines:
  - `_build_combo_row() -> QHBoxLayout`: the four "Title:" labels and combos, then a stretch.
  - `_build_result_row() -> QHBoxLayout`: `summary_label`, `total_label`, a stretch, `clear_button`.
- The outer layout keeps the default margins, so the bar stays aligned with the month selector and the table.
- `__init__` calls `self.total_label.setWordWrap(True)` right after creating the label, with a comment explaining why: its full text width used to raise the window's minimum width during `show` and cancel `showMaximized` on Windows.
- The module docstring and the class docstring describe the two rows.
- Public interface unchanged: `payment_combo`, `category_combo`, `debtor_combo`, `status_combo`, `summary_label`, `total_label`, `clear_button`, `filter_changed`, `current_filter()`, `set_options()`, `set_result_count()`, `set_totals()`.

#### `packages/ui/pyproject.toml`, `uv.lock`, `tests/test_versions.py`

- PATCH bump of `ui` to 0.36.1, with the pin in `tests/test_versions.py` updated first and a comment line added to its history block.

#### Not changed

- `ui.expense_filter` (`summarize_totals`, `format_totals`).
- `MainWindow` (`_refresh_table`, `_build_layout`) and `desktop.main`.

### Architecture

```mermaid
flowchart TB
  subgraph ExpenseFilterBar [ExpenseFilterBar - QVBoxLayout]
    subgraph Row1 [Row 1 - QHBoxLayout]
      A[Forma de pagamento + combo] --> B[Categoria + combo] --> C[Devedor + combo] --> D[Status + combo] --> E[stretch]
    end
    subgraph Row2 [Row 2 - QHBoxLayout]
      F[summary_label] --> G["total_label (word wrap)"] --> H[stretch] --> I[clear_button]
    end
    Row1 --> Row2
  end
```

### Data models and error handling

No data model changes and no new error path. Logging is unchanged.

## Testing Strategy

### Validation Approach

Write the fix checking tests first and confirm they fail on the unfixed code. Then confirm the preservation tests pass on the unfixed code, apply the fix, and run the full suite. Offscreen font metrics differ from Windows, so the tests compare the same widget with a short and a long total instead of asserting fixed pixel values.

### Exploratory Bug Condition Checking

`test_a_long_total_does_not_widen_the_bar` is the exploration test. On the unfixed code the offscreen probe already measured a bar minimum width of 2576 px with a real total against 1610 px without it, so the test must fail with a clear width difference.

### Fix Checking

In `tests/ui/test_expense_filter_bar.py`:

- `test_a_long_total_does_not_widen_the_bar`: with `_OPTIONS`, the bar's minimum width with the long total equals the width with the short total (Property 1).
- `test_summary_total_and_link_sit_below_the_combos`: after `show()` with an active filter (link visible), the top of `summary_label`, `total_label` and `clear_button` is at or below the bottom of `payment_combo` (Requirement 2.2).

In `tests/ui/test_main_window_size.py`:

- `test_a_long_total_does_not_raise_the_window_minimum_width`: with one saved expense, the window's minimum width with the long total equals the width with the short total (Property 2).
- `test_window_minimum_width_with_a_long_total_fits_the_screen`: with the long total, the window's minimum width is at most the available screen width (Property 2).

### Preservation Checking

The existing tests in `tests/ui/test_expense_filter_bar.py`, `tests/ui/test_main_window_filter.py` and `tests/ui/test_main_window_size.py` run unchanged before and after the fix (Property 3). The full suite runs with `uv run pytest`.

### Unit Tests

The fix checking tests above are unit tests of `ExpenseFilterBar` and `MainWindow` on the `qt_app` fixture.

### Property-Based Tests

None, for the reason given in Correctness Properties.

### Integration Tests

Manual check on the user's machine: `uv run financas` must open the window filling the screen. Before the fix the probe measured 1388×639 on a 2560×1032 available screen. With the total label hidden it measured 2560×1009.
