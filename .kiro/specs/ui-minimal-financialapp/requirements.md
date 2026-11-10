# Requirements Document

## Introduction

Este documento especifica os requisitos da **Etapa 5 do roadmap** (`docs/arquitetura.md` §10):
a camada `packages/ui` mínima em **PySide6**. O objetivo é a primeira UI funcional de ponta a
ponta: **lançar um gasto** e **listar as parcelas que vencem no mês**, dentro de uma **janela
única master-detail**.

A `ui` fica entre o `desktop` (entrypoint) e as camadas `core` (regras) e `db` (persistência),
respeitando a direção de dependência do projeto: `desktop → ui → core ← db`. Os **viewmodels**
são a única parte da `ui` que conhece `core` e `db`; os widgets e janelas conversam apenas com
os viewmodels. O `core` **nunca** importa Qt nem SQLAlchemy, e a `ui` **nunca** importa models
SQLAlchemy diretamente — toda persistência passa pelos repositories de `db`.

Esta etapa é desenvolvida em **TDD** (`.kiro/steering/tdd-workflow.md`): os viewmodels e a
orquestração de lançamento são lógica pura testável sem instanciar `QApplication`. A suíte
`tests/` já existe e deve permanecer verde; os novos testes vão para `tests/ui/`.

Valores monetários são **centavos (INTEGER)** internamente; a UI exibe reais (`R$ 1.234,56`) e
datas em `DD/MM/YYYY`, convertendo nas bordas. Entrada do usuário em reais/`DD/MM/YYYY` é
convertida para centavos/ISO antes de chegar ao viewmodel.

## Glossary

- **ui**: pacote PySide6 em `packages/ui/src/ui/` com `windows/`, `widgets/`, `viewmodels/`.
- **ViewModel**: classe sem dependência de Qt que orquestra `core` services + `db` repositories
  e expõe dados prontos para a view (dataclasses/listas simples).
- **View**: `QWidget`/`QMainWindow`/`QDialog` que renderiza um ViewModel e repassa ações do usuário.
- **Row (RowDTO)**: estrutura de leitura imutável que o ViewModel entrega para a tabela
  (já com rótulos resolvidos: nome da forma de pagamento, categoria, etc.).
- **Session factory**: `sessionmaker` de `db.session`, injetada na `ui` pelo `desktop`.
- **UnitOfWork / transação**: um bloco `with session` em que o ViewModel chama repositories e
  faz **um** `commit`; a `ui` é a dona do commit (os repositories só dão `flush`).
- **Lançar gasto**: criar um `Expense` (ou grupo de gastos irmãos, se dividido) e suas
  `Installment`s calculadas, persistidos em uma única transação.
- **Período**: par (ano, mês) selecionado no topo da janela; na listagem, agrupa as parcelas
  pelo **mês de competência** (`reference_month`/`reference_year`); a coluna de vencimento e o
  status continuam derivados de `due_date`.
- **Listagem por parcela**: a tabela mostra uma linha por `Installment` cuja competência cai no
  período, não uma linha por gasto — assim a 4ª parcela de uma compra de junho aparece em
  setembro (por competência).
- **Mês de competência (cartão de crédito)**: a competência M cobre as compras do dia
  `closing_day`+1 de M até o dia `closing_day` de M+1. Compra no dia `<= closing_day` pertence à
  competência do mês anterior; compra no dia `> closing_day` pertence ao mês da compra. Sem data de
  compra, a competência é o mês de referência. Não-crédito: competência = mês de `due_date`.
- **Centavos / ISO**: unidades internas; conversão para `R$`/`DD/MM/YYYY` só na exibição.

---

## Requirements

### Requirement 1: Pacote `ui` e integração no workspace

**User Story:** As a developer, I want a `ui` package wired into the UV workspace and depended on
by `desktop`, so that the application has a single predictable place for views and viewmodels.

#### Acceptance Criteria

1. THE project SHALL contain a package `ui` at `packages/ui/` with its own `pyproject.toml`
   (name `ui`, `requires-python >=3.13`, dependencies on `core`, `db`, and `PySide6>=6.7`).
2. THE root `pyproject.toml` `[tool.uv.workspace].members` SHALL include `packages/ui`.
3. THE root `pyproject.toml` `[tool.pytest.ini_options].pythonpath` SHALL include
   `packages/ui/src`.
4. THE `apps/desktop/pyproject.toml` SHALL declare a dependency on `ui` as a workspace source,
   and MAY drop the direct `PySide6` dependency only if it is still resolved transitively via `ui`.
5. WHEN `uv run pytest` is executed, THE Test Runner SHALL collect `tests/ui/` without raising
   `ImportError` during collection.

---

### Requirement 2: Direção de dependência e isolamento

**User Story:** As a maintainer, I want the layering rules enforced, so that business rules stay
free of Qt and the UI never reaches past the repositories into SQLAlchemy models.

#### Acceptance Criteria

1. THE `ui.viewmodels` modules SHALL NOT import `PySide6` or any Qt binding.
2. THE `ui` package SHALL NOT import from `db.models` nor from `sqlalchemy` directly — all
   persistence SHALL go through `db.repositories` and `db.session`.
3. THE `core` package SHALL remain unchanged in its isolation (no new Qt/SQLAlchemy imports
   introduced by this etapa).
4. THE views (`ui.windows`, `ui.widgets`) SHALL depend only on viewmodels and DTOs, never
   calling repositories or `core` services directly.

---

### Requirement 3: Dados de referência para os formulários (read helpers)

**User Story:** As a user filling the expense form, I want the dropdowns to list the people,
categories, payment methods and cards that exist, so that I can pick valid options instead of
typing ids.

#### Acceptance Criteria

1. THE `db` layer SHALL expose, additively (without changing existing method signatures), a way
   to list people as `(id, name)` pairs, categories as `(id, name, requires_debtor)`, payment
   methods as `(id, name, type)`, and cards as `(id, nickname, payment_method_id, due_day)`.
2. WHEN a reference list is requested on an empty table, THE helper SHALL return an empty list,
   never `None`.
3. THE viewmodel SHALL expose these reference lists as plain DTOs ready for the view, with no
   Qt types.
4. THE new read helpers SHALL be covered by `tests/db/` tests that assert the shape and content
   against a migrated in-memory/temp database.

---

### Requirement 4: Formulário de lançamento com campos dinâmicos

**User Story:** As a user, I want the expense form to show only the fields that apply to my
choice, so that the form stays simple and I cannot enter contradictory data.

#### Acceptance Criteria

1. THE form SHALL collect: nome, mês/ano de referência, forma de pagamento, valor (em reais),
   data de compra (opcional), categoria, pessoa, e parcelamento (nº de parcelas, default 1).
2. WHEN the selected payment method is of type `card`, THE form SHALL reveal a modality selector
   with the labels **"Crédito"** and **"Débito"** (the word "modalidade" SHALL NOT appear in the UI).
3. WHEN the selected payment method is NOT a card, THE form SHALL hide the modality selector and
   the viewmodel SHALL set `modality = None`.
4. WHEN the selected category has `requires_debtor = True`, THE form SHALL reveal a debtor field;
   otherwise the debtor field SHALL be hidden and `debtor_id = None`.
5. THE field-visibility decisions SHALL be computed by a pure viewmodel function (given payment
   method type and category flag → which fields are visible), testable without Qt.

---

### Requirement 5: Preview de parcelas

**User Story:** As a user entering an installment purchase, I want a live preview of how many
installments there are and when they fall due, so that I can confirm before saving.

#### Acceptance Criteria

1. WHEN total de parcelas ≥ 1 and the payment method is a credit card, THE viewmodel SHALL
   produce a preview using `core.services.due_date.calculate_due_dates`, formatted as
   `"{N}x de R$ {valor_parcela} — 1ª em {DD/MM/YYYY}"`.
2. THE preview SHALL split the total into centavos such that the sum of installment amounts
   equals the total, with any remainder assigned to the first installment (consistent with the
   centavos rounding rule in `docs/arquitetura.md` §5.3).
3. WHEN the payment method is boleto / pix / cash / debit, THE preview SHALL use the appropriate
   `due_date` helper (`due_date_for_boleto` or `due_date_for_cash_or_pix_or_debit`) for the first
   due date and SHALL NOT invent credit-card rollover dates.
4. WHEN inputs are incomplete or invalid (e.g. valor ≤ 0, no due date where one is required),
   THE viewmodel SHALL return a preview object marked invalid with a human-readable reason, and
   the view SHALL display the reason instead of a parcela list.
5. THE preview computation SHALL be a pure viewmodel method covered by `tests/ui/` (no Qt, no DB).

---

### Requirement 6: Persistência do lançamento (uma transação)

**User Story:** As a user, I want saving an expense to persist the expense and all its
installments atomically, so that I never end up with an expense that has no installments.

#### Acceptance Criteria

1. WHEN the user confirms a valid single (não dividido) expense, THE viewmodel SHALL, within one
   session/transaction: insert the `Expense` via `ExpenseRepository.add`, then insert one
   `Installment` per calculated due date via `InstallmentRepository.add`, then `commit` once.
2. THE installment amounts SHALL sum exactly to the expense `total_amount`, remainder on the first.
3. IF any repository call raises, THEN THE viewmodel SHALL roll back the transaction so no partial
   expense is persisted, and SHALL surface the error to the view.
4. THE viewmodel SHALL own the commit (repositories only `flush`), consistent with the db design.
5. THE persistence orchestration SHALL be covered by `tests/ui/` using a migrated temp database
   (reusing the existing `session`/`migrated_engine` fixtures), asserting the expense and the
   correct number of installments exist after save.

---

### Requirement 7: Gasto dividido (gastos irmãos) — mínimo

**User Story:** As a user, I want to optionally split an expense among people, so that shared
purchases are recorded as sibling expenses with a common group.

#### Acceptance Criteria

1. WHEN the user chooses to split and selects one or more debtors, THE viewmodel SHALL use
   `core.services.expense_split.split_expense` (equal split) to produce N+1 sibling expenses
   sharing a `group_id`.
2. THE viewmodel SHALL persist every sibling expense and its installments within the same single
   transaction, committing once.
3. THE sum of all siblings' `total_amount` SHALL equal the original total (remainder on the owner
   part), as guaranteed by the core split service.
4. WHEN split is not chosen, THE flow SHALL behave exactly as Requirement 6 (one expense,
   `group_id = None`, `debtor_id = None`).
5. THE split persistence SHALL be covered by `tests/ui/` asserting the number of sibling expenses
   and their amounts.

> Nota de escopo v1: divisão **igual** (`split_expense`). Divisão desigual
> (`split_expense_unequal`) e múltiplos devedores por parte ficam fora desta etapa mínima.

---

### Requirement 8: Listagem das parcelas do mês

**User Story:** As a user, I want to open a month and see every installment due that month —
including the Nth installment of a purchase made months earlier — so that I know what falls due
now without hunting through past months.

#### Acceptance Criteria

1. THE listing SHALL be **installment-centric**: one row per `Installment` whose competence month
   (`reference_month`/`reference_year`) falls inside the selected (ano, mês), NOT one row per
   `Expense`. A 6x purchase made in June SHALL appear as its 4th installment in September (by
   competence). The due date column and the status SHALL still derive from `due_date`.
2. THE `db` layer SHALL expose, additively (without changing existing signatures), a way to list
   installments by competence period (`InstallmentRepository.list_by_reference_period(year, month)`),
   ordered by due date then installment number, returning domain `Installment`s.
   `list_by_due_period` remains available.
3. THE Row DTO SHALL carry, for display: nome (do gasto), parcela (formato `"n/total"`), valor
   da parcela em `R$`, vencimento em `DD/MM/YYYY`, forma de pagamento (rótulo), categoria
   (rótulo), e status (`pago`/`pendente`/`vencido`).
4. THE status SHALL be computed from the installment amount vs. total paid: **"pago"** when total
   paid ≥ valor da parcela; **"vencido"** when em aberto e vencimento < hoje; **"pendente"** when
   em aberto e vencimento ≥ hoje. The rule `total_paid >= amount` SHALL match
   `core.services.installment_status.is_paid`.
5. WHEN the period has no installments due, THE viewmodel SHALL return an empty list and the view
   SHALL show an empty table (no error).
6. THE valor SHALL be rendered as reais with two decimals and the pt-BR style (e.g. `R$ 1.234,56`).
7. THE mapping (Installment + parent Expense labels + total paid → Row DTO), including the reais
   formatting and status classification, SHALL be pure functions covered by `tests/ui/`.
8. THE view MAY color rows by status (vermelho = vencido/aberto, verde = pago, per
   `docs/arquitetura.md` §9); text status SHALL always be present regardless of coloring.

> Nota de escopo v1: o agrupamento por `group_id` (compra dividida como UMA linha,
> `docs/arquitetura.md` §6.4) fica para a etapa de relatórios. A listagem por parcela NÃO
> agrupa: cada parcela é sua própria linha, mesmo dentro de um gasto dividido (cada irmão
> tem suas próprias parcelas).

---

### Requirement 9: Janela única master-detail

**User Story:** As a user, I want one window with a month selector, the expense table, and the
actions below, so that the app matches the master-detail design.

#### Acceptance Criteria

1. THE `MainWindow` SHALL present, top to bottom: um seletor de mês/ano, a tabela de gastos do
   período, e uma barra de ações com o botão **"Lançar gasto"**.
2. WHEN the month/year selector changes, THE window SHALL ask the viewmodel to reload the table
   for the new period.
3. WHEN "Lançar gasto" is clicked, THE window SHALL open the expense form as a modal `QDialog`.
4. WHEN the form is confirmed and the save succeeds, THE window SHALL refresh the table for the
   current period so the new expense appears.
5. THE window SHALL default the selector to the current month/year on open.
6. THE existing placeholder `MainWindow` in `apps/desktop` SHALL be replaced by (or delegate to)
   the `ui` window, keeping `apps/desktop/src/desktop/main.py`'s startup order intact
   (configure_logging → bootstrap_database → QApplication → window).

---

### Requirement 10: Formatação, validação e idioma

**User Story:** As a non-technical user, I want friendly Portuguese labels and clear errors, so
that the app is usable without accounting jargon.

#### Acceptance Criteria

1. ALL user-facing strings SHALL be in Portuguese; internal code/identifiers stay in English
   (project rule in `docs/arquitetura.md` §2).
2. WHEN the user enters an invalid value (valor vazio/≤ 0, nome vazio, data obrigatória ausente),
   THE viewmodel SHALL return a validation error with the offending value and expected shape, and
   THE view SHALL block the save and show the message.
3. THE reais↔centavos and `DD/MM/YYYY`↔ISO conversions SHALL live in a single formatting module
   in `ui` and SHALL be covered by `tests/ui/`.
4. THE view SHALL confirm nothing destructive in this etapa (no edit/delete yet); only create and
   list are in scope.

---

### Requirement 11: Versionamento

**User Story:** As a maintainer, I want the version bumped per the project rule, so that the
release history reflects this new module.

#### Acceptance Criteria

1. THE new `ui` package SHALL start at version `0.1.0`.
2. THE `apps/desktop` version SHALL receive a MINOR bump (new feature: real UI wired in).
3. WHEN package versions change, THE corresponding lockfile SHALL be updated in the same change
   (`uv sync`), per `.kiro/steering` versioning rule.
