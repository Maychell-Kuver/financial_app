# Design Document: ui-minimal-financialapp

## Overview

A Etapa 5 entrega a `packages/ui` mínima em PySide6: janela única master-detail capaz de
**lançar gasto** e **listar gastos do mês**. O design segue o padrão **MVVM**: as *views*
(Qt) são finas e burras; os *viewmodels* (Python puro) concentram a orquestração entre os
`core` services e os `db` repositories e são 100% testáveis sem `QApplication`.

Princípios que guiam o design (alinhados a `docs/arquitetura.md` §4/§9 e às regras de clean code):

- **Direção de dependência**: `desktop → ui → core ← db`. A `ui` conhece `core` e `db`; o
  `core` nunca importa Qt/SQLAlchemy; a `ui` nunca importa `db.models`/`sqlalchemy` direto.
- **MVVM**: Qt só nas views. ViewModels não importam PySide6 — isso é verificável por teste.
- **Commit é da `ui`**: os repositories dão `flush`; o viewmodel abre a sessão, chama os
  repositories e faz **um** `commit` (ou `rollback` em erro). Replica o contrato do pacote `db`.
- **Centavos e ISO internos; reais e DD/MM/YYYY só na borda**: um único módulo de formatação.
- **Pureza onde dá**: cálculo de visibilidade de campos, preview de parcelas, split, mapeamento
  Expense→RowDTO e formatação são funções puras, cada uma com seu teste.

## Architecture

```
packages/ui/
├── pyproject.toml                 # name=ui, deps: core, db, PySide6>=6.7
└── src/ui/
    ├── __init__.py
    ├── formatting.py              # reais↔centavos, DD/MM/YYYY↔ISO (puro)
    ├── dto.py                     # dataclasses de leitura (RowDTO, refs, preview)
    ├── unit_of_work.py            # context manager: abre sessão, commit/rollback
    ├── viewmodels/
    │   ├── __init__.py
    │   ├── references.py          # ReferenceDataViewModel (dropdowns)
    │   ├── expense_form.py        # ExpenseFormViewModel (campos dinâmicos + preview + save)
    │   └── expense_list.py        # ExpenseListViewModel (gastos do mês → RowDTO)
    ├── widgets/
    │   ├── __init__.py
    │   └── month_selector.py      # QWidget: combo mês + spin ano → sinal período
    └── windows/
        ├── __init__.py
        ├── main_window.py         # QMainWindow master-detail
        └── expense_dialog.py      # QDialog + QFormLayout (campos dinâmicos)
```

A fronteira `ui → db` passa por: `db.session` (factory/engine) + `db.repositories`. A fronteira
`ui → core` passa por: `core.domain` (dataclasses) + `core.services` (due_date, expense_split).

### Direção de dependência (uma via)

```
desktop.main → ui.windows.MainWindow
                 ├─ ui.viewmodels.* ──→ core.services.*   (regras puras)
                 │                   └─ db.repositories.*  (persistência)
                 └─ ui.widgets / ui.dto / ui.formatting
```

O `desktop` injeta a **session factory** na `MainWindow` (ou um default que a `ui` monta via
`db.session.create_db_engine()` + `create_session_factory()` quando nenhuma é passada), mantendo
a ordem de startup atual de `desktop/main.py`.

## Components and Interfaces

### `ui/formatting.py` — conversões puras de borda

```python
def centavos_to_reais_str(centavos: int) -> str: ...   # 123456 -> "R$ 1.234,56"
def reais_str_to_centavos(text: str) -> int: ...        # "1.234,56" / "1234,56" -> 123456
def date_to_br(value: date) -> str: ...                 # date -> "DD/MM/YYYY"
def br_to_date(text: str) -> date: ...                  # "DD/MM/YYYY" -> date
```

- `reais_str_to_centavos` e `br_to_date` levantam `ValueError` com o valor ofensor e o formato
  esperado (regra de clean code: mensagem inclui valor + shape).
- Sem dependência de Qt. Reutiliza `date.isoformat`/`fromisoformat` só onde fizer sentido; a
  conversão ISO↔date já existe em `db` mas a `ui` não a importa (fronteira própria, pequena).

### `ui/dto.py` — estruturas de leitura imutáveis

```python
@dataclass(frozen=True)
class PersonRef:    id: int; name: str
@dataclass(frozen=True)
class CategoryRef:  id: int; name: str; requires_debtor: bool
@dataclass(frozen=True)
class PaymentMethodRef: id: int; name: str; type: str          # 'cash'|'pix'|'boleto'|'card'
@dataclass(frozen=True)
class CardRef:      id: int; nickname: str; payment_method_id: int; due_day: int

@dataclass(frozen=True)
class FieldVisibility:
    show_modality: bool      # forma == card
    show_debtor: bool        # categoria.requires_debtor

@dataclass(frozen=True)
class InstallmentPreviewLine:
    number: int; amount_centavos: int; due_date: date
@dataclass(frozen=True)
class InstallmentPreview:
    valid: bool
    lines: tuple[InstallmentPreviewLine, ...]
    summary: str             # "12x de R$ 100,00 — 1ª em 10/10/2026" ou motivo do inválido

@dataclass(frozen=True)
class ExpenseRow:
    name: str
    amount_display: str      # "R$ 1.234,56"
    payment_method_label: str
    category_label: str
    installments: int
    is_debtor_part: bool

@dataclass(frozen=True)
class InstallmentRow:
    """Uma parcela vencendo no período, para a tabela da janela principal."""
    name: str                      # nome do gasto-pai
    installment_label: str         # "4/12"
    amount_display: str            # "R$ 123,45"
    due_date_display: str          # "DD/MM/YYYY"
    payment_method_label: str
    category_label: str
    status: str                    # "Pago" | "Pendente" | "Vencido"
```

### `db` — read helpers aditivos (Requirements 3 e 8)

Os repositories atuais não listam o suficiente para os dropdowns nem para a listagem por
parcela. Adições **aditivas** (sem alterar assinaturas existentes), cada uma com teste em
`tests/db/`:

Referências para os formulários (Requirement 3):

- `PersonRepository.list_with_ids() -> list[tuple[int, str]]`
  (mantém `list_all() -> list[str]` intacto).
- `CategoryRepository.list_all() -> list[tuple[int, str, bool]]`.
- `PaymentMethodRepository.list_all() -> list[tuple[int, str, str]]`  # (id, name, type)
- `CardRepository.list_all() -> list[tuple[int, str, int, int]]`      # (id, nickname, pm_id, due_day)
  e `CardRepository.get_by_payment_method(payment_method_id: int) -> Card | None`
  (o formulário escolhe a forma de pagamento, e o preview de crédito precisa do `Card` para o
  `due_day`).

Listagem por parcela (Requirement 8):

- `InstallmentRepository.list_by_reference_period(year: int, month: int) -> list[Installment]`
  — parcelas cuja competência (`reference_year`/`reference_month`) é o mês/ano, ordenadas por
  vencimento e número. Usada pela listagem mensal. `list_by_due_period` (filtro por prefixo ISO
  de `due_date`) continua disponível, mas não alimenta mais a listagem.
- `ExpenseRepository.list_by_ids(ids: Iterable[int]) -> dict[int, Expense]`
  — resolve os gastos-pai de um conjunto de parcelas em uma única query (evita N+1).
- `PaymentRepository.total_paid_for_installments(ids: Iterable[int]) -> dict[int, int]`
  — soma de pagamentos por parcela via `GROUP BY installment_id` (uma query), espelhando
  `total_paid_for_installment` para um lote.

Todas retornam `[]`/`{}` em tabela vazia, nunca `None`.

### `ui/viewmodels/references.py` — `ReferenceDataViewModel`

Carrega as listas de referência para os dropdowns. Recebe uma `Session` (ou factory) e devolve
DTOs:

```python
class ReferenceDataViewModel:
    def __init__(self, session: Session) -> None: ...
    def people(self) -> list[PersonRef]: ...
    def categories(self) -> list[CategoryRef]: ...
    def payment_methods(self) -> list[PaymentMethodRef]: ...
    def cards(self) -> list[CardRef]: ...
```

### `ui/viewmodels/expense_form.py` — `ExpenseFormViewModel`

Coração da etapa. Puro (sem Qt). Entradas já convertidas (centavos/`date`) pela view via
`formatting`. Responsabilidades:

1. **Visibilidade de campos** (Requirement 4) — função pura:

```python
def compute_visibility(payment_method_type: str, category_requires_debtor: bool) -> FieldVisibility:
    return FieldVisibility(
        show_modality=(payment_method_type == "card"),
        show_debtor=category_requires_debtor,
    )
```

2. **Preview de parcelas** (Requirement 5) — pura:

```python
def build_preview(self, draft: ExpenseDraft, card: CardRef | None) -> InstallmentPreview: ...
```

- Crédito (card + modality="credit"): usa `core.services.due_date.calculate_due_dates(
  ref_month, ref_year, total_installments, Card(...due_day...))`.
- Boleto: `due_date_for_boleto(user_date)`; pix/cash/débito:
  `due_date_for_cash_or_pix_or_debit(purchase_date, user_date)` para a 1ª; parcelas seguintes
  avançam mês a mês a partir dela (escopo mínimo: parcelamento típico é crédito).
- Rateio de centavos: `base = total // n; resto = total % n`; resto na 1ª parcela.
- Inválido → `InstallmentPreview(valid=False, lines=(), summary=motivo)`.

3. **Validação + persistência** (Requirements 6 e 7):

```python
def validate(self, draft: ExpenseDraft) -> list[str]: ...       # erros legíveis; [] = ok
def save(self, draft: ExpenseDraft) -> SaveResult: ...          # abre UoW, commit único
```

`ExpenseDraft` é um dataclass de entrada (campos já convertidos):

```python
@dataclass
class ExpenseDraft:
    name: str
    total_amount: int           # centavos
    ref_month: int; ref_year: int
    person_id: int
    category_id: int
    payment_method_id: int
    payment_method_type: str
    total_installments: int
    purchase_date: date | None
    user_due_date: date | None  # boleto/pix/cash/débito sem data de compra
    modality: Literal["credit","debit"] | None
    debtor_id: int | None
    split: bool
    split_debtor_ids: list[int] # usado só quando split=True
    card: CardRef | None        # presente quando forma == card
```

#### Fluxo de `save` (sem split)

```
save(draft)
  errs = validate(draft);  if errs: return SaveResult(ok=False, errors=errs)
  with unit_of_work(session_factory) as session:          # commit no __exit__ sem erro
      exp_repo = ExpenseRepository(session)
      inst_repo = InstallmentRepository(session)
      expense = Expense(... draft ...)                     # group_id=None, debtor_id=draft.debtor_id
      saved = exp_repo.add(expense)                        # flush → id
      for line in preview.lines:                           # preview recalculado p/ consistência
          inst_repo.add(Installment(expense_id=saved.id, number=line.number,
                                    amount=line.amount_centavos, due_date=line.due_date))
  return SaveResult(ok=True, expense_id=saved.id)
```

#### Fluxo de `save` (com split, Requirement 7)

```
base = Expense(... draft ..., total_amount=draft.total_amount)
parts = core.services.expense_split.split_expense(base, draft.split_debtor_ids, draft.total_amount)
with unit_of_work(...) as session:
    for part in parts:                                     # N+1 gastos irmãos, mesmo group_id
        saved = ExpenseRepository(session).add(part)
        for line in preview_for(part): InstallmentRepository(session).add(...)
# commit único
```

O preview de parcelas por parte reusa a mesma rotina de rateio aplicada ao `part.total_amount`.

### `ui/unit_of_work.py` — fronteira transacional

```python
@contextmanager
def unit_of_work(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
```

Centraliza a regra "a `ui` é dona do commit". Os viewmodels recebem a `session_factory` por
injeção (o `desktop` passa a de `db.session`; os testes passam a factory do fixture
`migrated_engine`).

### `ui/viewmodels/expense_list.py` — `InstallmentListViewModel`

```python
class InstallmentListViewModel:
    def __init__(self, session: Session, refs: RefLookup) -> None: ...
    def rows_for_period(self, year: int, month: int) -> list[InstallmentRow]: ...
```

A listagem é **por parcela**, não por gasto (Requirement 8.1). Fluxo:

1. `InstallmentRepository.list_by_reference_period(year, month)` → parcelas com competência no
   período (a coluna de vencimento e o status continuam vindo de `due_date`).
   Regra de competência do cartão de crédito: o mês M cobre compras do dia `closing_day`+1 de M
   até o dia `closing_day` de M+1 (compra no dia `<= closing_day` cai na competência do mês
   anterior; sem data de compra, a competência é o mês de referência).
2. Coleta os `expense_id` únicos e resolve os gastos-pai via `ExpenseRepository.list_by_ids`
   (uma query), montando um dict `id → Expense`.
3. Resolve o total pago de todas as parcelas de uma vez via
   `PaymentRepository.total_paid_for_installments` (uma query).
4. `map_installment_to_row(installment, expense, pm_label, cat_label, total_paid, today)` —
   função pura, testada — monta o `InstallmentRow` com `parcela = "n/total"`, valor em `R$`,
   vencimento `DD/MM/YYYY` e status classificado por `classify_installment_status`.

Status (Requirement 8.4), função pura:

```python
def classify_installment_status(amount: int, total_paid: int, due_date: date, today: date) -> str:
    if total_paid >= amount:          # espelha core.installment_status.is_paid
        return "Pago"
    return "Vencido" if due_date < today else "Pendente"
```

Rótulos de forma de pagamento/categoria vêm do `RefLookup` (dict id→nome montado uma vez a
partir das listas de referência).

### Views (Qt)

- `widgets/month_selector.py`: `QComboBox` (meses pt-BR) + `QSpinBox` (ano); emite
  `period_changed(year, month)`.
- `windows/main_window.py`: `QMainWindow` com `QVBoxLayout`: MonthSelector no topo, `QTableWidget`/
  `QTableWidget` no meio, barra com botão "Lançar gasto" embaixo. Reage a `period_changed`
  recarregando via `InstallmentListViewModel` (linhas = parcelas que vencem no período).
  Colunas: **Nome, Parcela, Valor, Vencimento, Forma de pagamento, Categoria, Status** (o status
  é texto; coloração vermelho/verde conforme §9 é opcional nesta etapa). Default = mês/ano atuais.
- `windows/expense_dialog.py`: `QDialog` + `QFormLayout`. Liga sinais dos combos de forma de
  pagamento/categoria a `compute_visibility` para mostrar/esconder modalidade e devedor; liga
  mudanças de valor/parcelas a `build_preview` para atualizar o rótulo de preview. No "OK",
  converte os campos via `formatting`, chama `ExpenseFormViewModel.save` e fecha em sucesso.

As views são mantidas finas: nenhuma regra de negócio, só ligação sinal→viewmodel e
viewmodel→widget.

### Integração com `apps/desktop`

`desktop/window.py` hoje tem um `MainWindow` placeholder. Opção escolhida: **`desktop` passa a
importar `ui.windows.MainWindow`** e injeta a session factory. `desktop/main.py` muda só a import
do `MainWindow` (de `desktop.window` para `ui.windows`), preservando a ordem
`configure_logging → bootstrap_database → QApplication → window.show() → app.exec()`. O placeholder
`desktop/window.py` é removido ou passa a reexportar de `ui` para não quebrar testes existentes —
decidir na task conferindo `tests/desktop/test_main.py`.

## Data Models

Nenhuma tabela nova. Reuso integral de `core.domain` (`Expense`, `Installment`, `Card`) e dos
models/repositories de `db`. Os únicos "modelos" novos são DTOs de leitura em `ui/dto.py`,
inteiramente em memória e sem Qt.

Mapeamento de `ExpenseDraft` → `core.domain.Expense`:

| ExpenseDraft              | Expense                         |
|---------------------------|---------------------------------|
| name                      | name                            |
| total_amount (centavos)   | total_amount                    |
| ref_month / ref_year      | ref_month / ref_year            |
| person_id                 | person_id                       |
| category_id               | category_id                     |
| payment_method_id         | payment_method_id               |
| total_installments        | total_installments              |
| purchase_date             | purchase_date                   |
| modality                  | modality (None se não-cartão)   |
| debtor_id                 | debtor_id (None se não exige)   |
| —                         | group_id (None; split preenche) |

## Error Handling

- **Validação de entrada** (viewmodel `validate`): nome vazio, `total_amount <= 0`,
  `total_installments < 1`, `ref_month` fora de 1–12, data obrigatória ausente (boleto sem
  `user_due_date`; pix/cash/débito sem `purchase_date` e sem `user_due_date`), split marcado sem
  devedores. Cada erro é string legível em pt-BR com o valor ofensor. A view bloqueia o save.
- **Erros de domínio**: `calculate_due_dates`, `split_expense` e os `due_date_for_*` já levantam
  `ValueError` com mensagem clara; o viewmodel converte em mensagem de preview inválido ou erro
  de save, sem vazar stack trace para o usuário.
- **Erros de persistência**: qualquer exceção dentro do `unit_of_work` dispara `rollback`
  (nenhum gasto parcial). O viewmodel retorna `SaveResult(ok=False, errors=[...])`; a view mostra
  `QMessageBox`.
- **Formatação**: `reais_str_to_centavos`/`br_to_date` levantam `ValueError`; a view trata e
  marca o campo como inválido antes de chegar ao viewmodel.

## Testing Strategy

TDD obrigatório (`.kiro/steering/tdd-workflow.md`): **red antes de green**. Suíte inteira verde
antes de começar (`uv run pytest`). Novos testes em `tests/ui/` (criar `tests/ui/__init__.py` e,
se preciso, `tests/ui/conftest.py` reusando os fixtures de `tests/db/conftest.py`).

Camadas de teste:

1. **Puros, sem Qt nem DB** (`tests/ui/`):
   - `formatting`: centavos↔reais e date↔DD/MM/YYYY, incluindo erros (valor ofensor na mensagem).
   - `compute_visibility`: matriz forma×categoria.
   - `build_preview`: crédito (usa aceitação nº1 do roadmap — set/2026, 12x, dia 10 → 1ª em
     10/10/2026, 12ª em 10/09/2027), rateio de centavos, casos inválidos.
   - `map_expense_to_row`: formatação de reais pt-BR e marcação de devedor.
   - `validate`: cada regra de erro.
2. **Integração viewmodel + DB** (`tests/ui/`, fixtures de `tests/db`):
   - `save` sem split: 1 Expense + N Installments; soma das parcelas == total.
   - `save` com split: N+1 gastos irmãos com mesmo `group_id`; soma == total.
   - `rollback`: injeta falha e confirma que nada foi persistido.
   - `rows_for_period`: insere parcelas com vencimentos em meses diferentes e confirma as
     `InstallmentRow`s aparecem no mês de competência de cada parcela (compra 6x em junho → 4ª em setembro),
     período vazio → `[]`; e `classify_installment_status` (pago/pendente/vencido).
   - read helpers de `db`: shape e conteúdo (ficam em `tests/db/`).
3. **Isolamento** (`tests/ui/`): teste que importa `ui.viewmodels` e afirma que `PySide6` não
   está entre os módulos importados por eles (espelha o teste de isolamento do `core`/`db`).

As views Qt (windows/widgets) **não** entram em teste automatizado nesta etapa (exigiriam
`QApplication` headless); a lógica que importa está nos viewmodels puros, que são testados. A
verificação manual da janela fica como passo de smoke test no fim das tasks.

## Versioning

- `packages/ui` nasce em `0.1.0`.
- `apps/desktop`: MINOR bump (`0.1.0 → 0.2.0`) — passa a ter UI real.
- `uv sync` após os bumps; lockfile no mesmo commit (regra de versionamento).
