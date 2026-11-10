# Requirements Document

## Introduction

Este documento especifica dois recursos de cadastro de gasto na camada `packages/ui`, dentro do
fluxo existente de lançamento (`ExpenseDialog` + `ExpenseFormViewModel`):

1. **Seletor de tipo de valor**: permitir que o usuário informe o **valor da parcela** ou o
   **valor total** quando o número de parcelas é maior que 1. Hoje só o valor total é aceito; o
   usuário nem sempre tem o total, mas tem o valor de cada parcela.
2. **Parcela inicial (cadastro de gasto em andamento)**: permitir registrar um gasto que já
   existe — por exemplo, a 5ª parcela de 12 — informando a parcela atual e o total de parcelas, e
   o programa persiste apenas as parcelas restantes com os números e vencimentos corretos do
   plano completo.

Os dois recursos são independentes e combináveis: o usuário pode cadastrar a 5ª parcela de 12
informando o valor da parcela ou o valor total.

O escopo é exclusivamente a camada `ui` (DTOs, viewmodel e diálogo). **Nenhuma mudança de schema**
é necessária: `Expense` já tem `total_amount` e `total_installments`, e `Installment` já tem
`number`, `amount` e `due_date`. Os repositories de `db` já aceitam um `Installment` com qualquer
`number`, então nenhuma alteração de assinatura é esperada.

A direção de dependência do projeto é preservada: `desktop → ui → core ← db`. Os **viewmodels**
permanecem puros (sem Qt, sem SQLAlchemy); as conversões de valor ocorrem no limite da view
(`draft_from_dialog`), de modo que `ExpenseDraft.total_amount` sempre guarda o **total cheio** da
compra, independentemente do tipo de valor entrado. Os novos comportamentos são desenvolvidos em
**TDD** (`.kiro/steering/tdd-workflow.md`): a lógica de visibilidade, conversão, preview,
validação e persistência é testável sem instanciar `QApplication`.

Valores monetários continuam em **centavos (INTEGER)** internamente; a UI exibe reais
(`R$ 1.234,56`) e datas em `DD/MM/YYYY`, convertendo nas bordas.

## Glossary

- **ExpenseDraft**: DTO mutável de entrada do formulário de gasto; ganha dois novos campos
  `value_type` e `current_installment`.
- **value_type**: tipo de valor entrado pelo usuário — `"installment"` (valor da parcela) ou
  `"total"` (valor total). Os rótulos na UI são **"Valor da parcela"** e **"Valor total"**.
- **current_installment**: número da parcela a partir da qual o gasto está sendo cadastrado
  (inteiro, default 1). Quando maior que 1, indica um gasto em andamento.
- **total_installments**: número total de parcelas do plano (M).
- **is_existing**: flag booleana em `InstallmentPreviewLine` que marca as parcelas anteriores a
  `current_installment` como já existentes/pagas, distinguindo-as das parcelas a criar.
- **InstallmentPreviewLine**: linha do preview de parcelas; ganha o campo `is_existing`.
- **FieldVisibility**: DTO que controla a visibilidade de campos opcionais do formulário.
- **ExpenseFormViewModel**: viewmodel do formulário de gasto, com `compute_visibility`,
  `build_preview`, `split_centavos`, `validate` e `save`.
- **ExpenseDialog**: diálogo Qt do formulário de gasto (camada fina de view).
- **build_preview**: método puro do viewmodel que produz o preview de parcelas.
- **split_centavos**: função que rateia um total em centavos com o resto na primeira parcela.
- **draft_from_dialog**: função do limite da view que monta o `ExpenseDraft` a partir dos campos.
- **Plano completo**: o conjunto de parcelas de 1 até `total_installments`, usado para calcular
  vencimentos e montar o preview, mesmo quando apenas uma faixa é persistida.

---

## Requirements

### Requirement 1: Seletor de tipo de valor (parcela vs total)

**User Story:** As a user, I want to choose whether the value I enter is the per-installment amount
or the total, so that I can register a purchase when I only know the installment value.

#### Acceptance Criteria

1. WHEN `total_installments` is greater than 1, THE ExpenseDialog SHALL reveal a value-type
   selector with the labels "Valor da parcela" and "Valor total" below the installments field.
2. WHEN `total_installments` equals 1, THE ExpenseDialog SHALL hide the value-type selector,
   because the entered value is both the total and the single installment.
3. WHERE the value-type selector is visible, THE ExpenseDialog SHALL default the selection to
   "Valor da parcela".
4. THE ExpenseDraft SHALL carry a `value_type` field whose value is `"installment"` or
   `"total"`.
5. WHERE `value_type` equals `"installment"`, THE `draft_from_dialog` SHALL set
   `ExpenseDraft.total_amount` to the entered value multiplied by `total_installments`, with all
   installments equal and no remainder.
6. WHERE `value_type` equals `"total"`, THE ExpenseFormViewModel SHALL split
   `ExpenseDraft.total_amount` via `split_centavos` with the remainder on the first installment.
7. THE `ExpenseDraft.total_amount` SHALL hold the full purchase total after the view-boundary
   conversion, regardless of the selected `value_type`.

---

### Requirement 2: Campo de parcela atual (cadastro de gasto em andamento)

**User Story:** As a user, I want to register an expense that is already in progress (e.g., the
5th installment of 12), so that I can record existing purchases without re-creating past
installments.

#### Acceptance Criteria

1. THE ExpenseDialog SHALL always show a current-installment spinbox defaulting to 1,
   alongside the total-installments field.
2. THE ExpenseDraft SHALL carry a `current_installment` field (integer, default 1).
3. WHEN `current_installment` equals 1, THE ExpenseFormViewModel SHALL persist all installments
   1 through `total_installments`.
4. WHEN `current_installment` equals N and N is greater than 1, THE ExpenseFormViewModel SHALL
   persist only the installments whose numbers are N through `total_installments`.
5. WHEN `current_installment` is greater than 1, THE `Expense.total_amount` SHALL store the
   full purchase total (all `total_installments` worth), not the remaining total.
6. THE `Expense.total_installments` SHALL equal M (the total number of installments),
   regardless of `current_installment`.

---

### Requirement 3: Cálculo de vencimentos como plano completo

**User Story:** As a user registering an in-progress expense, I want due dates calculated as if
the full plan existed, so that installment N falls on the correct date.

#### Acceptance Criteria

1. WHERE the payment method is a credit card, THE ExpenseFormViewModel SHALL compute the due date
   of installment N using the same `core.services.due_date.calculate_due_dates` applied to the
   full plan, returning the Nth element.
2. WHERE the payment method is boleto, pix, cash, or debit, THE ExpenseFormViewModel SHALL
   compute installment N's due date as the first due date advanced by N minus 1 months.
3. THE due dates of the installments N through M SHALL equal the corresponding elements of the
   full-plan calculation, so registering from installment N yields the same dates a full plan
   would assign to those positions.

---

### Requirement 4: Validação da parcela atual

**User Story:** As a user, I want a clear error when I enter an invalid current installment, so
that I cannot save an inconsistent plan.

#### Acceptance Criteria

1. IF `current_installment` is less than 1 or greater than `total_installments`, THEN THE
   ExpenseFormViewModel SHALL return a validation error in pt-BR naming both values, e.g.
   "Parcela atual inválida: 13 de 12. Informe um valor entre 1 e 12.".
2. WHEN `current_installment` and `total_installments` are valid, THE ExpenseFormViewModel SHALL
   include no error for the current installment in the validation result.

---

### Requirement 5: Preview do plano completo com parcelas existentes

**User Story:** As a user, I want the preview to show the full plan with past installments marked
as paid, so that I can confirm which installments already exist and which will be created.

#### Acceptance Criteria

1. THE `build_preview` SHALL produce one line per installment of the full plan, from 1 through
   `total_installments`, not only the remaining ones.
2. THE InstallmentPreviewLine SHALL carry an `is_existing` flag (bool) distinguishing
   already-existing installments from new ones.
3. WHERE `current_installment` equals N and N is greater than 1, THE `build_preview` SHALL mark
   lines 1 through N minus 1 with `is_existing` equal to True and lines N through M with
   `is_existing` equal to False.
4. WHERE `current_installment` equals 1, THE `build_preview` SHALL mark every line with
   `is_existing` equal to False.
5. WHEN inputs are incomplete or invalid, THE `build_preview` SHALL return a preview marked
   invalid with a human-readable reason, consistent with the current behavior.

---

### Requirement 6: Renderização multi-linha do preview

**User Story:** As a user, I want a readable multi-line preview showing each installment, so that
I can verify the plan before saving.

#### Acceptance Criteria

1. THE ExpenseDialog SHALL render the preview as multi-line text in the existing preview QLabel,
   with a summary line at the top followed by one line per installment.
2. WHERE a line's `is_existing` equals True, THE ExpenseDialog SHALL render that line prefixed
   with "✓" and suffixed with "(paga)".
3. WHERE a line's `is_existing` equals False, THE ExpenseDialog SHALL render that line as
   "N/M — R$ X — DD/MM/YYYY" with the installment number, plan position, amount, and due date.
4. WHERE `value_type` equals `"installment"`, THE summary SHALL include the derived total as
   "(Total: R$ X)", e.g. "12x de R$ 100,00 (Total: R$ 1.200,00) — 1ª em 10/10/2026".
5. WHERE `value_type` equals `"total"`, THE summary SHALL show only the installment count and
   the first due date, e.g. "12x de R$ 83,34 — 1ª em 10/10/2026".
6. WHERE `current_installment` is greater than 1, THE summary SHALL show "a partir da Nª em
   {date}" with the Nth installment's due date, e.g. "12x de R$ 100,00 (Total: R$ 1.200,00) — a
   partir da 5ª em 15/02/2027".
7. WHERE `current_installment` equals 1, THE summary SHALL show "1ª em {date}" with the first
   installment's due date.

---

### Requirement 7: Persistência das parcelas restantes

**User Story:** As a user, I want only the remaining installments persisted when I register an
in-progress expense, so that the database reflects what actually still needs paying.

#### Acceptance Criteria

1. WHEN `current_installment` equals N, THE ExpenseFormViewModel SHALL persist only the preview
   lines whose `is_existing` equals False, i.e. installments N through M.
2. THE persisted `Installment` records SHALL keep their original plan numbers (N, N+1, ..., M)
   and SHALL NOT be renumbered to start at 1.
3. THE persisted installment amounts and due dates SHALL match the values the full-plan
   calculation assigned to those positions.
4. WHERE `value_type` equals `"installment"`, THE persisted installment amounts SHALL all be
   equal to the entered per-installment value, with no remainder.
5. WHERE `value_type` equals `"total"`, THE persisted installment amounts SHALL follow
   `split_centavos` of the full total, with the remainder on the first installment of the full
   plan.
6. WHEN `current_installment` is greater than 1, THE `Expense.total_amount` SHALL represent the
   full purchase total while the persisted installments SHALL cover only the remaining positions
   N through M.

---

### Requirement 8: Isolamento, não-regressão e testabilidade

**User Story:** As a maintainer, I want the new logic to stay pure and Qt-free, and the default
path unchanged, so that it remains testable without a running application and existing behavior
is preserved.

#### Acceptance Criteria

1. THE `ui.viewmodels` modules SHALL NOT import `PySide6` or any Qt binding.
2. THE visibility decision for the value-type selector SHALL be a pure viewmodel function of
   `total_installments`, testable without Qt.
3. THE `build_preview` computation of the full plan and the `is_existing` flags SHALL remain a
   pure viewmodel method covered by `tests/ui/` with no Qt and no database.
4. WHERE `current_installment` equals 1 and `value_type` equals `"total"`, THE
   ExpenseFormViewModel SHALL behave exactly as the current implementation: one Expense with
   `group_id` None when not split, and `total_installments` Installments whose amounts sum to
   `total_amount` with the remainder on the first.
5. THE value-type to total conversion SHALL happen at the view boundary in `draft_from_dialog`,
   keeping the viewmodel and `ExpenseDraft.total_amount` independent of the entered-value mode.
6. WHEN a split expense is saved with `current_installment` greater than 1, each sibling part
   SHALL persist only its remaining installments N through M, sharing the same
   `current_installment` and `value_type` as the original draft.

---

### Requirement 9: Versionamento

**User Story:** As a maintainer, I want the version bumped per the project rule, so that the
release history reflects this new feature.

#### Acceptance Criteria

1. THE `packages/ui` version SHALL receive a MINOR bump for this new feature.
2. WHEN the package version changes, THE lockfile SHALL be updated in the same change via
   `uv sync`, per the project versioning rule.
