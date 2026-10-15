# Design Document — `tdd-core-financialapp`

## Overview

O objetivo deste documento é definir a arquitetura e os contratos de implementação do
pacote `core` do FinancialApp. O `core` contém **entidades de domínio puras** e
**serviços de regras de negócio** — sem dependências de ORM ou framework de UI.

Três serviços são implementados:

| Serviço | Responsabilidade |
|---|---|
| `InstallmentStatusService` | Determina se uma parcela está quitada e calcula o saldo devedor |
| `DueDateService` | Calcula datas de vencimento de parcelas (cartão, boleto, pix/débito/dinheiro) |
| `ExpenseSplitService` | Divide um gasto em partes iguais ou desiguais entre pessoas |

Todo o comportamento é testável com objetos Python puros — sem banco de dados, sem Qt,
sem I/O externo.

---

## Architecture

### Monorepo UV com workspaces

```
financial-app/
├── pyproject.toml                  # workspace root — declara packages/core como membro UV
├── packages/
│   └── core/
│       ├── pyproject.toml          # deps de dev: pytest, hypothesis; src layout
│       └── src/core/
│           ├── __init__.py
│           ├── domain/
│           │   ├── __init__.py
│           │   ├── installment.py
│           │   ├── payment.py
│           │   ├── expense.py
│           │   └── card.py
│           └── services/
│               ├── __init__.py
│               ├── installment_status.py
│               ├── due_date.py
│               └── expense_split.py
└── tests/
    ├── conftest.py                 # factories: make_installment, make_payment, make_expense, make_card
    └── core/
        ├── test_domain.py
        ├── test_installment_status.py
        ├── test_due_date.py
        ├── test_split.py
        └── test_acceptance.py
```

**Direção de dependências:** `desktop → ui → core ← db`.
O `core` **nunca importa** `sqlalchemy`, `PySide6`, `PyQt5` nem qualquer binding Qt.

### pyproject.toml — workspace root

```toml
[tool.uv.workspace]
members = ["packages/core"]
```

### pyproject.toml — packages/core

```toml
[project]
name = "core"
version = "0.1.0"
requires-python = ">=3.13"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/core"]

[dependency-groups]
dev = ["pytest>=8.0", "hypothesis>=6.100"]
```

Execução dos testes a partir da raiz do workspace:

```bash
uv run pytest
```

---

## Components and Interfaces

### Domain Layer (`core/domain/`)

Entidades são `@dataclass` simples — sem lógica, sem validação interna, sem ORM.
A validação de invariantes de domínio fica nos serviços.

#### `Installment` (`domain/installment.py`)

```python
from dataclasses import dataclass, field
from datetime import date

@dataclass
class Installment:
    expense_id: int
    number: int          # >= 1
    amount: int          # >= 1, centavos
    due_date: date
    id: int | None = field(default=None)
```

#### `Payment` (`domain/payment.py`)

```python
from dataclasses import dataclass, field
from datetime import date

@dataclass
class Payment:
    installment_id: int
    date: date
    amount: int          # >= 1, centavos
    id: int | None = field(default=None)
```

#### `Expense` (`domain/expense.py`)

```python
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

@dataclass
class Expense:
    name: str                                        # non-empty
    total_amount: int                                # >= 1, centavos
    ref_month: int                                   # 1–12
    ref_year: int                                    # >= 2000
    person_id: int
    category_id: int
    payment_method_id: int
    total_installments: int                          # >= 1
    id: int | None = field(default=None)
    group_id: int | None = field(default=None)
    purchase_date: date | None = field(default=None)
    debtor_id: int | None = field(default=None)
    modality: Literal["credit", "debit"] | None = field(default=None)
```

#### `Card` (`domain/card.py`)

```python
from dataclasses import dataclass, field

@dataclass
class Card:
    payment_method_id: int
    nickname: str        # non-empty
    bank: str            # non-empty
    closing_day: int     # 1–31
    due_day: int         # 1–31
    id: int | None = field(default=None)
```

#### `domain/__init__.py` — re-exportações públicas

```python
from core.domain.installment import Installment
from core.domain.payment import Payment
from core.domain.expense import Expense
from core.domain.card import Card

__all__ = ["Installment", "Payment", "Expense", "Card"]
```

---

### Service Layer (`core/services/`)

Os serviços são **funções puras** — sem estado, sem efeitos colaterais externos.
Cada módulo exporta no máximo 3 funções públicas.

#### `installment_status.py`

```python
_AMOUNT_MIN = 1
_AMOUNT_MAX = 999_999_999

def is_paid(installment: Installment, payments: list[Payment]) -> bool:
    """Return True when total paid >= installment.amount.

    Example:
        >>> is_paid(make_installment(amount=100), [make_payment(amount=100)])
        True
    """
    ...

def outstanding_balance(installment: Installment, payments: list[Payment]) -> int:
    """Return max(0, installment.amount - sum(payments)).

    Example:
        >>> outstanding_balance(make_installment(amount=100), [make_payment(amount=40)])
        60
    """
    ...

def _validate_amounts(installment: Installment, payments: list[Payment]) -> None:
    """Raise ValueError if any amount is outside [1, 999_999_999]."""
    ...
```

**Invariante de consistência (Req 3.8):** `is_paid(i, p) == True ↔ outstanding_balance(i, p) == 0`.
Ambas chamam `_validate_amounts` antes de qualquer cálculo.

#### `due_date.py`

```python
def calculate_due_dates(
    ref_month: int,
    ref_year: int,
    total_installments: int,
    card: Card,
) -> list[date]:
    """Return list[date] of length total_installments.

    First due date is the month following ref_month with day=min(card.due_day, last_day).
    Each subsequent due date advances by 1 month.

    Example:
        >>> calculate_due_dates(9, 2026, 1, Card(..., due_day=10))
        [date(2026, 10, 10)]
    """
    ...

def due_date_for_boleto(user_provided_date: date) -> date:
    """Return user_provided_date unchanged.

    Example:
        >>> due_date_for_boleto(date(2026, 10, 15))
        date(2026, 10, 15)
    """
    ...

def due_date_for_cash_or_pix_or_debit(
    purchase_date: date | None,
    user_provided_date: date | None,
) -> date:
    """Return purchase_date if non-None, else user_provided_date.

    Example:
        >>> due_date_for_cash_or_pix_or_debit(date(2026, 9, 5), None)
        date(2026, 9, 5)
    """
    ...

# ── internal helpers ─────────────────────────────────────────────────────────

def _advance_month(year: int, month: int, months: int) -> tuple[int, int]:
    """Return (new_year, new_month) after advancing `months` months."""
    ...

def _last_day_of_month(year: int, month: int) -> int:
    """Return the last calendar day of the given month."""
    ...

def _clamp_day(day: int, year: int, month: int) -> int:
    """Return min(day, last_day_of_month(year, month))."""
    ...

def _validate_due_date_args(
    ref_month: int, total_installments: int, due_day: int
) -> None:
    """Raise ValueError with offending arg name, value, and accepted range."""
    ...
```

**Decisão de design:** `_advance_month` opera sobre `(year, month)` em vez de um `date`
completo para evitar ambiguidade sobre o dia durante a aritmética de meses — o dia é
clamped apenas ao montar o `date` final. Isso elimina um passo de reclamping desnecessário.

#### `expense_split.py`

```python
import uuid

def split_expense(
    base_expense: Expense,
    debtor_ids: list[int],
    total_amount: int,
) -> list[Expense]:
    """Return N+1 Expense objects: first for responsible person, rest for debtors.

    Equal split; integer remainder goes to first part.

    Example:
        >>> split_expense(base, [2], 50000)
        [Expense(debtor_id=None, total_amount=25000, ...), Expense(debtor_id=2, total_amount=25000, ...)]
    """
    ...

def split_expense_unequal(
    base_expense: Expense,
    parts: list[tuple[int | None, int]],
) -> list[Expense]:
    """Return one Expense per (debtor_id, amount) entry in parts.

    Example:
        >>> split_expense_unequal(base, [(None, 30000), (2, 20000)])
        [Expense(debtor_id=None, total_amount=30000, ...), Expense(debtor_id=2, total_amount=20000, ...)]
    """
    ...

# ── internal helpers ─────────────────────────────────────────────────────────

def _generate_group_id() -> int:
    """Return a positive 32-bit int derived from uuid4."""
    ...

def _build_expense_part(
    base: Expense,
    debtor_id: int | None,
    amount: int,
    group_id: int,
) -> Expense:
    """Return a new Expense copying shared fields from base."""
    ...

def _validate_split_args(debtor_ids: list[int], total_amount: int) -> None:
    """Raise ValueError if debtor_ids is empty or total_amount <= 0."""
    ...

def _validate_unequal_parts(
    parts: list[tuple[int | None, int]], expected_total: int
) -> None:
    """Raise ValueError for empty parts, non-positive amounts, or sum mismatch."""
    ...
```

**Geração de `group_id`:** `uuid.uuid4().int & 0x7FFF_FFFF` — máscara para inteiro de 31 bits
positivo, compatível com coluna `INTEGER` do SQLite sem risco de overflow em sistemas 32-bit.
Se `base_expense.group_id` já estiver definido, ele é reutilizado (o `split_expense` está
re-dividindo um gasto que já faz parte de um grupo).

---

## Data Models

### Fluxo de valores monetários

```
UI (reais, R$)  ──►  centavos (int)  ──►  core / db  ──►  display (/100.0)
```

- Toda aritmética interna usa `int` (centavos). Nenhum `float`.
- Conversão para reais acontece **somente na camada de exibição** (UI).

### Modelo de datas

- Armazenado no SQLite como `TEXT ISO 8601` (`YYYY-MM-DD`).
- Representado no `core` como `datetime.date`.
- Conversão de `str ↔ date` ocorre na **camada `db`** — o `core` nunca recebe `str`.

### Contrato de `group_id` em divisões

| Cenário | Comportamento |
|---|---|
| `base_expense.group_id is None` | Novo `group_id` gerado por `_generate_group_id()` |
| `base_expense.group_id` já preenchido | `group_id` reutilizado (re-divisão de gasto existente) |
| Divisão desigual (`split_expense_unequal`) | Mesmo comportamento acima |

### Aritmética de vencimento (crédito)

```
ref_month = 9, ref_year = 2026, due_day = 10

parcela 1 → month_after(9/2026) = 10/2026 → day = min(10, 31) = 10 → 2026-10-10
parcela 2 → advance(10/2026, 1) = 11/2026 → day = min(10, 30) = 10 → 2026-11-10
...
parcela 12 → advance(10/2026, 11) = 9/2027 → day = min(10, 30) = 10 → 2027-09-10

ref_month = 12, ref_year = 2026, due_day = 31

parcela 1 → month_after(12/2026) = 1/2027 → day = min(31, 31) = 31 → 2027-01-31
parcela 2 → advance(1/2027, 1) = 2/2027 → day = min(31, 28) = 28 → 2027-02-28
```

O clamping garante que `due_day=31` produz datas válidas em meses curtos (fevereiro, abril,
junho, setembro, novembro).

### `conftest.py` — factories

```python
# tests/conftest.py
from datetime import date
from core.domain import Installment, Payment, Expense, Card

def make_installment(**kwargs) -> Installment:
    defaults = {
        "expense_id": 1,
        "number": 1,
        "amount": 10_000,   # R$ 100,00
        "due_date": date(2026, 10, 10),
    }
    return Installment(**{**defaults, **kwargs})

def make_payment(**kwargs) -> Payment:
    defaults = {
        "installment_id": 1,
        "date": date(2026, 10, 10),
        "amount": 10_000,
    }
    return Payment(**{**defaults, **kwargs})

def make_expense(**kwargs) -> Expense:
    defaults = {
        "name": "Test Expense",
        "total_amount": 50_000,  # R$ 500,00
        "ref_month": 9,
        "ref_year": 2026,
        "person_id": 1,
        "category_id": 1,
        "payment_method_id": 1,
        "total_installments": 1,
    }
    return Expense(**{**defaults, **kwargs})

def make_card(**kwargs) -> Card:
    defaults = {
        "payment_method_id": 1,
        "nickname": "Nubank",
        "bank": "Nubank",
        "closing_day": 3,
        "due_day": 10,
    }
    return Card(**{**defaults, **kwargs})
```

---

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions
of a system — essentially, a formal statement about what the system should do. Properties
serve as the bridge between human-readable specifications and machine-verifiable correctness
guarantees.*

### Property 1: `is_paid` ↔ `outstanding_balance == 0` (consistency invariant)

*For any* `Installment` with `amount` in [1, 999_999_999] and *any* list of `Payment`
objects with `amount` in [1, 999_999_999], `is_paid` returns `True` if and only if
`outstanding_balance` returns `0`.

**Validates: Requirements 3.8**

---

### Property 2: `outstanding_balance` is never negative

*For any* valid `Installment` and *any* list of valid `Payment` objects,
`outstanding_balance` SHALL return a value ≥ 0.

**Validates: Requirements 3.4, 3.5**

---

### Property 3: Due date list length equals `total_installments`

*For any* `ref_month` ∈ [1, 12], `ref_year` ≥ 2000, `total_installments` ∈ [1, 48],
and `card.due_day` ∈ [1, 31], `len(calculate_due_dates(...))` SHALL equal
`total_installments`.

**Validates: Requirements 4.6**

---

### Property 4: All due dates are strictly after the reference month start

*For any* valid inputs to `calculate_due_dates`, every `date` in the returned list
SHALL be strictly after `date(ref_year, ref_month, 1)`.

**Validates: Requirements 4.5**

---

### Property 5: Boleto identity

*For any* non-`None` `date` object `d`, `due_date_for_boleto(d)` SHALL return `d`
(the exact same value).

**Validates: Requirements 5.6**

---

### Property 6: Equal split sum invariant

*For any* valid `base_expense` and *any* non-empty `debtor_ids` list with
`total_amount` > 0, the sum of `total_amount` across all returned `Expense` objects
SHALL equal the original `total_amount`.

**Validates: Requirements 6.7**

---

### Property 7: Equal split group invariant

*For any* valid inputs to `split_expense`, every returned `Expense` SHALL share the
same `group_id` and that `group_id` SHALL not be `None`.

**Validates: Requirements 6.8**

---

### Property 8: Unequal split sum invariant

*For any* valid `base_expense` and *any* non-empty `parts` list where all amounts are
positive and `sum(amounts) == base_expense.total_amount`, the sum of `total_amount`
across all returned `Expense` objects SHALL equal `base_expense.total_amount`.

**Validates: Requirements 7.8**

---

## Error Handling

### Princípio geral

Toda `ValueError` levantada pelos serviços deve incluir:

1. O **nome do argumento** inválido.
2. O **valor recebido**.
3. O **intervalo aceito** ou a **forma esperada**.

### Tabela de erros por serviço

#### `InstallmentStatusService`

| Condição | Mensagem (template) |
|---|---|
| `installment.amount` fora de [1, 999_999_999] | `"installment.amount={value!r} is outside the accepted range [1, 999_999_999]"` |
| `payment.amount` fora de [1, 999_999_999] | `"payment.amount={value!r} is outside the accepted range [1, 999_999_999]"` |

#### `DueDateService`

| Condição | Mensagem (template) |
|---|---|
| `ref_month` fora de [1, 12] | `"ref_month={value!r} is outside the accepted range [1, 12]"` |
| `total_installments` fora de [1, 48] | `"total_installments={value!r} is outside the accepted range [1, 48]"` |
| `card.due_day` fora de [1, 31] | `"card.due_day={value!r} is outside the accepted range [1, 31]"` |
| `user_provided_date` não é `date` ou é `None` (boleto) | `"user_provided_date={value!r} must be a datetime.date object, got {type(value)!r}"` |
| Ambos `purchase_date` e `user_provided_date` são `None` | `"both purchase_date and user_provided_date are None; at least one must be provided"` |

#### `ExpenseSplitService`

| Condição | Mensagem (template) |
|---|---|
| `debtor_ids` vazio | `"debtor_ids={value!r} must contain at least one debtor ID"` |
| `total_amount` ≤ 0 | `"total_amount={value!r} must be a positive integer (> 0)"` |
| `parts` vazio | `"parts={value!r} must contain at least one entry"` |
| `amount` ≤ 0 em `parts` | `"parts entry amount={value!r} must be a positive integer (> 0)"` |
| Soma das partes ≠ `base_expense.total_amount` | `"sum of parts amounts={received!r} does not match base_expense.total_amount={expected!r} (difference={diff!r})"` |

---

## Testing Strategy

### Execução

```bash
uv run pytest          # todos os testes
uv run pytest -x       # pare no primeiro erro (útil durante TDD)
```

### Estrutura dos arquivos de teste

| Arquivo | Conteúdo |
|---|---|
| `test_domain.py` | Instanciação das entidades; campos obrigatórios; defaults corretos |
| `test_installment_status.py` | Testes de exemplo + propriedades Hypothesis |
| `test_due_date.py` | Testes de exemplo por modalidade + propriedades Hypothesis |
| `test_split.py` | Testes de exemplo (igual e desigual) + propriedades Hypothesis |
| `test_acceptance.py` | Cenário end-to-end "Airbnb Chalé" (Requirement 8) |

### Abordagem dual: exemplos + propriedades

**Testes de exemplo** cobrem:
- Caminhos felizes específicos (ex.: `ref_month=9, due_day=10 → date(2026, 10, 10)`).
- Casos de borda documentados (ex.: `ref_month=12` → rolamento de ano).
- Caminhos de erro — `ValueError` levantada com mensagem correta.
- Cenário de aceitação end-to-end (Requirement 8).

**Testes de propriedade** (Hypothesis) cobrem as 8 propriedades listadas acima.
Cada teste de propriedade roda no mínimo 100 iterações e é anotado com:

```python
# Feature: tdd-core-financialapp, Property N: <texto da propriedade>
```

### Strategies Hypothesis por serviço

#### `InstallmentStatusService` (Properties 1 e 2)

```python
from hypothesis import given, settings
from hypothesis import strategies as st

valid_amount = st.integers(min_value=1, max_value=999_999_999)

@given(
    inst_amount=valid_amount,
    payment_amounts=st.lists(valid_amount, min_size=0, max_size=20),
)
@settings(max_examples=200)
def test_is_paid_consistency(inst_amount, payment_amounts):
    # Feature: tdd-core-financialapp, Property 1: is_paid ↔ outstanding_balance == 0
    ...
```

#### `DueDateService` (Properties 3, 4 e 5)

```python
@given(
    ref_month=st.integers(1, 12),
    ref_year=st.integers(2000, 2100),
    total_installments=st.integers(1, 48),
    due_day=st.integers(1, 31),
)
@settings(max_examples=200)
def test_due_dates_length(ref_month, ref_year, total_installments, due_day):
    # Feature: tdd-core-financialapp, Property 3: list length == total_installments
    ...
```

#### `ExpenseSplitService` (Properties 6, 7 e 8)

```python
@given(
    total_amount=st.integers(1, 999_999_999),
    debtor_ids=st.lists(st.integers(1, 100), min_size=1, max_size=10),
)
@settings(max_examples=200)
def test_split_sum_invariant(total_amount, debtor_ids):
    # Feature: tdd-core-financialapp, Property 6: sum of parts == total_amount
    ...
```

### Isolamento e independência (F.I.R.S.T.)

- **Fast**: nenhuma I/O de disco, rede ou banco — apenas objetos Python em memória.
- **Independent**: cada teste cria seus próprios objetos via factories; nenhum estado
  compartilhado entre testes.
- **Repeatable**: Hypothesis usa seed determinístico em CI (`--hypothesis-seed=0` no
  `pyproject.toml` para runs de CI).
- **Self-validating**: `assert` e `pytest.raises` — resultado binário, sem inspeção manual.
- **Timely**: testes escritos antes (ou junto) da implementação (TDD).

### Verificação de isolamento do `core`

```bash
# deve retornar zero linhas — se retornar algo, o build quebra
grep -r "import sqlalchemy\|import PySide6\|import PyQt" packages/core/src/
```

Este check pode ser adicionado como `test_domain.py::test_no_forbidden_imports` usando
`subprocess.run` para garantir que CI detecta violações automaticamente.
