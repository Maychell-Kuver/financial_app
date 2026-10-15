# Design Document: db-repositories-financialapp

## Overview

A camada de repositories traduz entre as dataclasses puras de `core.domain` e os models
SQLAlchemy de `db.models`, persistindo em SQLite. É a fase **green** de um ciclo TDD: os
testes em `tests/db/test_repositories.py` já existem e definem o contrato; este design
descreve a implementação que os torna verdes.

Princípios que guiam o design (alinhados a `docs/arquitetura.md` e às regras de clean code):

- **Direção de dependência**: `db → core`. O `db` conhece o `core`; o `core` nunca importa `db` nem SQLAlchemy.
- **Fronteira de conversão única**: dataclass ↔ model acontece só nos repositories.
- **Injeção de dependência**: a `Session` entra pelo construtor; o repository nunca cria engine/session.
- **Commit é do chamador**: os repositories dão `flush` (para popular PKs), nunca `commit`.
- **Centavos e ISO**: valores em INTEGER; `date` do domínio ↔ string ISO `YYYY-MM-DD` no banco.

## Architecture

```
packages/db/src/db/repositories/
├── __init__.py              # re-exporta os 7 repositories
├── _mappers.py              # funções puras model ↔ dataclass (sem estado)
├── person.py                # PersonRepository
├── category.py              # CategoryRepository
├── payment_method.py        # PaymentMethodRepository
├── card.py                  # CardRepository
├── expense.py               # ExpenseRepository
├── installment.py           # InstallmentRepository
└── payment.py               # PaymentRepository
```

Um arquivo por repository (SRP, arquivos pequenos). As conversões ficam em `_mappers.py`
para evitar duplicação entre repositories e manter cada classe focada na persistência.

### Fluxo de uma escrita (ex.: `ExpenseRepository.add`)

```
caller → add(Expense)                       # dataclass de domínio
         └─ _mappers.expense_to_model()      # Expense → models.Expense
             └─ session.add(model); flush()  # PK gerada
                 └─ _mappers.model_to_expense()  # models.Expense → Expense (com id)
                     └─ return Expense        # dataclass com id preenchido
```

## Components and Interfaces

### `_mappers.py` — conversões puras

Funções sem estado, uma por sentido e por entidade onde há conversão não-trivial. As
conversões de data concentram-se aqui para não espalhar `isoformat()` / `date.fromisoformat()`.

```python
def date_to_iso(value: date) -> str: ...          # date → "YYYY-MM-DD"
def iso_to_date(value: str) -> date: ...           # "YYYY-MM-DD" → date

def expense_to_model(e: Expense) -> models.Expense: ...
def model_to_expense(m: models.Expense) -> Expense: ...

def card_to_model(c: Card) -> models.Card: ...
def model_to_card(m: models.Card) -> Card: ...

def installment_to_model(i: Installment) -> models.Installment: ...
def model_to_installment(m: models.Installment) -> Installment: ...

def payment_to_model(p: Payment) -> models.Payment: ...
def model_to_payment(m: models.Payment) -> Payment: ...
```

Regra de datas: `iso_to_date` usa `date.fromisoformat`; `date_to_iso` usa `value.isoformat()`.
A mensagem de erro de uma conversão inválida inclui o valor ofensor (regra de clean code).

### Repositories simples (id-based)

`PersonRepository`, `CategoryRepository` e `PaymentMethodRepository` trabalham com valores
primitivos (não há dataclass de domínio para `person` / `category` / `payment_method`).

```python
class PersonRepository:
    def __init__(self, session: Session) -> None: ...
    def add(self, name: str) -> int: ...            # retorna id
    def get(self, person_id: int) -> str | None: ... # retorna name
    def list_all(self) -> list[str]: ...             # nomes

class CategoryRepository:
    def __init__(self, session: Session) -> None: ...
    def add(self, name: str, requires_debtor: bool) -> int: ...
    def requires_debtor(self, category_id: int) -> bool: ...  # INTEGER 0/1 → bool

class PaymentMethodRepository:
    def __init__(self, session: Session) -> None: ...
    def add(self, name: str, type: str) -> int: ...
```

`CategoryRepository` converte `bool` ↔ INTEGER: grava `1`/`0`, lê `row.requires_debtor == 1`.

### Repositories de dataclass (entity-based)

`CardRepository`, `ExpenseRepository`, `InstallmentRepository`, `PaymentRepository` falam em
dataclasses de domínio e usam `_mappers`.

```python
class CardRepository:
    def add(self, card: Card) -> Card: ...           # id populado
    def get(self, card_id: int) -> Card | None: ...

class ExpenseRepository:
    def add(self, expense: Expense) -> Expense: ...
    def get(self, expense_id: int) -> Expense | None: ...
    def list_by_period(self, year: int, month: int) -> list[Expense]: ...

class InstallmentRepository:
    def add(self, installment: Installment) -> Installment: ...
    def get(self, installment_id: int) -> Installment | None: ...
    def list_by_expense(self, expense_id: int) -> list[Installment]: ...

class PaymentRepository:
    def add(self, payment: Payment) -> Payment: ...
    def total_paid_for_installment(self, installment_id: int) -> int: ...
    def list_by_installment(self, installment_id: int) -> list[Payment]: ...
```

### Padrão de leitura `get` → `None`

Todos os `get` usam `session.get(Model, id)` e retornam `None` quando a linha não existe,
convertendo para dataclass apenas quando há resultado.

### `total_paid_for_installment`

Usa agregação SQL com fallback a zero:

```python
total = session.query(func.coalesce(func.sum(models.Payment.amount), 0)) \
               .filter(models.Payment.installment_id == installment_id).scalar()
return int(total)
```

`COALESCE(..., 0)` garante `0` quando não há pagamentos (Req 9.3), sem ramo condicional extra.

## Data Models

Nenhum model novo. Os repositories reutilizam os sete models de `db.models` já migrados
(migration 001). A única transformação de dados é:

| Domínio (dataclass) | Banco (model/coluna) | Conversão |
|---|---|---|
| `Installment.due_date: date` | `installment.due_date: TEXT` | `isoformat()` / `fromisoformat()` |
| `Payment.date: date` | `payment.date: TEXT` | `isoformat()` / `fromisoformat()` |
| `Category.requires_debtor` (bool no repo) | `category.requires_debtor: INTEGER` | `1`/`0` ↔ `bool` |
| demais campos | mesmas colunas | cópia direta |

## Error Handling

- **`get` de id inexistente**: retorna `None` (não levanta). Contrato dos testes.
- **Conversão de data inválida**: `iso_to_date` propaga/levanta `ValueError` com o valor ofensor.
- **Violação de integridade** (FK/CHECK/UNIQUE): o `flush` propaga `IntegrityError` do SQLAlchemy
  para o chamador decidir (os testes de constraint vivem em `test_migration.py`/`test_models.py`,
  não nos repositories). Os repositories não engolem exceções de integridade.
- **Commit/rollback**: responsabilidade do chamador; o repository só faz `flush`.

## Testing Strategy

Os testes já existem (`tests/db/test_repositories.py`, 18 casos) e NÃO serão alterados. Eles
rodam contra o `session` fixture do `tests/db/conftest.py` — um SQLite de arquivo temporário
com a migration 001 aplicada e `foreign_keys=ON`. Cobrem:

- **Simples**: `add` retorna id, `get` retorna valor, `list_all`, flag `requires_debtor` ↔ bool.
- **Dataclass**: round-trip de `Card`/`Expense`/`Installment`/`Payment`, `get` inexistente → `None`,
  preservação de `group_id`/`debtor_id`, `due_date` volta como `date`.
- **Consultas**: `list_by_period`, `list_by_expense`, `list_by_installment`.
- **Agregação**: `total_paid_for_installment` com pagamentos e sem pagamentos (→ 0).

Critério de pronto: `uv run pytest` com a suíte inteira (core + db) verde, sem tocar nos testes.

## Design Decisions and Rationale

- **`_mappers.py` separado dos repositories**: evita duplicar conversão de data/bool entre
  classes e mantém cada repository focado em persistência (SRP; sem duplicação).
- **Repositories simples retornam primitivos**: `person`/`category`/`payment_method` não têm
  dataclass de domínio no `core`; criar uma só para a borda do db seria peso morto. Os testes
  esperam `int`/`str`/`bool`.
- **`flush` em vez de `commit`**: popular PKs sem fechar a transação permite ao chamador agrupar
  várias escritas (ex.: um `Expense` + suas `Installment`) numa transação só.
- **`COALESCE` para total pago**: expressa a regra "sem pagamento = 0" no SQL, sem `if` no Python.
- **Versão do pacote `db`**: esta feature adiciona a camada de repositories (novo módulo),
  então a versão sobe de `0.1.0` para `0.2.0` (MINOR), conforme as regras de versionamento.
