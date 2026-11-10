# Design Document: installment-value-mode

## Overview

This feature adds two independent, combinable capabilities to the expense form
(`ExpenseDialog` + `ExpenseFormViewModel`), entirely within the `packages/ui`
layer:

1. **Value-type selector** — when `total_installments > 1`, a combo below the
   installments field lets the user choose whether the entered amount is the
   per-installment value or the total. The conversion happens at the view
   boundary (`draft_from_dialog`), so `ExpenseDraft.total_amount` always
   holds the full purchase total. When `total_installments = 1`, the combo is
   hidden and `value_type` defaults to `"total"`.

2. **Current installment spinbox** — always visible, defaulting to 1, with
   range 1 to `total_installments`. When N > 1, only installments N through M
   are persisted, but due dates are calculated as if the full plan existed and
   `Expense.total_amount` stores the full total.

The design principles from the existing architecture are preserved:

- **MVVM**: Qt only in views; viewmodels stay pure (no PySide6, no
  SQLAlchemy). New logic — visibility, preview marking, rendering, validation —
  lives in pure viewmodel functions testable without `QApplication`.
- **Centavos and ISO internally; reais and DD/MM/YYYY only at the boundary.**
- **Conversion at the view boundary**: `draft_from_dialog` multiplies the
  entered value by `total_installments` when `value_type = "installment"`,
  keeping the viewmodel and `ExpenseDraft.total_amount` mode-agnostic.
- **No schema changes**: `Expense` already has `total_amount` and
  `total_installments`; `Installment` already has `number`, `amount`, and
  `due_date`. The db repositories accept any `number`, so no signature changes.
- **TDD**: every new function or signature change gets a failing test first.

## Architecture

The architecture is unchanged — this is an additive extension to existing
`packages/ui` modules. No new files are required; all changes are field
additions to existing DTOs, parameter/return extensions to existing viewmodel
functions, one new pure function (`render_preview_text`), and widget/signal
additions to the existing dialog.

```
packages/ui/src/ui/
├── dto.py                           # +value_type, +current_installment on ExpenseDraft
│                                    # +is_existing on InstallmentPreviewLine
│                                    # +show_value_type on FieldVisibility
├── formatting.py                    # unchanged
├── viewmodels/
│   └── expense_form.py              # compute_visibility +total_installments param
│                                    # build_preview marks is_existing, new summary
│                                    # +render_preview_text (pure, multi-line)
│                                    # +_check_current_installment (validate rule)
│                                    # _validation_reason +current_installment check
│                                    # _persist_installments skips is_existing lines
│                                    # _build_summary +value_type, +current_installment
│                                    # _draft_for_part carries new fields (via replace)
└── windows/
    ├── _expense_dialog_build.py     # +value_type_combo, +current_installment_spin
    │                                # draft_from_dialog conversion logic
    │                                # +_value_type_of helper
    └── expense_dialog.py            # signal wiring for new widgets
                                     # refresh_visibility shows/hides value_type
                                     # refresh_preview uses render_preview_text
```

Dependency direction is preserved: `desktop → ui → core ← db`. The new logic
adds no new dependencies.

### Data Flow

```mermaid
flowchart TD
    subgraph View["ExpenseDialog (Qt)"]
        A["amount_edit"] -->|entered value| B["draft_from_dialog"]
        C["installments_spin"] -->|total_installments M| B
        D["current_installment_spin"] -->|N| B
        E["value_type_combo"] -->|installment / total| B
        C -->|valueChanged| F["refresh_visibility<br/>+ refresh_preview"]
        D -->|valueChanged| F
        E -->|currentIndexChanged| F
        A -->|textChanged| F
    end

    subgraph Boundary["View Boundary"]
        B -->|"value_type=installment:<br/>total = entered × M"| DRAFT["ExpenseDraft<br/>total_amount = full total<br/>value_type, current_installment"]
        B -->|"value_type=total:<br/>total = entered"| DRAFT
    end

    subgraph ViewModel["ExpenseFormViewModel (pure, Qt-free)"]
        DRAFT --> G["compute_visibility<br/>(+total_installments)"]
        DRAFT --> H["build_preview"]
        G -->|"FieldVisibility<br/>+show_value_type"| F
        H -->|"InstallmentPreview<br/>(M lines, is_existing flags)"| I["render_preview_text"]
        I -->|multi-line text| F
        DRAFT --> J["validate<br/>(+_check_current_installment)"]
        DRAFT --> K["save"]
    end

    H -->|"split_centavos<br/>(equal when installment,<br/>remainder when total)"| L["InstallmentPreviewLine<br/>number, amount, due_date,<br/>is_existing"]
    K -->|"_persist_installments<br/>skips is_existing=True"| M["Installment N..M<br/>in database"]
    DRAFT -->|"_draft_for_part (replace)<br/>carries value_type +<br/>current_installment"| K

    M --> DB[("Database")]
```

## Components and Interfaces

### DTO Changes — `ui/dto.py`

Three existing dataclasses gain fields. All additions have defaults so
existing constructors remain backward-compatible.

**`ExpenseDraft`** (mutable) — two new fields:

```python
@dataclass
class ExpenseDraft:
    # ... existing fields unchanged ...
    card: CardRef | None
    value_type: Literal["installment", "total"] = "total"
    current_installment: int = 1
```

- `value_type` — which value the user entered: `"installment"` (per-parcela)
  or `"total"` (valor total). Defaults to `"total"` (the current behavior:
  the entered value IS the total). The dialog overrides it to `"installment"`
  when the combo is visible and the user leaves the default selection.
- `current_installment` — the installment number the expense starts from
  (1 = new expense, N > 1 = in-progress). Defaults to 1 (current behavior).

**`InstallmentPreviewLine`** (frozen) — one new field:

```python
@dataclass(frozen=True)
class InstallmentPreviewLine:
    number: int
    amount_centavos: int
    due_date: date
    is_existing: bool = False
```

- `is_existing` — `True` for installments before `current_installment` (already
  paid, not persisted); `False` for installments N through M (to be created).
  Defaults to `False` so existing constructors produce the same lines as today.

**`FieldVisibility`** (frozen) — one new field:

```python
@dataclass(frozen=True)
class FieldVisibility:
    show_modality: bool
    show_debtor: bool
    show_value_type: bool = False
```

- `show_value_type` — `True` when `total_installments > 1`, driving the
  value-type combo visibility. Defaults to `False` (hidden, current behavior).

### Viewmodel Changes — `ui/viewmodels/expense_form.py`

#### `compute_visibility` — extended signature

Gains a `total_installments` parameter that drives `show_value_type`:

```python
def compute_visibility(
    payment_method_type: str,
    category_requires_debtor: bool,
    total_installments: int = 1,
) -> FieldVisibility:
    return FieldVisibility(
        show_modality=(payment_method_type == "card"),
        show_debtor=category_requires_debtor,
        show_value_type=(total_installments > 1),
    )
```

The new parameter defaults to 1 (selector hidden) so every existing call and
test in `test_field_visibility.py` keeps passing unchanged; no existing
assertion is touched. The dialog's `refresh_visibility` always passes the
spinbox value explicitly. The TDD flow writes the new test first (RED: the
new parameter does not exist yet → `TypeError`), then adds it (GREEN).

#### `_build_summary` — extended signature and format

Gains `value_type` and `current_installment` to produce the three summary
variants:

```python
def _build_summary(
    lines: tuple[InstallmentPreviewLine, ...],
    value_type: str,
    current_installment: int,
) -> str:
    """Render the preview summary with value-type and start-from support."""
    count = len(lines)
    first = lines[0]
    base = f"{count}x de {centavos_to_reais_str(first.amount_centavos)}"

    if value_type == "installment":
        # All installments are equal in installment mode, so the total is
        # count × the per-installment amount. (Req 6.4)
        total = count * first.amount_centavos
        base += f" (Total: {centavos_to_reais_str(total)})"

    if current_installment > 1:
        nth = lines[current_installment - 1]
        base += f" — a partir da {current_installment}ª em {date_to_br(nth.due_date)}"
    else:
        base += f" — 1ª em {date_to_br(first.due_date)}"

    return base
```

Summary variants:

| Condition | Summary format |
|---|---|
| `value_type="total"`, N=1 (default) | `12x de R$ 83,34 — 1ª em 10/10/2026` |
| `value_type="installment"`, N=1 | `12x de R$ 100,00 (Total: R$ 1.200,00) — 1ª em 10/10/2026` |
| `value_type="total"`, N=5 | `12x de R$ 83,34 — a partir da 5ª em 10/02/2027` |
| `value_type="installment"`, N=5 | `12x de R$ 100,00 (Total: R$ 1.200,00) — a partir da 5ª em 10/02/2027` |

#### `build_preview` — is_existing marking and new summary

The method already computes all M lines via `split_centavos` and
`_due_dates_for`. The changes are:

1. Mark each line with `is_existing = (line_number < draft.current_installment)`.
2. Pass `value_type` and `current_installment` to `_build_summary`.

```python
def build_preview(
    self, draft: ExpenseDraft, card: CardRef | None
) -> InstallmentPreview:
    reason = _validation_reason(draft)
    if reason is not None:
        return _invalid(reason)
    try:
        due_dates = _due_dates_for(draft, card)
    except ValueError as exc:
        return _invalid(str(exc))
    amounts = split_centavos(draft.total_amount, draft.total_installments)
    lines = tuple(
        InstallmentPreviewLine(
            number=i + 1,
            amount_centavos=amount,
            due_date=due,
            is_existing=(i + 1 < draft.current_installment),
        )
        for i, (amount, due) in enumerate(zip(amounts, due_dates))
    )
    return InstallmentPreview(
        valid=True,
        lines=lines,
        summary=_build_summary(lines, draft.value_type, draft.current_installment),
    )
```

The amounts are always `split_centavos(draft.total_amount, M)`. When
`value_type="installment"`, `total_amount = entered × M` (set by
`draft_from_dialog`), so `split_centavos` produces equal parts with no
remainder — the requirement "all installments equal, no remainder" (1.5, 7.4)
is satisfied naturally by the math. When `value_type="total"`, the remainder
lands on the first installment (existing behavior, 1.6, 7.5). The viewmodel
does not branch on `value_type` for amounts — the difference is entirely in
what `total_amount` contains after the view-boundary conversion.

#### `render_preview_text` — new pure function

Converts an `InstallmentPreview` into multi-line display text for the QLabel.
Pure, Qt-free, testable without `QApplication`:

```python
def render_preview_text(preview: InstallmentPreview) -> str:
    """Render a preview as multi-line text: summary + one line per installment.

    Existing installments (is_existing=True) are prefixed with ✓ and suffixed
    with (paga); new installments show as 'N/M — R$ X — DD/MM/YYYY'.
    """
    if not preview.valid:
        return preview.summary
    line_count = len(preview.lines)
    body = "\n".join(
        _render_preview_line(line, line_count) for line in preview.lines
    )
    return f"{preview.summary}\n{body}"


def _render_preview_line(line: InstallmentPreviewLine, total: int) -> str:
    """Render one line: '✓ N/M — R$ X — DD/MM/YYYY (paga)' or 'N/M — R$ X — DD/MM/YYYY'."""
    base = (
        f"{line.number}/{total}"
        f" — {centavos_to_reais_str(line.amount_centavos)}"
        f" — {date_to_br(line.due_date)}"
    )
    if line.is_existing:
        return f"✓ {base} (paga)"
    return base
```

#### `_validation_reason` — current_installment range check

Extended to reject `current_installment` outside `[1, total_installments]`,
making the preview invalid before the user saves:

```python
def _validation_reason(draft: ExpenseDraft) -> str | None:
    if draft.total_amount <= 0:
        return f"Valor inválido: {draft.total_amount}. Informe um valor maior que zero."
    if draft.total_installments < 1:
        return f"Parcelas inválidas: {draft.total_installments}. Informe ao menos 1."
    if not (1 <= draft.current_installment <= draft.total_installments):
        return (
            f"Parcela atual inválida: {draft.current_installment}"
            f" de {draft.total_installments}."
            f" Informe um valor entre 1 e {draft.total_installments}."
        )
    return None
```

#### `validate` — new rule `_check_current_installment`

Added to the `_VALIDATION_RULES` tuple. Guards only when
`total_installments >= 1` to avoid double-reporting alongside
`_check_installments`:

```python
def _check_current_installment(draft: ExpenseDraft) -> str | None:
    """Reject current_installment outside [1, total_installments] (Req 4.1)."""
    if draft.total_installments < 1:
        return None  # already caught by _check_installments
    if 1 <= draft.current_installment <= draft.total_installments:
        return None
    return (
        f"Parcela atual inválida: {draft.current_installment}"
        f" de {draft.total_installments}."
        f" Informe um valor entre 1 e {draft.total_installments}."
    )
```

The `_VALIDATION_RULES` tuple gains `_check_current_installment` after
`_check_installments`:

```python
_VALIDATION_RULES = (
    _check_name,
    _check_total_amount,
    _check_installments,
    _check_current_installment,   # new
    _check_ref_month,
    _check_required_date,
    _check_split,
)
```

#### `_persist_installments` — skip is_existing lines

A single `if line.is_existing: continue` guard. Same code path for single and
split saves; same for N=1 (no existing lines) and N>1:

```python
def _persist_installments(
    session: Session, expense_id: int, preview: InstallmentPreview
) -> None:
    """Insert one Installment per non-existing preview line (Req 7.1)."""
    inst_repo = InstallmentRepository(session)
    for line in preview.lines:
        if line.is_existing:
            continue
        inst_repo.add(
            Installment(
                expense_id=expense_id,
                number=line.number,
                amount=line.amount_centavos,
                due_date=line.due_date,
            )
        )
```

Installment numbers are NOT renumbered — they keep their plan positions (N,
N+1, ..., M), satisfying Req 7.2.

#### `_draft_for_part` — carries new fields automatically

Uses `dataclasses.replace`, which preserves all fields not overridden.
`value_type` and `current_installment` are shared across parts (Req 8.6), so
no change is needed to the function body:

```python
def _draft_for_part(draft: ExpenseDraft, part: Expense) -> ExpenseDraft:
    # replace preserves value_type and current_installment automatically
    return replace(draft, total_amount=part.total_amount, debtor_id=part.debtor_id)
```

Each split part gets its own `total_amount` from `split_expense`, and
`build_preview` for that part uses `split_centavos(part.total_amount, M)`.
When `value_type="installment"`, `part.total_amount` may not be a multiple of
M, so that part's installments may carry a remainder on the first line — this
is the natural behavior for split (the per-part total is divided among M
installments, and the remainder lands on the first).

### View Changes

#### New widgets — `_expense_dialog_build.py`

```python
_VALUE_TYPES: tuple[tuple[str, str], ...] = (
    ("Valor da parcela", "installment"),
    ("Valor total", "total"),
)
```

In `_attach_widgets`, two new widgets are created:

```python
dialog.value_type_combo = _build_value_type_combo(dialog)
dialog.value_type_label = QLabel("Tipo de valor", dialog)
dialog.current_installment_spin = QSpinBox(dialog)
dialog.current_installment_spin.setRange(1, 1)   # max updated dynamically
dialog.current_installment_spin.setValue(1)
```

`_build_value_type_combo` follows the same pattern as `_build_modality_combo`:
two items with string codes as item data, defaulting to index 0
("Valor da parcela").

In `_lay_out_form`, the new widgets are inserted below the installments row:

```python
form.addRow("Parcelas", dialog.installments_spin)
form.addRow("Parcela atual", dialog.current_installment_spin)
form.addRow(dialog.value_type_label, dialog.value_type_combo)
```

The value-type row is hidden by default (when `total_installments = 1`) via
`refresh_visibility`. The current-installment spin is always visible.

#### `draft_from_dialog` — conversion at the view boundary

```python
def draft_from_dialog(
    dialog: "ExpenseDialog", refs: DialogReferences, card: CardRef | None
) -> ExpenseDraft:
    method = _payment_method_of(dialog, refs)
    purchase_date = _parse_optional_date(dialog.purchase_date_edit.text())
    user_due_date = _parse_optional_date(dialog.due_date_edit.text())
    reference = purchase_date or user_due_date or date.today()
    requires_debtor = _requires_debtor(dialog, refs)

    total_installments = dialog.installments_spin.value()
    entered_value = reais_str_to_centavos(dialog.amount_edit.text())
    value_type = _value_type_of(dialog, total_installments)

    # View-boundary conversion (Req 1.5, 8.5): installment mode multiplies
    # so the draft always carries the full purchase total.
    if value_type == "installment":
        total_amount = entered_value * total_installments
    else:
        total_amount = entered_value

    return ExpenseDraft(
        name=dialog.name_edit.text(),
        total_amount=total_amount,
        ref_month=reference.month,
        ref_year=reference.year,
        person_id=dialog.person_combo.currentData(),
        category_id=dialog.category_combo.currentData(),
        payment_method_id=method.id,
        payment_method_type=method.type,
        total_installments=total_installments,
        purchase_date=purchase_date,
        user_due_date=user_due_date,
        modality=_modality_of(dialog, method.type),
        debtor_id=_debtor_of(dialog, requires_debtor),
        split=False,
        split_debtor_ids=[],
        card=card,
        value_type=value_type,
        current_installment=dialog.current_installment_spin.value(),
    )


def _value_type_of(dialog: "ExpenseDialog", total_installments: int) -> str:
    """Return 'installment' or 'total'; defaults to 'total' when the combo is hidden."""
    if total_installments <= 1:
        return "total"
    return dialog.value_type_combo.currentData()
```

#### Signal wiring — `expense_dialog.py`

`_connect_signals` gains two connections:

```python
def _connect_signals(self) -> None:
    self.payment_method_combo.currentIndexChanged.connect(self._on_fields_changed)
    self.category_combo.currentIndexChanged.connect(self.refresh_visibility)
    self.amount_edit.textChanged.connect(self.refresh_preview)
    self.installments_spin.valueChanged.connect(self._on_installments_changed)
    self.current_installment_spin.valueChanged.connect(self.refresh_preview)
    self.value_type_combo.currentIndexChanged.connect(self.refresh_preview)
    self.button_box.accepted.connect(self.on_accept)
    self.button_box.rejected.connect(self.reject)
```

A new handler keeps the current-installment spin range in sync with the
installments spin, clamping the value if it exceeds the new max:

```python
def _on_installments_changed(self) -> None:
    """Installments change affects value-type visibility, spin range, and preview."""
    total = self.installments_spin.value()
    self.current_installment_spin.setMaximum(total)
    if self.current_installment_spin.value() > total:
        self.current_installment_spin.setValue(total)
    self.refresh_visibility()
    self.refresh_preview()
```

#### `refresh_visibility` — extended

Passes `total_installments` to `compute_visibility` and toggles the
value-type combo/label:

```python
def refresh_visibility(self) -> None:
    method = self._selected_payment_method()
    payment_type = method.type if method is not None else ""
    total_installments = self.installments_spin.value()
    visibility = compute_visibility(
        payment_type, self._category_requires_debtor(), total_installments
    )
    self.modality_label.setVisible(visibility.show_modality)
    self.modality_combo.setVisible(visibility.show_modality)
    self.debtor_label.setVisible(visibility.show_debtor)
    self.debtor_combo.setVisible(visibility.show_debtor)
    self.value_type_label.setVisible(visibility.show_value_type)
    self.value_type_combo.setVisible(visibility.show_value_type)
```

#### `refresh_preview` — uses `render_preview_text`

Replaces the single-line `preview.summary` with the full multi-line render:

```python
def refresh_preview(self) -> None:
    draft = self._build_draft_safe()
    if draft is None:
        self.preview_label.setText("")
        return
    preview = self._viewmodel.build_preview(draft, draft.card)
    self.preview_label.setText(render_preview_text(preview))
```

## Data Models

No schema changes. The `core.domain.Expense` and `Installment` dataclasses and
the `db` models are reused unchanged. The only "model" additions are DTO
fields (described above).

### `ExpenseDraft` → `Expense` mapping (updated)

| ExpenseDraft | Expense | Notes |
|---|---|---|
| name | name | |
| total_amount | total_amount | Always full purchase total after conversion |
| ref_month / ref_year | ref_month / ref_year | |
| person_id | person_id | |
| category_id | category_id | |
| payment_method_id | payment_method_id | |
| total_installments | total_installments | Always M, regardless of current_installment |
| purchase_date | purchase_date | |
| modality | modality | None when not card |
| debtor_id | debtor_id | None when not required |
| — | group_id | None; split path fills it |
| value_type | — | View-only; not persisted |
| current_installment | — | View-only; not persisted |

`value_type` and `current_installment` are not persisted on `Expense` — they
are form-level inputs that shape the preview and persistence (which lines to
skip), but the domain model stores only the full total and total installments.

### Preview → `Installment` mapping (updated)

| InstallmentPreviewLine | Installment | Notes |
|---|---|---|
| number | number | Plan position (N..M, not renumbered) |
| amount_centavos | amount | |
| due_date | due_date | Full-plan position's date |
| is_existing | — | Not persisted; controls skip in `_persist_installments` |

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all
valid executions of a system — essentially, a formal statement about what the
system should do. Properties serve as the bridge between human-readable
specifications and machine-verifiable correctness guarantees.*

The following properties are testable as property-based tests using Hypothesis
(already a dev dependency in the workspace, used in `tests/ui/test_formatting.py`
and `tests/core/`). Each runs a minimum of 100 iterations. The pure viewmodel
functions (`compute_visibility`, `build_preview`, `render_preview_text`,
`validate`, `split_centavos`) are the code under test — no Qt, no DB needed.

### Property 1: Value-type conversion produces the full purchase total

*For any* entered centavos value V and total_installments M ≥ 1, when
`value_type = "installment"`, the converted `total_amount` SHALL equal V × M;
when `value_type = "total"`, the converted `total_amount` SHALL equal V. In
both cases, `total_amount` is the full purchase total.

**Validates: Requirements 1.5, 1.7**

### Property 2: Installment amounts reflect the value type

*For any* valid draft with `value_type = "installment"`, every preview line's
`amount_centavos` SHALL be equal (no remainder). *For any* valid draft with
`value_type = "total"`, the preview amounts SHALL match `split_centavos(total_amount, M)`
with the remainder on the first line.

**Validates: Requirements 1.6, 7.4, 7.5**

### Property 3: Value-type visibility is a pure function of total_installments

*For any* `total_installments`, `FieldVisibility.show_value_type` SHALL be
`True` iff `total_installments > 1`, and the decision SHALL be computable
without Qt.

**Validates: Requirements 1.1, 1.2, 8.2**

### Property 4: Full plan produces one line per installment, numbered 1 through M

*For any* valid draft with `total_installments = M`, `build_preview` SHALL
produce exactly M lines whose numbers are the sequence 1, 2, ..., M.

**Validates: Requirements 5.1**

### Property 5: is_existing flags follow current_installment

*For any* valid draft with `current_installment = N`, line i SHALL have
`is_existing = (i < N)`. When N = 1, every line SHALL have `is_existing = False`.

**Validates: Requirements 5.3, 5.4**

### Property 6: Due dates match the full-plan calculation

*For any* valid draft, every preview line's `due_date` SHALL equal the due date
the full-plan calculation assigns to that installment position. For credit
cards, line i's date equals `calculate_due_dates(ref_month, ref_year, M, card)[i-1]`.
For non-credit methods, line i's date equals the first due date advanced by
(i − 1) months.

**Validates: Requirements 3.1, 3.2, 3.3**

### Property 7: Current installment validation names both values

*For any* draft with `total_installments ≥ 1`, the validation result SHALL
contain a current-installment error iff `current_installment` is outside
`[1, total_installments]`, and that error message SHALL contain both the
`current_installment` and `total_installments` values.

**Validates: Requirements 4.1, 4.2**

### Property 8: Preview is invalid for out-of-range current_installment

*For any* draft with `current_installment` outside `[1, total_installments]`
and otherwise valid inputs (positive total, ≥ 1 installment, valid dates),
`build_preview` SHALL return `valid = False` with a non-empty reason.

**Validates: Requirements 5.5**

### Property 9: Multi-line rendering has one line per installment plus summary

*For any* valid preview with M lines, `render_preview_text` SHALL produce
exactly M + 1 newline-separated lines, the first being the summary.

**Validates: Requirements 6.1**

### Property 10: Existing lines are marked with checkmark and paid suffix

*For any* valid preview, a rendered installment line SHALL contain "✓" and
"(paga)" iff the corresponding `InstallmentPreviewLine.is_existing` is `True`.
Lines with `is_existing = False` SHALL contain neither marker.

**Validates: Requirements 6.2, 6.3**

### Property 11: Summary reflects value_type

*For any* valid draft, the preview summary SHALL contain "(Total:" iff
`value_type = "installment"`, and SHALL NOT contain "(Total:" when
`value_type = "total"`.

**Validates: Requirements 6.4, 6.5**

### Property 12: Summary reflects current_installment

*For any* valid draft, the preview summary SHALL contain "a partir da" iff
`current_installment > 1`, and SHALL contain "1ª em" iff
`current_installment = 1`.

**Validates: Requirements 6.6, 6.7**

### Property 13: Default path is unchanged (non-regression)

*For any* valid draft with `current_installment = 1` and `value_type = "total"`,
`build_preview` SHALL produce the same lines (numbers, amounts, due dates) and
summary format as the current implementation: `"{N}x de R$ {parcela} — 1ª em
{DD/MM/YYYY}"`.

**Validates: Requirements 8.4**

## Error Handling

- **Out-of-range current_installment**: The validation rule
  `_check_current_installment` returns a pt-BR error naming both
  `current_installment` and `total_installments` (e.g., "Parcela atual
  inválida: 13 de 12. Informe um valor entre 1 e 12."). The preview is also
  marked invalid via `_validation_reason`, so the user sees the issue before
  attempting to save. The view blocks the save.
- **Value-type combo hidden when total_installments = 1**: `draft_from_dialog`
  defaults `value_type` to `"total"` when the combo is hidden, so no invalid
  `value_type` can reach the viewmodel. The combo is always visible when
  `total_installments > 1`, so the user can always choose.
- **Current-installment spin clamping**: When `total_installments` decreases
  below the current `current_installment` value, `_on_installments_changed`
  clamps the spin to the new max, preventing an out-of-range draft from being
  built.
- **Split + installment mode**: Each part's `total_amount` may not be a
  multiple of M, so `split_centavos` produces a remainder on the first
  installment of that part. This is the expected behavior — the split divides
  the full total among debtors, and each debtor's share is spread across M
  installments with the remainder on the first. No error is raised; the
  amounts simply differ by one centavo on the first line.
- **No new database error paths**: The persistence code (`_persist_installments`)
  uses the same `unit_of_work` and repository pattern; the only change is the
  `is_existing` skip guard. Database failures are still caught by
  `_persistence_error_message` and surfaced as `SaveResult(ok=False)`.

## Testing Strategy

TDD is mandatory: **red before green**. Run `uv run pytest` before starting;
the suite must be green. New tests are written first and confirmed failing for
the right reason, then the implementation makes them pass.

### Test layers

**1. Pure unit tests (no Qt, no DB) — `tests/ui/`**

These are the primary tests for the new logic. They exercise pure viewmodel
functions with plain DTOs.

- `test_field_visibility.py` — extend with `total_installments` parameter and
  `show_value_type` assertions (Property 3). Matrix: `total_installments` ∈ {1, 2, 12}
  × payment method × requires_debtor.
- `test_dto.py` — extend for new fields: `ExpenseDraft.value_type` /
  `current_installment` defaults and mutability;
  `InstallmentPreviewLine.is_existing` default and immutability;
  `FieldVisibility.show_value_type` default.
- `test_installment_preview.py` — extend `build_preview` tests:
  - `is_existing` marking for `current_installment` = 1 (all False) and N > 1
    (lines 1..N-1 True, N..M False) — Property 5.
  - Full plan line count and numbering — Property 4.
  - Due dates match full-plan calculation (credit and non-credit) — Property 6.
  - Summary variants: installment mode with "(Total:)", start-from-N with
    "a partir da", default unchanged — Properties 11, 12, 13.
  - Invalid preview for out-of-range `current_installment` — Property 8.
  - Property test: Hypothesis-generated `current_installment` and
    `total_installments` verifying `is_existing` flags — Property 5.
  - Property test: Hypothesis-generated drafts verifying due dates match the
    full plan — Property 6.
- New `test_render_preview.py` — `render_preview_text`:
  - Multi-line structure (M+1 lines) — Property 9.
  - Existing line markers (✓, (paga)) vs non-existing — Property 10.
  - Property test: Hypothesis-generated previews verifying line count and
    markers — Properties 9, 10.
- `test_validation.py` — extend with `_check_current_installment`:
  - Out-of-range `current_installment` returns error naming both values —
    Property 7.
  - In-range `current_installment` produces no error.
  - Does not double-report when `total_installments < 1`.
  - Property test: Hypothesis-generated `(current_installment, total_installments)`
    pairs verifying error presence and message contents — Property 7.
- New `test_value_type_conversion.py` — conversion logic:
  - `value_type="installment"`: `total_amount = entered × M` — Property 1.
  - `value_type="total"`: `total_amount = entered`.
  - Installment mode amounts all equal — Property 2.
  - Property test: Hypothesis-generated entered values and installments —
    Properties 1, 2.

**2. Integration tests (real DB, no Qt) — `tests/ui/`**

Using the existing `session_factory` fixture:

- `test_save_no_split.py` — extend:
  - `current_installment = 1`: all M installments persisted (existing behavior).
  - `current_installment = 5, M = 12`: only installments 5..12 persisted with
    original numbers (not renumbered to 1..8) — Reqs 7.1, 7.2.
  - `value_type = "installment"`: persisted amounts all equal, `Expense.total_amount`
    = full total — Reqs 7.4, 2.5, 2.6, 7.6.
  - `value_type = "total"`: persisted amounts follow `split_centavos` — Req 7.5.
  - Persisted amounts and due dates match the preview — Req 7.3.
- `test_save_split.py` — extend:
  - Split with `current_installment = 5, M = 12`: each sibling persists
    installments 5..12, sharing `current_installment` and `value_type` — Req 8.6.
  - Each sibling's `Expense.total_amount` = full total for that part, with
    only remaining installments persisted — Req 7.6.

**3. Isolation smoke test — `tests/ui/`**

- Extend the existing PySide6-isolation test (or add one for `expense_form`) to
  assert `ui.viewmodels.expense_form` does not import `PySide6` — Req 8.1.

**4. Qt wiring smoke tests — `tests/ui/test_expense_dialog.py`**

- Value-type combo visible when `installments_spin > 1`, hidden when = 1 —
  Reqs 1.1, 1.2.
- Value-type combo defaults to "Valor da parcela" (index 0) when visible —
  Req 1.3.
- Current-installment spin always visible, defaults to 1, max follows
  installments spin — Reqs 2.1.
- Preview label shows multi-line text with installment lines — Req 6.1.
- Selecting installment mode and entering 100,00 with 12 installments
  persists `Expense.total_amount = 120000` — Req 1.5.

### Property-based test configuration

- Library: **Hypothesis** (already in the workspace, used in
  `tests/ui/test_formatting.py` and `tests/core/`).
- Minimum **100 iterations** per property test (`@settings(max_examples=100)`).
- Each property test is tagged with a comment:
  `# Feature: installment-value-mode, Property N: {property_text}`.
- Strategies generate valid drafts (positive total, ≥ 1 installment, valid
  dates) and vary `value_type`, `current_installment`, and `total_installments`.
- Integration tests use representative examples (3–5 per scenario), not PBT,
  to keep DB cost low.

## Versioning

- `packages/ui`: MINOR bump (`0.5.0 → 0.6.0`) — new feature (value-type
  selector + current-installment registration).
- Add `hypothesis>=6.100` to `packages/ui` dev dependencies (it is already
  available transitively in the workspace but should be declared explicitly).
- Run `uv sync` after the bump; include the updated `uv.lock` in the same
  commit (versioning rule).
- No other packages change version (no `core`, `db`, or `desktop` bumps — the
  feature is entirely within `ui`).
