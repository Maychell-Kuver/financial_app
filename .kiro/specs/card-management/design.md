# Design Document — card-management

## Overview

A feature adiciona o cadastro de cartões (criar, editar, excluir) ao aplicativo. O usuário abre o gerenciamento por um botão "Cartões" na `MainWindow`, ao lado de "Lançar gasto". Cada cartão é gravado em duas tabelas já existentes, `payment_method` (com `type = 'card'` e `name` igual ao apelido) e `card`, sempre em uma única Unidade_de_Trabalho. Não há mudança de schema nem migração.

O `ExpenseDialog`, `compute_visibility` e `ExpenseFormViewModel` não mudam (Req 8.9). Como o `ReferenceDataViewModel` lê `payment_method` e `card` do banco a cada abertura do diálogo, o cartão cadastrado aparece no formulário de gasto sem nenhum código novo naquela tela.

> Nota (spec `credit-card-competence-month-fix`): a listagem mensal de gastos agrupa as parcelas pelo mês de competência (`reference_month`/`reference_year`, via `InstallmentRepository.list_by_reference_period`), e `CardRepository.list_all` passou a devolver também `closing_day`. A coluna de vencimento e o status continuam derivados de `due_date`. A competência do crédito segue a regra da fatura: o mês M cobre compras do dia `closing_day`+1 de M até o dia `closing_day` de M+1 (compra no dia `<= closing_day` cai no mês anterior). O texto original abaixo permanece como histórico.

### Decisões principais

| Decisão | Escolha | Motivo |
|---|---|---|
| Onde fica a lógica | `CardManagementViewModel` (sem Qt, sem uso direto de SQLAlchemy) + módulo puro `card_validation.py` | Req 9.4 e 9.5; testável sem Qt |
| Como o viewmodel detecta duplicidade e FK em uso sem importar `sqlalchemy` | Os repositories levantam **exceções próprias** definidas em `db.repositories.errors` (`DuplicatePaymentMethodNameError`, `PaymentMethodInUseError`, `RecordNotFoundError`, `InvalidRecordValueError`) | O viewmodel já importa `db.repositories`; nada de `sqlalchemy.exc` nele |
| Falhas genéricas de persistência (rollback induzido, disco, etc.) | O viewmodel captura `Exception` em **um único ponto** (`_execute`) e converte em mensagem pt-BR | Evita importar `SQLAlchemyError`; o `unit_of_work` já fez rollback e relançou |
| Checagem de duplicidade case-insensitive | Explícita, em `PaymentMethodRepository.find_id_by_name_casefold`, comparando com `str.casefold()` em Python, além do `UNIQUE` | `lower()` do SQLite só trata ASCII; "Ágil" e "ágil" não colidiriam |
| Contagem de Gastos_Vinculados | `ExpenseRepository.count_by_payment_method(payment_method_id) -> int` | A tabela `expense` pertence ao `ExpenseRepository`; é leitura pura e roda na mesma transação da exclusão |
| Limites de texto | Constantes no módulo de validação do viewmodel (50) e no repo de forma de pagamento (100) | Cada camada protege o próprio contrato (Req 2.1, 6.3) |
| Limites de dia 1–31 | Constantes `CARD_DAY_MIN`/`CARD_DAY_MAX` em `db.repositories.card`, importadas pela validação | Fonte única; viewmodel e repo nunca divergem |
| Estado dos botões Editar/Excluir | `CardsDialog` consulta `QItemSelectionModel.hasSelection()` e atualiza os botões no sinal `itemSelectionChanged` e após cada recarga | Req 5.8; sem estado duplicado |
| Tratamento da factory na MainWindow | `try/except Exception` em volta de factory + `exec`; recarrega **só** quando não houve exceção; registra log JSON e mostra aviso não-modal na status bar | Req 7.5 e 7.6 |

### Pesquisa e achados que informam o design

Todos os achados vêm da leitura do código do repositório (não houve pesquisa externa, pois o stack é o já adotado):

- `unit_of_work` abre a sessão, faz commit na saída limpa e rollback + re-raise em qualquer exceção. O commit também fica dentro do `with`, então uma falha de commit é capturada pelo mesmo `try` do viewmodel.
- `create_db_engine` liga `PRAGMA foreign_keys = ON` em toda conexão. Logo, apagar uma `payment_method` referenciada por `expense` gera `IntegrityError` na flush; é a segunda linha de defesa depois da contagem explícita.
- `card.payment_method_id` é `UNIQUE` e FK para `payment_method`. A exclusão precisa remover primeiro `card` e depois `payment_method`.
- `expense.payment_method_id` é FK obrigatória. `installment` referencia `expense`, não `payment_method`; portanto "Gastos_Vinculados" são só linhas de `expense`.
- `tests/ui/test_viewmodel_isolation.py` já varre `ui/viewmodels/` por Qt, `db.models`, `.query(` e imports de `sqlalchemy` fora de `sqlalchemy.orm.{Session,sessionmaker}` e `sqlalchemy.exc`. Os módulos novos de cartão serão cobertos por essa varredura sem alterar o teste.
- `sqlite lower()` não trata caracteres não ASCII; por isso a checagem usa `casefold()` em Python.

### Ponto de atenção sobre o Req 9.5 (transitividade)

O texto do Req 9.5 diz que nenhum módulo importado "direta ou transitivamente" pelo viewmodel pode pertencer a `sqlalchemy`. Isso é impossível de cumprir literalmente: o viewmodel precisa de `db.repositories` e de `ui.unit_of_work`, e ambos importam `sqlalchemy`. O design adota a interpretação **direta**, que é a mesma do guard existente: nos módulos de cartão em `ui/viewmodels/` não há import de Qt, de `db.models`, de `sqlalchemy.exc`, nem chamada `.query(`. O único import de `sqlalchemy` permitido é `from sqlalchemy.orm import Session, sessionmaker` para anotação de tipo (mesmo padrão de `references.py`). Recomendo ajustar o texto do Req 9.5 para "diretamente".

## Architecture

### Dependências entre pacotes

```mermaid
flowchart LR
    desktop --> ui
    ui --> core
    ui --> db
    db --> core
```

A direção `desktop → ui → core ← db` é preservada. `ui` já consome `db.repositories` nos viewmodels existentes. O `core` não muda (Req 12.4). As exceções novas ficam em `db`, não em `core`.

### Componentes

```mermaid
flowchart TB
    subgraph ui_windows [ui.windows - Qt]
        MW[MainWindow<br/>cards_button, cards_dialog_factory]
        CD[CardsDialog<br/>tabela, Novo, Editar, Excluir]
        CF[CardFormDialog<br/>QFormLayout]
    end
    subgraph ui_vm [ui.viewmodels - sem Qt]
        VM[CardManagementViewModel]
        VAL[card_validation<br/>validate_card_form]
    end
    DTO[ui.dto<br/>CardRow, CardFormValues,<br/>CardFieldError, CardOperationResult]
    UOW[ui.unit_of_work]
    subgraph db_repos [db.repositories]
        PMR[PaymentMethodRepository<br/>+ update_name, delete,<br/>find_id_by_name_casefold]
        CR[CardRepository<br/>+ update, delete, list_all_full]
        ER[ExpenseRepository<br/>+ count_by_payment_method]
        ERR[errors.py<br/>excecoes de dominio]
    end
    DB[(SQLite)]

    MW -->|cards_dialog_factory| CD
    CD -->|abre| CF
    CD --> VM
    CF --> VM
    VM --> VAL
    VM --> DTO
    VM --> UOW
    UOW --> PMR
    UOW --> CR
    UOW --> ER
    PMR --> ERR
    CR --> ERR
    PMR --> DB
    CR --> DB
    ER --> DB
```

### Fluxo: criar

```mermaid
sequenceDiagram
    participant U as Usuario
    participant CF as CardFormDialog
    participant VM as CardManagementViewModel
    participant UW as unit_of_work
    participant PM as PaymentMethodRepository
    participant CR as CardRepository

    U->>CF: confirma OK
    CF->>VM: create(CardFormValues)
    VM->>VM: validate_card_form
    alt campos invalidos
        VM-->>CF: CardOperationResult(ok=False, field_errors)
        CF-->>U: mostra erros, mantem valores
    else validos
        VM->>UW: abre transacao
        UW->>PM: find_id_by_name_casefold(apelido)
        alt ja existe
            PM-->>VM: id existente
            VM-->>CF: ok=False, erro de duplicidade
        else livre
            VM->>PM: add(apelido, card)
            VM->>CR: add(Card)
            UW-->>VM: commit
            VM-->>CF: ok=True, card_id
            CF->>CF: accept()
        end
    end
    Note over VM,UW: qualquer excecao: rollback, ok=False, mensagem generica
```

### Fluxo: editar

```mermaid
sequenceDiagram
    participant CD as CardsDialog
    participant CF as CardFormDialog
    participant VM as CardManagementViewModel
    participant PM as PaymentMethodRepository
    participant CR as CardRepository

    CD->>CF: abre preenchido com a linha selecionada
    CF->>VM: update(card_id, CardFormValues)
    VM->>VM: validate_card_form
    VM->>CR: get(card_id)
    alt nao existe
        VM-->>CF: ok=False, mensagem com o id
    else existe
        VM->>PM: find_id_by_name_casefold(apelido)
        Note right of VM: id igual ao do proprio cartao nao conta como duplicidade
        opt apelido mudou
            VM->>PM: update_name(payment_method_id, apelido)
        end
        VM->>CR: update(Card)
        VM-->>CF: ok=True
    end
    CF->>CD: accept
    CD->>VM: list_cards recarrega
```

### Fluxo: excluir

```mermaid
sequenceDiagram
    participant U as Usuario
    participant CD as CardsDialog
    participant VM as CardManagementViewModel
    participant ER as ExpenseRepository
    participant CR as CardRepository
    participant PM as PaymentMethodRepository

    U->>CD: Excluir com linha selecionada
    CD->>U: QMessageBox Confirmar/Cancelar
    alt Cancelar ou fechar
        CD-->>U: nada muda, selecao mantida
    else Confirmar
        CD->>VM: delete(card_id)
        VM->>CR: get(card_id)
        alt nao existe
            VM-->>CD: ok=False, mensagem com o id
        else existe
            VM->>ER: count_by_payment_method(pm_id)
            alt n maior que 0
                VM-->>CD: ok=False, apelido e quantidade
            else n igual a 0
                VM->>CR: delete(card_id)
                VM->>PM: delete(pm_id)
                VM-->>CD: ok=True
                CD->>VM: list_cards recarrega, limpa selecao
            end
        end
    end
```

### Arquivos novos e alterados

| Arquivo | Tipo | Conteúdo |
|---|---|---|
| `packages/db/src/db/repositories/errors.py` | novo | exceções de domínio dos repositories |
| `packages/db/src/db/repositories/payment_method.py` | alterado | `update_name`, `delete`, `find_id_by_name_casefold` |
| `packages/db/src/db/repositories/card.py` | alterado | `update`, `delete`, `list_all_full`, constantes de dia |
| `packages/db/src/db/repositories/expense.py` | alterado | `count_by_payment_method` |
| `packages/db/src/db/repositories/__init__.py` | alterado | exporta as exceções e constantes |
| `packages/ui/src/ui/dto.py` | alterado | DTOs de cartão |
| `packages/ui/src/ui/viewmodels/card_validation.py` | novo | validação pura |
| `packages/ui/src/ui/viewmodels/card_management.py` | novo | `CardManagementViewModel` |
| `packages/ui/src/ui/windows/_card_style.py` | novo | `apply_minimum_font` (12pt) |
| `packages/ui/src/ui/windows/card_form_dialog.py` | novo | `CardFormDialog` |
| `packages/ui/src/ui/windows/cards_dialog.py` | novo | `CardsDialog` |
| `packages/ui/src/ui/windows/main_window.py` | alterado | botão, barra horizontal, `cards_dialog_factory` |
| `.kiro/steering/tdd-workflow.md` | alterado | somente adições (Req 11) |

## Components and Interfaces

### 1. Exceções de domínio — `db/repositories/errors.py`

As mensagens dos repositories são técnicas, em inglês (padrão dos repositories existentes) e sempre contêm o valor ofensivo e o formato esperado. O viewmodel traduz para pt-BR.

```python
"""Domain errors raised by repositories so callers never import sqlalchemy."""


class RecordNotFoundError(LookupError):
    """No row exists for the identifier.

    Example:
        >>> RecordNotFoundError("card", 42)
        RecordNotFoundError("card id 42 not found")
    """

    def __init__(self, entity: str, identifier: int) -> None:
        super().__init__(f"{entity} id {identifier!r} not found")
        self.entity: str = entity
        self.identifier: int = identifier


class InvalidRecordValueError(ValueError):
    """A value violates a repository-level contract (length or day range)."""

    def __init__(self, field: str, value: object, expected: str) -> None:
        super().__init__(f"invalid {field}: {value!r}; expected {expected}")
        self.field: str = field
        self.value: object = value
        self.expected: str = expected


class DuplicatePaymentMethodNameError(ValueError):
    """A payment method with the same name already exists (UNIQUE backstop)."""

    def __init__(self, name: str) -> None:
        super().__init__(f"payment method name {name!r} already exists")
        self.name: str = name


class PaymentMethodInUseError(RuntimeError):
    """The payment method is referenced by expenses and cannot be deleted."""

    def __init__(self, payment_method_id: int) -> None:
        super().__init__(
            f"payment method id {payment_method_id!r} is referenced by expenses"
        )
        self.payment_method_id: int = payment_method_id
```

### 2. `PaymentMethodRepository` (adições)

`add` e `list_all` ficam intactos (Req 6.13).

```python
PAYMENT_METHOD_NAME_MAX_LENGTH: int = 100

class PaymentMethodRepository:
    def update_name(self, payment_method_id: int, name: str) -> None:
        """Rename a payment method.

        Raises:
            InvalidRecordValueError: name empty, whitespace-only or > 100 chars.
            RecordNotFoundError: no payment method with that id.
            DuplicatePaymentMethodNameError: UNIQUE violated on flush.
        Example:
            >>> PaymentMethodRepository(session).update_name(1, "Nubank Roxo")
        """

    def delete(self, payment_method_id: int) -> None:
        """Delete a payment method.

        Raises:
            RecordNotFoundError: no payment method with that id.
            PaymentMethodInUseError: FK from expense/card blocks the delete.
        """

    def find_id_by_name_casefold(self, name: str) -> int | None:
        """Return the id whose name equals ``name`` ignoring case, else None.

        Compares ``str.casefold()`` of the stripped values in Python, so
        non-ASCII letters match (SQLite ``lower()`` is ASCII-only).
        Example:
            >>> repo.add("Nubank", "card"); repo.find_id_by_name_casefold(" NUBANK ")
            1
        """
```

Detalhes de implementação:

- Ordem de validação em `update_name`: valor (vazio, só espaços, > 100) → existência → flush. Assim o valor anterior é preservado em qualquer falha (Req 6.3).
- `update_name` e `delete` fazem `flush()` dentro de `try/except IntegrityError` (este é o único lugar onde `sqlalchemy.exc` é importado, na camada `db`) e convertem para `DuplicatePaymentMethodNameError` e `PaymentMethodInUseError`, respectivamente. Após capturar, a sessão permanece utilizável apenas para rollback; o `unit_of_work` cuida disso.
- `find_id_by_name_casefold` lê `list_all()`. A tabela tem poucas dezenas de linhas, então o custo é irrelevante e o comportamento Unicode fica correto.

### 3. `CardRepository` (adições)

`add`, `get`, `list_all` e `get_by_payment_method` ficam intactos (Req 6.13).

```python
CARD_DAY_MIN: int = 1
CARD_DAY_MAX: int = 31

class CardRepository:
    def update(self, card: Card) -> Card:
        """Update nickname, bank, closing_day and due_day of the card with card.id.

        ``payment_method_id`` and ``id`` are never changed.
        Raises:
            RecordNotFoundError: card.id is None or does not exist.
            InvalidRecordValueError: closing_day/due_day outside 1..31.
        Example:
            >>> repo.update(Card(id=1, payment_method_id=1, nickname="Roxo",
            ...                  bank="Nubank", closing_day=3, due_day=10))
        """

    def delete(self, card_id: int) -> None:
        """Delete the card row only (the payment method is the caller's job).

        Raises:
            RecordNotFoundError: no card with that id.
        """

    def list_all_full(self) -> list[Card]:
        """Return every card as a domain Card ordered by id; ``[]`` when empty."""
```

`update` valida os dias antes de tocar o banco (Req 6.8) e usa `session.get(CardModel, card.id)`; se `None`, levanta `RecordNotFoundError("card", card.id)`. Os mappers existentes (`model_to_card`) são reutilizados em `list_all_full`; `card_to_model` continua só para `add`.

### 4. `ExpenseRepository` (adição)

```python
def count_by_payment_method(self, payment_method_id: int) -> int:
    """Count expenses paid with the given payment method (0 when none).

    Example:
        >>> ExpenseRepository(session).count_by_payment_method(1)
        3
    """
```

Implementação: `self._session.query(ExpenseModel).filter(ExpenseModel.payment_method_id == payment_method_id).count()`. Fica no repository, onde `.query(` é permitido.

### 5. Validação pura — `ui/viewmodels/card_validation.py`

```python
NICKNAME_MAX_LENGTH: int = 50
BANK_MAX_LENGTH: int = 50

@dataclass(frozen=True)
class ValidatedCard:
    nickname: str      # já sem espaços nas extremidades
    bank: str          # idem
    closing_day: int
    due_day: int

def parse_day(raw: str) -> int | None:
    """Return the int when ``raw`` (stripped) is ASCII digits in 1..31, else None.

    Rejects '', '3.5', 'abc', '-1', '+5', '1_0' and non-ASCII digits.
    Example:
        >>> parse_day(" 31 ")
        31
        >>> parse_day("32") is None
        True
    """

def validate_text_field(label: str, field: str, raw: str, max_length: int) -> CardFieldError | None: ...

def validate_card_form(
    form: CardFormValues,
) -> tuple[ValidatedCard | None, tuple[CardFieldError, ...]]:
    """Validate all four fields; return (card, ()) or (None, errors).

    One error per invalid field, in form order (nickname, bank, closing_day,
    due_day). Never raises for bad user input.
    Example:
        >>> validate_card_form(CardFormValues(" Nubank ", "Nu", "3", "10"))[0].nickname
        'Nubank'
    """
```

`parse_day` usa `re.fullmatch(r"[0-9]{1,9}", text)` depois de `strip()` e só então `int(...)`, evitando `int()` aceitar `_`, `+` ou dígitos Unicode. Zeros à esquerda ("07") são aceitos e viram `7`. O limite de 9 dígitos evita números gigantes; qualquer valor > 31 é rejeitado do mesmo jeito.

### 6. `CardManagementViewModel` — `ui/viewmodels/card_management.py`

```python
class CardLoadError(Exception):
    """Raised by list_cards when reading cards fails; message is pt-BR."""

class CardManagementViewModel:
    def __init__(self, session_factory: sessionmaker[Session]) -> None: ...

    def list_cards(self) -> list[CardRow]:
        """All cards ordered by nickname (casefold, then id); [] when none.

        Raises:
            CardLoadError: "Não foi possível carregar os cartões."
        Example:
            >>> CardManagementViewModel(sf).list_cards()
            [CardRow(id=1, payment_method_id=1, nickname='Nubank', ...)]
        """

    def create(self, form: CardFormValues) -> CardOperationResult: ...
    def update(self, card_id: int, form: CardFormValues) -> CardOperationResult: ...
    def delete(self, card_id: int) -> CardOperationResult: ...
```

Estrutura interna (funções curtas, 4–20 linhas):

```python
def _execute(
    self,
    operation: Callable[[Session], int | None],
    failure_message: str,
) -> CardOperationResult:
    """Run ``operation`` in a unit of work and map every outcome to a result.

    DuplicatePaymentMethodNameError -> field error on 'nickname'
    RecordNotFoundError             -> message with the received id
    CardHasExpensesError            -> blocked-delete message
    PaymentMethodInUseError         -> blocked-delete message (FK backstop)
    Exception                       -> failure_message + JSON log (rollback done)
    """

def _create_in(self, session: Session, card: ValidatedCard) -> int: ...
def _update_in(self, session: Session, card_id: int, card: ValidatedCard) -> int: ...
def _delete_in(self, session: Session, card_id: int) -> None: ...
def _ensure_nickname_free(methods: PaymentMethodRepository, nickname: str, own_id: int | None) -> None: ...
```

Comportamentos fixos:

- `create`: valida; se houver erros, retorna sem abrir transação (banco intacto, Req 2.7). Em `_create_in`: `_ensure_nickname_free` → `methods.add(nickname, "card")` → `cards.add(Card(...))`.
- `update`: valida; `_update_in` busca o cartão (`cards.get`) → `RecordNotFoundError` se `None`; `_ensure_nickname_free(..., own_id=current.payment_method_id)`; chama `methods.update_name` **somente se** `nickname != current.nickname` (Req 4.5); `cards.update(...)`. Uma mudança só de caixa ("nubank" → "Nubank") não conta como duplicidade e atualiza o nome.
- `delete`: `_delete_in` busca o cartão → `RecordNotFoundError`; `count = ExpenseRepository(session).count_by_payment_method(pm_id)`; se `count > 0`, levanta `CardHasExpensesError(nickname, count)` (classe interna do módulo, sem relação com banco); senão `cards.delete(card_id)` e depois `methods.delete(pm_id)`.
- `list_cards`: usa `unit_of_work` mesmo para leitura (commit vazio é inofensivo) e converte `Card` em `CardRow`. Qualquer `Exception` vira `CardLoadError`.
- Logs: `logger.error(json.dumps({"event": "card_operation_failed", "operation": ..., "error": type(exc).__name__}))`. Sem dados sensíveis.

### 7. `CardFormDialog` — `ui/windows/card_form_dialog.py`

```python
class CardFormDialog(QDialog):
    def __init__(
        self,
        viewmodel: CardManagementViewModel,
        card: CardRow | None = None,   # None = criação; CardRow = edição
        parent: QWidget | None = None,
    ) -> None: ...

    nickname_edit: QLineEdit
    bank_edit: QLineEdit
    closing_day_edit: QLineEdit
    due_day_edit: QLineEdit
    error_label: QLabel
    button_box: QDialogButtonBox

    def on_accept(self) -> None:
        """Delegate to the viewmodel; accept on ok, else show errors and stay open."""
```

- `QFormLayout` com os rótulos exatos "Apelido", "Banco", "Dia de fechamento", "Dia de vencimento", nessa ordem (Req 9.2).
- Os quatro campos são `QLineEdit` (os dias também, para que o texto inválido chegue ao viewmodel e seja validado lá; um `QSpinBox` esconderia vazio, decimal e não numérico, e colocaria regra de negócio na view, contra o Req 9.4).
- Título: "Novo cartão" / "Editar cartão". Botões "OK" e "Cancelar" (via `button_box.button(...).setText`).
- `on_accept` monta `CardFormValues` dos textos crus, chama `create` ou `update(card.id, ...)` e, se `ok`, chama `accept()`. Caso contrário, `error_label.setText("\n".join(mensagens))` e mantém os valores (nenhum campo é limpo).
- Nenhuma regra de validação vive aqui.

### 8. `CardsDialog` — `ui/windows/cards_dialog.py`

```python
class CardsDialog(QDialog):
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        parent: QWidget | None = None,
    ) -> None: ...

    table: QTableWidget          # colunas: Apelido, Banco, Fechamento, Vencimento
    new_button: QPushButton      # "Novo cartão"
    edit_button: QPushButton     # "Editar"
    delete_button: QPushButton   # "Excluir"
    close_button: QPushButton    # "Fechar"
    status_label: QLabel         # erros de carga/exclusão

    def reload(self) -> None: ...
    def selected_card(self) -> CardRow | None: ...
```

**Seleção e estado dos botões.** A tabela usa `SelectRows`, `SingleSelection` e `NoEditTriggers`. O diálogo guarda `self._rows: list[CardRow]` (mesma ordem da tabela). `selected_card()` lê `table.selectionModel().selectedRows()`; sem linha selecionada retorna `None`, senão `self._rows[row]`. O método `_update_action_buttons()` habilita Editar/Excluir se e somente se `selected_card() is not None`. Ele é ligado a `itemSelectionChanged` e chamado ao final de `reload()`. Como `reload()` refaz as linhas e zera a seleção, após uma exclusão os botões ficam desabilitados e a seleção limpa (Req 5.4, 5.8). "Novo cartão" nunca é desabilitado (Req 1.2, 1.5).

**Recarga.** `reload()` chama `viewmodel.list_cards()`. Em `CardLoadError`, mostra a mensagem em `status_label`, **não toca na tabela** e deixa "Novo cartão" habilitado (Req 1.5). Em sucesso, limpa `status_label`, preenche a tabela e atualiza os botões.

**Excluir.** `_on_delete()`: obtém a linha selecionada → `_confirm_delete(nickname) -> bool` (cria `QMessageBox` com texto "Excluir o cartão '<apelido>'?", botões "Confirmar" (AcceptRole) e "Cancelar" (RejectRole), padrão Cancelar; fechar a janela conta como recusa). Se recusado, retorna sem chamar o viewmodel e sem mexer na seleção (Req 5.2). Se confirmado, `viewmodel.delete(id)`; em `ok` chama `reload()`; senão mostra `result.message` em `status_label`.

**Novo/Editar.** `_open_form(card: CardRow | None)` cria `CardFormDialog(self._viewmodel, card, parent=self)`, executa e, se `Accepted`, chama `reload()`.

### 9. Estilo — `ui/windows/_card_style.py`

```python
MINIMUM_FONT_POINT_SIZE: int = 12

def apply_minimum_font(dialog: QDialog) -> None:
    """Set a font of at least 12pt on the dialog; children inherit it.

    Example:
        >>> apply_minimum_font(dialog)  # dialog.font().pointSize() >= 12
    """
```

Aplicada no fim da construção de `CardFormDialog` e `CardsDialog`. O `QMessageBox` de confirmação é criado com o diálogo como parent e recebe a mesma fonte explicitamente (`setFont(self.font())`).

### 10. `MainWindow` (alterações)

```python
class _CardsDialogFactory(Protocol):
    def __call__(self) -> _Dialog: ...

class MainWindow(QMainWindow):
    def __init__(
        self,
        session_factory: sessionmaker[Session] | None = None,
        dialog_factory: _DialogFactory | None = None,
        cards_dialog_factory: _CardsDialogFactory | None = None,
    ) -> None: ...

    cards_button: QPushButton            # "Cartões"

    def _default_cards_dialog_factory(self) -> _Dialog:
        return CardsDialog(self._session_factory, parent=self)

    def _open_cards_dialog(self) -> None: ...
    def _build_button_bar(self) -> QHBoxLayout: ...
```

- O novo parâmetro vem **depois** de `dialog_factory`, com default `None`, então chamadas existentes continuam válidas (Req 7.7).
- `_build_button_bar()` devolve um `QHBoxLayout` com `launch_button`, `cards_button` (imediatamente à direita) e `addStretch()`. `_build_layout()` troca `layout.addWidget(self.launch_button)` por `layout.addLayout(self._build_button_bar())`.
- `_open_cards_dialog`:

```python
def _open_cards_dialog(self) -> None:
    """Run the cards dialog modally, then reload the selected period.

    Reloads after the dialog closes whether accepted or rejected, because
    renamed cards change the payment-method labels in the table (Req 7.5).
    If the factory or ``exec`` raises, the window stays usable, the table is
    untouched and a non-modal status-bar notice is shown (Req 7.6).
    """
    try:
        self._cards_dialog_factory().exec()
    except Exception as exc:
        self._report_cards_dialog_failure(exc)
        return
    self._reload(self.selector.selected_year(), self.selector.selected_month())
```

- `_report_cards_dialog_failure` grava um log JSON (`event: "cards_dialog_failed"`, `error: type(exc).__name__`) e chama `self.statusBar().showMessage("Não foi possível abrir o cadastro de cartões.", 5000)`. É não-modal para não travar o loop de eventos.
- O código do botão "Lançar gasto" e o `_default_dialog_factory` não mudam; `_open_expense_dialog` só passa a ficar ao lado do novo botão.
- Contagem de linhas: `main_window.py` tem ~190 linhas; fica bem abaixo de 500.

## Data Models

### DTOs (em `ui/dto.py`, sem Qt e sem SQLAlchemy)

```python
@dataclass(frozen=True)
class CardRow:
    """A card as listed in CardsDialog (read side)."""
    id: int
    payment_method_id: int
    nickname: str
    bank: str
    closing_day: int
    due_day: int


@dataclass(frozen=True)
class CardFormValues:
    """Raw text typed in CardFormDialog. All four fields arrive as str."""
    nickname: str
    bank: str
    closing_day: str
    due_day: str


CardFieldName = Literal["nickname", "bank", "closing_day", "due_day"]


@dataclass(frozen=True)
class CardFieldError:
    """A validation failure attached to one field."""
    field: CardFieldName
    message: str          # pt-BR; contains the received value and expected format


@dataclass(frozen=True)
class CardOperationResult:
    """Outcome of create/update/delete.

    ok=True  -> card_id set for create/update, None for delete.
    ok=False -> field_errors (validation, duplicate) and/or message (others).
    """
    ok: bool
    card_id: int | None = None
    field_errors: tuple[CardFieldError, ...] = ()
    message: str | None = None

    @property
    def messages(self) -> list[str]:
        """Every user-facing message, field errors first, for error_label."""
```

`CardOperationResult` é imutável e `messages` devolve as mensagens de `field_errors` seguidas de `message` (quando presente). Isso dá à view uma única chamada para preencher o `error_label`.

### Relação com o domínio e o banco

```mermaid
erDiagram
    payment_method ||--o| card : "1:1 (card.payment_method_id UNIQUE)"
    payment_method ||--o{ expense : "FK obrigatoria"
    payment_method {
        int id PK
        string name UK
        string type "cash pix boleto card"
    }
    card {
        int id PK
        int payment_method_id FK
        string nickname
        string bank
        int closing_day
        int due_day
    }
```

- `core.domain.Card` não muda; `CardRow` é a projeção de leitura para a UI.
- `Card.nickname` e `payment_method.name` precisam ficar iguais. Quem garante isso é o viewmodel, escrevendo ambos na mesma transação.

### Limites e tamanhos

| Constante | Valor | Módulo | Usada por |
|---|---|---|---|
| `NICKNAME_MAX_LENGTH` | 50 | `ui.viewmodels.card_validation` | Req 2.1 |
| `BANK_MAX_LENGTH` | 50 | `ui.viewmodels.card_validation` | Req 2.2 |
| `PAYMENT_METHOD_NAME_MAX_LENGTH` | 100 | `db.repositories.payment_method` | Req 6.1, 6.3 |
| `CARD_DAY_MIN` / `CARD_DAY_MAX` | 1 / 31 | `db.repositories.card` | Req 2.3–2.6, 6.8 |

O apelido (≤ 50) sempre cabe no limite de 100 do nome da forma de pagamento.

### Exceções por camada

| Exceção | Definida em | Levantada por | Tratada por |
|---|---|---|---|
| `RecordNotFoundError` | `db.repositories.errors` | `CardRepository.update/delete`, `PaymentMethodRepository.update_name/delete`, viewmodel (via `cards.get` → None) | `CardManagementViewModel._execute` |
| `InvalidRecordValueError` | `db.repositories.errors` | repos (nome, dias) | `_execute` (não deveria ocorrer: a validação do viewmodel vem antes) cai no ramo `Exception` |
| `DuplicatePaymentMethodNameError` | `db.repositories.errors` | `update_name` (backstop) e `_ensure_nickname_free` | `_execute` → erro no campo `nickname` |
| `PaymentMethodInUseError` | `db.repositories.errors` | `PaymentMethodRepository.delete` (backstop de FK) | `_execute` → mensagem de exclusão bloqueada |
| `CardHasExpensesError` | `ui.viewmodels.card_management` (privada) | `_delete_in` | `_execute` |
| `CardLoadError` | `ui.viewmodels.card_management` | `list_cards` | `CardsDialog.reload` |

## Correctness Properties

*Uma propriedade é uma característica ou comportamento que deve valer em todas as execuções válidas de um sistema; é uma afirmação formal sobre o que o sistema deve fazer. As propriedades fazem a ponte entre as especificações legíveis por humanos e as garantias de correção verificáveis por máquina.*

### Reflexão sobre redundância

Da análise de prework saíram 14 propriedades, depois de consolidar critérios redundantes:

- 1.1, 1.3 e 6.11 viram a Propriedade 2 (listagem completa e ordenada).
- 2.1 e 2.2 viram a Propriedade 5 (mesmo texto, mesmo limite, dois campos).
- 2.7, 2.10, 3.6 e 4.7 viram a Propriedade 6 (cada campo inválido gera um erro e o banco não muda).
- 3.3 e 4.4 viram a Propriedade 9 (duplicidade em criação e em edição).
- 4.2, 4.3, 4.5, 4.9, 6.1, 6.6, 8.5 e 8.7 viram a Propriedade 10 (edição). A edição que mantém o apelido (4.5) entra no gerador dessa propriedade.
- 5.3, 6.4, 6.9 e 8.6 viram a Propriedade 11 (exclusão sem gastos).
- 4.6, 5.7, 6.2, 6.5, 6.7 e 6.10 viram a Propriedade 13 (identificadores inexistentes).
- 3.6 e 4.7 já estavam implicados pelas Propriedades 5, 3 e 6, então não geram propriedade própria.
- 2.5 e 2.6 (bordas 0, 1, 31, 32) são cobertos pelas Propriedades 3 e 4; o gerador inclui esses valores explicitamente.

Critérios classificados como exemplo (UI, rollback induzido, MainWindow) estão na Testing Strategy, não aqui.

### Property 1: Round-trip do CardRepository

*Para todo* Cartão válido (apelido e banco não vazios, `closing_day` e `due_day` em 1–31) e *toda* forma de pagamento existente, `get(add(card).id)` retorna um Cartão com `nickname`, `bank`, `closing_day`, `due_day` e `payment_method_id` iguais aos do original.

**Validates: Requirements 3.5, 6.12**

### Property 2: Listagem completa e ordenada

*Para todo* conjunto de Cartões persistidos, `CardManagementViewModel.list_cards()` retorna exatamente um `CardRow` por Cartão, com todos os seis campos corretos, ordenado por `nickname.casefold()` crescente (desempate por `id`), e `CardRepository.list_all_full()` retorna os mesmos Cartões como `core.domain.Card`. Para o conjunto vazio, ambos retornam `[]`.

**Validates: Requirements 1.1, 1.3, 6.11**

### Property 3: Análise do dia de fechamento e de vencimento

*Para toda* string `raw`, `parse_day(raw)` retorna um inteiro se e somente se `raw.strip()` é composto só por dígitos ASCII e seu valor está entre 1 e 31 (inclusive); caso contrário retorna `None`. Em particular, 0 e 32 são rejeitados, 1 e 31 aceitos, e vazio, decimal, sinal e texto não numérico são rejeitados. A mesma regra vale para `closing_day` e `due_day`.

**Validates: Requirements 2.3, 2.4, 2.5, 2.6**

### Property 4: Repositório rejeita dia fora do intervalo

*Para todo* Cartão persistido e *todo* inteiro `d` fora de 1–31, `CardRepository.update` com `closing_day = d` (ou `due_day = d`) levanta `InvalidRecordValueError`, e a leitura posterior do Cartão devolve os valores anteriores.

**Validates: Requirements 6.8**

### Property 5: Validação de texto (apelido e banco)

*Para toda* string `raw` usada como apelido ou banco, `validate_card_form` aceita o campo se e somente se `1 <= len(raw.strip()) <= 50`; quando rejeita, o erro correspondente é um `CardFieldError` cujo `message` contém o valor recebido e o texto "texto não vazio de 1 a 50 caracteres".

**Validates: Requirements 2.1, 2.2**

### Property 6: Um erro por campo inválido e banco intacto

*Para todo* `CardFormValues` com pelo menos um campo inválido, `create` e `update` retornam `ok=False` com exatamente um `CardFieldError` por campo inválido (nem mais, nem menos, na ordem apelido, banco, fechamento, vencimento), e o conjunto de linhas de `payment_method`, `card` e `expense` é idêntico antes e depois da chamada.

**Validates: Requirements 2.7, 2.10, 3.6, 4.7**

### Property 7: Trim na gravação

*Para todo* `CardFormValues` válido cujo apelido e banco tenham espaços nas extremidades, `create` persiste `nickname` e `bank` iguais aos valores com `strip()` aplicado, e `payment_method.name` igual ao apelido sem espaços.

**Validates: Requirements 2.9, 3.1**

### Property 8: Criação grava forma de pagamento e cartão consistentes

*Para todo* `CardFormValues` válido e banco sem colisão de nome, `create` retorna `ok=True` com `card_id`, e depois existe exatamente uma `payment_method` com `type == 'card'` e `name == apelido`, exatamente um `card` cujo `payment_method_id` é o dessa forma de pagamento, e `ReferenceDataViewModel.payment_methods()` lista esse apelido exatamente uma vez e `cards()` traz o `due_day` informado.

**Validates: Requirements 3.1, 8.1**

### Property 9: Duplicidade de apelido sem distinção de caixa

*Para todo* apelido já existente em `payment_method` e *toda* variação desse apelido por troca de maiúsculas/minúsculas (`casefold`) e espaços nas extremidades, `create` (e `update` de outro cartão) retorna `ok=False` com a mensagem "Já existe uma forma de pagamento com o apelido '<valor>'." e o conjunto de linhas do banco permanece idêntico.

**Validates: Requirements 3.3, 4.4**

### Property 10: Edição atualiza o cartão e a forma de pagamento sem tocar nos gastos

*Para todo* Cartão existente, *toda* edição válida (inclusive a que mantém o mesmo apelido) e *todo* conjunto de gastos vinculados, `update` retorna `ok=True` e depois: `nickname`, `bank`, `closing_day` e `due_day` do Cartão são os novos valores; `payment_method.name` é igual ao novo apelido; `id` e `payment_method_id` não mudam; os demais Cartões não mudam; a quantidade, os valores e o `payment_method_id` dos gastos vinculados são idênticos aos de antes; e `ReferenceDataViewModel` lista o novo apelido, omite o antigo e traz o novo `due_day`. Quando o apelido não muda, `payment_method.name` permanece byte a byte igual.

**Validates: Requirements 4.2, 4.3, 4.5, 4.9, 6.1, 6.6, 8.5, 8.7**

### Property 11: Exclusão de cartão sem gastos

*Para todo* conjunto de Cartões e *todo* Cartão desse conjunto sem gastos vinculados, `delete` retorna `ok=True`, `CardRepository.get` deixa de retorná-lo, sua `payment_method` deixa de aparecer em `list_all` e no combo de referências, e todos os demais Cartões e formas de pagamento permanecem iguais.

**Validates: Requirements 5.3, 6.4, 6.9, 8.6**

### Property 12: Exclusão bloqueada por gastos vinculados

*Para todo* Cartão com `n >= 1` gastos vinculados, `delete` retorna `ok=False` com mensagem que contém o apelido e `n`, e o conjunto de linhas de `payment_method`, `card` e `expense` permanece idêntico.

**Validates: Requirements 5.6**

### Property 13: Identificadores inexistentes

*Para todo* inteiro `missing_id` que não corresponde a nenhum registro, `CardManagementViewModel.update` e `delete` retornam `ok=False` com mensagem contendo `missing_id`, e `CardRepository.update/delete` e `PaymentMethodRepository.update_name/delete` levantam `RecordNotFoundError` cujo texto contém `missing_id`; em todos os casos o banco permanece idêntico.

**Validates: Requirements 4.6, 5.7, 6.2, 6.5, 6.7, 6.10**

### Property 14: Nome inválido no PaymentMethodRepository

*Para toda* string `name` vazia, composta só por espaços ou com mais de 100 caracteres, `PaymentMethodRepository.update_name` levanta `InvalidRecordValueError` (mensagem com o valor recebido e o formato esperado), e o `name` anterior permanece. *Para todo* `name` com 1 a 100 caracteres não brancos e sem colisão, a chamada altera apenas o `name` daquela forma de pagamento.

**Validates: Requirements 6.1, 6.3**

## Error Handling

### Mensagens ao usuário (pt-BR)

`<valor>` é o texto recebido, entre aspas simples. As mensagens de campo vão em `CardFieldError.message`; as demais em `CardOperationResult.message`.

| Situação | Mensagem exata | Requisitos |
|---|---|---|
| Apelido fora de 1–50 | `Apelido inválido: '<valor>'. Formato esperado: texto não vazio de 1 a 50 caracteres.` | 2.1 |
| Banco fora de 1–50 | `Banco inválido: '<valor>'. Formato esperado: texto não vazio de 1 a 50 caracteres.` | 2.2 |
| Dia de fechamento inválido | `Dia de fechamento inválido: '<valor>'. Formato esperado: inteiro de 1 a 31.` | 2.3, 2.6 |
| Dia de vencimento inválido | `Dia de vencimento inválido: '<valor>'. Formato esperado: inteiro de 1 a 31.` | 2.4, 2.6 |
| Apelido duplicado (criar ou editar) | `Já existe uma forma de pagamento com o apelido '<valor>'.` | 3.3, 4.4 |
| Falha ao criar (rollback) | `Não foi possível salvar o cartão. Nada foi gravado; tente novamente.` | 3.2 |
| Falha ao editar (rollback) | `Não foi possível salvar a edição do cartão. Nenhuma alteração foi gravada; tente novamente.` | 4.8 |
| Falha ao excluir (rollback) | `Não foi possível excluir o cartão. Nada foi removido; tente novamente.` | 5.5 |
| Cartão inexistente (editar/excluir) | `Cartão não encontrado: id <id>.` | 4.6, 5.7 |
| Exclusão bloqueada, 1 gasto | `Não é possível excluir o cartão '<apelido>': há 1 gasto vinculado.` | 5.6 |
| Exclusão bloqueada, n gastos | `Não é possível excluir o cartão '<apelido>': há <n> gastos vinculados.` | 5.6 |
| Falha ao carregar a lista | `Não foi possível carregar os cartões.` | 1.5 |
| Confirmação de exclusão | `Excluir o cartão '<apelido>'?` com os botões `Confirmar` e `Cancelar` | 5.1 |
| Falha ao abrir o diálogo de cartões (status bar) | `Não foi possível abrir o cadastro de cartões.` | 7.6 |

O `<valor>` das mensagens de campo é o texto cru digitado pelo usuário (sem trim), para ele reconhecer o que digitou.

### Mapeamento de exceções no viewmodel

`_execute` é o único ponto que captura exceções. A ordem dos `except` importa (do mais específico ao mais geral):

1. `DuplicatePaymentMethodNameError` → `CardOperationResult(ok=False, field_errors=(CardFieldError("nickname", mensagem de duplicidade),))`.
2. `RecordNotFoundError` → `message = "Cartão não encontrado: id <id>."`.
3. `CardHasExpensesError` e `PaymentMethodInUseError` → mensagem de exclusão bloqueada. No segundo caso (FK como rede de segurança) a contagem é refeita com `count_by_payment_method` em uma nova leitura para informar `n`; se essa leitura falhar, usa-se a mensagem de falha ao excluir.
4. `Exception` → mensagem de falha da operação (tabela acima) e log JSON `{"event": "card_operation_failed", "operation": "<create|update|delete>", "error": "<NomeDaClasse>"}`.

Em todos os casos o `unit_of_work` já fez rollback antes de a exceção chegar a `_execute`, então o banco nunca fica com estado parcial (Req 3.2, 4.8, 5.5). Erros de validação são retornados antes de abrir qualquer transação.

### Falhas na view

- `CardFormDialog`: erros são exibidos em `error_label` (uma mensagem por linha), o diálogo continua aberto e nenhum campo é limpo (Req 2.8, 9.6).
- `CardsDialog`: erro de carga ou de exclusão aparece em `status_label`; a tabela é preservada quando a recarga falha (Req 1.5).
- `MainWindow`: ver `_open_cards_dialog` — exceção da factory ou do `exec` não fecha a janela, não recarrega a tabela e mostra aviso na status bar (Req 7.6).

## Testing Strategy

### Abordagem

Testes de exemplo e de propriedade se complementam. Propriedades cobrem validação, repositórios e viewmodel (lógica pura ou com banco real em memória de arquivo temporário). Exemplos cobrem UI (Qt offscreen), rollback induzido e a `MainWindow`.

- **Biblioteca de PBT:** Hypothesis (já usada em `tests/core/test_due_date.py`). Nada é implementado do zero.
- **Iterações:** cada propriedade roda com `@settings(max_examples=100)` no mínimo.
- **Rastreabilidade:** cada teste de propriedade tem um comentário no formato `# Feature: card-management, Property N: <texto da propriedade>`.
- **Uma propriedade, um teste:** cada propriedade da seção anterior é implementada por um único teste Hypothesis.
- **Banco real:** SQLite migrado, com as fixtures `qt_app` e `session_factory` já existentes em `tests/ui/conftest.py` (e o equivalente em `tests/db/conftest.py`). Nenhum mock de I/O.
- **Isolamento entre exemplos do Hypothesis:** a fixture `session_factory` é de escopo de função, então os testes usam `settings(suppress_health_check=[HealthCheck.function_scoped_fixture])` e um helper de teste `reset_card_tables(session_factory)` que apaga `expense`, `card` e `payment_method` no início de cada exemplo. É defeito de setup evitado de forma explícita, não enfraquecimento de asserção.
- **Estratégias:** texto com `st.text(alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"))` misturado com espaços; dias com `st.integers(-5, 40)` mais os valores 0, 1, 31, 32; apelidos com variação de caixa gerados por `swapcase`/`upper`/`lower` e espaços laterais.

### Fase RED e Fase GREEN (Req 10, 11)

A primeira task do plano futuro atualiza `.kiro/steering/tdd-workflow.md` **somente com adições** (Req 11), depois de ler o arquivo inteiro. Em seguida:

**Fase RED.** Toda a suíte da feature é escrita antes de qualquer arquivo de produção da feature. O checkpoint roda `uv run pytest` e confirma que:

- todos os testes novos falham por `ImportError` ou `AttributeError`;
- todos os testes existentes passam.

Para tornar o motivo da falha determinístico, **todo módulo de teste novo importa no topo ao menos um símbolo novo de produção** (por exemplo `from db.repositories import RecordNotFoundError`, `from ui.viewmodels.card_management import CardManagementViewModel`, `from ui.windows.main_window import _CardsDialogFactory`). Isso produz `ImportError` na coleta. Sem esse cuidado, `MainWindow(cards_dialog_factory=...)` falharia com `TypeError` (argumento desconhecido), que não é um motivo aceito pelo Req 10.12.

**Fase GREEN.** Implementa-se o código de produção até a suíte inteira passar. Testes existentes não são alterados; se um quebrar, corrige-se o código de produção (Req 10.15). No fim: `uv run pytest` com 0 falhas e 0 erros; depois, o versionamento (db 0.4.0→0.5.0, ui 0.6.0→0.7.0, desktop 0.2.0→0.3.0, core inalterado), `uv sync` e commit com `uv.lock` (Req 12).

Verificação do Req 8.9 no checkpoint final: `git diff --exit-code -- packages/ui/src/ui/windows/expense_dialog.py packages/ui/src/ui/windows/_expense_dialog_build.py packages/ui/src/ui/viewmodels/expense_form.py` deve sair com código 0. Não é um teste pytest, pois não verifica comportamento.

### Testes por camada

Todos os arquivos abaixo são **novos**; nenhum teste existente é editado.

| Camada | Arquivo | Tipo | Cobre |
|---|---|---|---|
| db | `tests/db/test_card_repository_write.py` | PBT + exemplo | P1, P4, P13 (parte repo); `update`, `delete`, `list_all_full`; 6.6–6.11 |
| db | `tests/db/test_payment_method_repository_write.py` | PBT + exemplo | P14, P13 (parte repo); `delete` com FK em uso levanta `PaymentMethodInUseError`; `find_id_by_name_casefold` com caixa e acentos; 6.1–6.5 |
| db | `tests/db/test_expense_count.py` | exemplo | `count_by_payment_method` com 0, 1 e vários gastos |
| ui | `tests/ui/test_card_validation.py` | PBT | P3, P5 e casos de borda 0/1/31/32, vazio, só espaços, 50/51 caracteres |
| ui | `tests/ui/test_card_management_vm.py` | PBT + exemplo | P2, P6, P7, P8, P9, P10, P11, P12, P13; rollback induzido (3.2, 4.8, 5.5); falha de leitura (1.5) |
| ui | `tests/ui/test_card_reference_integration.py` | exemplo | 8.1–8.8 com `ExpenseDialog` real: cartão aparece uma vez, seletor crédito/débito, preview usa `due_day`, sem cartões não há erro |
| ui | `tests/ui/test_card_form_dialog.py` | exemplo | rótulos e ordem (9.2), erros e valores preservados (2.8, 9.6), aceita no sucesso (3.4), preenchimento na edição (4.1), 12pt (9.3) |
| ui | `tests/ui/test_cards_dialog.py` | exemplo | linhas e ordem (1.1), vazio (1.2), recarga (1.4), botões sem seleção (5.8), confirmação e recusa (5.1, 5.2), limpeza após excluir (5.4), pt-BR (9.1) |
| ui | `tests/ui/test_main_window_cards.py` | exemplo | 7.1–7.7 com a única fake class (abaixo) |
| ui | `tests/ui/test_card_viewmodel_isolation.py` | exemplo (AST) | 9.5: os módulos de cartão em `ui/viewmodels/` não importam Qt, `db.models`, `sqlalchemy.exc` nem chamam `.query(`; só `sqlalchemy.orm.{Session,sessionmaker}` |

### Técnicas de teste sem mocks

- **Falha real no meio da transação (3.2, 4.8, 5.5, 1.5).** O teste executa DDL no banco de teste para criar um *trigger* que aborta a operação, por exemplo `CREATE TRIGGER fail_card_insert BEFORE INSERT ON card BEGIN SELECT RAISE(ABORT, 'boom'); END;`. Para a edição, `BEFORE UPDATE ON card`; para a exclusão da forma de pagamento, `BEFORE DELETE ON payment_method`; para a leitura, `BEFORE`-trigger não serve, então a falha de carga usa uma `session_factory` apontando para um banco sem migração (tabela `card` ausente). O banco continua real, e o teste confirma o rollback contando as linhas de `payment_method` e `card` antes e depois.
- **Diálogos modais.** `QMessageBox` de confirmação e `CardFormDialog` aberto a partir do `CardsDialog` são conduzidos com `QTimer.singleShot(0, ...)`, que localiza `QApplication.activeModalWidget()` e clica no botão "Confirmar", "Cancelar" ou "OK". São widgets reais, sem substituto.
- **Fake class única (Req 10.11).** `FakeCardsDialog` em `tests/ui/test_main_window_cards.py`, usada somente como retorno de `cards_dialog_factory`:

```python
class FakeCardsDialog:
    """Stand-in for CardsDialog injected through cards_dialog_factory."""

    def __init__(self, result: int = QDialog.DialogCode.Accepted,
                 error: Exception | None = None) -> None:
        self.exec_calls: int = 0
        self._result = result
        self._error = error

    def exec(self) -> int:
        self.exec_calls += 1
        if self._error is not None:
            raise self._error
        return self._result
```

  O caso "a factory lança exceção" usa uma função local (não uma classe). O caso "`exec` lança" usa `FakeCardsDialog(error=RuntimeError(...))`. A contagem de chamadas da factory é feita por uma lista local no teste. Para verificar recarga exatamente uma vez e período mantido, o teste semeia um gasto no período, abre o diálogo e compara o conteúdo da tabela depois (um gasto criado por `ExpenseRepository` entre abrir e fechar aparece uma única vez).
- **Fonte de 12pt (9.3).** `all(w.font().pointSizeF() >= 12 for w in [dialog, *dialog.findChildren(QWidget)])`.

### Testes de propriedade de repositório

Cada exemplo do Hypothesis semeia seu estado com os próprios repositories dentro de `unit_of_work`, executa a operação e compara *snapshots* (`list_all`, `list_all_full` e contagem de `expense`) antes e depois. Para P10 e P12 os gastos vinculados são criados com `ExpenseRepository.add` usando as mesmas pessoas e categorias de apoio dos testes existentes (`tests/ui/test_expense_dialog.py`).

### Por que existe Correctness Properties aqui

A feature tem lógica pura (validação, parsing), regras de invariância no banco (consistência entre `payment_method` e `card`, exclusão e edição) e um round-trip de persistência. Esses itens se beneficiam de geração de entradas. As partes de UI (diálogos, `MainWindow`), os rollbacks induzidos e a conformidade de estilo ficam em testes de exemplo, porque não há uma afirmação universal útil sobre elas.

### Resumo de riscos e pontos em aberto

- **Req 9.5**: a interpretação "direta" precisa ser confirmada (ver ponto de atenção no Overview). Se o requisito precisar valer literalmente, a única saída seria mover repositories e `unit_of_work` para trás de uma interface em `core`, o que muda a arquitetura e a versão do `core`; não recomendado.
- **Condução de diálogos modais com `QTimer`** pode ser sensível ao ambiente offscreen. Se ficar instável, a alternativa é extrair `_confirm_delete` e `_open_form` como métodos públicos substituíveis por injeção de parâmetro, mas isso introduziria um segundo substituto de teste, contra o Req 10.11. Por isso a primeira opção é a do `QTimer`.
- **Testes de rollback com trigger** dependem de DDL em SQLite; o trigger é removido ao final de cada teste (banco temporário descartável).
