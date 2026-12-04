# Design Document

## Overview

Esta feature estende a entidade Pessoa do aplicativo financeiro: tipo (Membro/Devedor), salário bruto, descontos, dizimista, ofertante, percentual de oferta e situação ativa/inativa. Dízimo, oferta e salário líquido são **calculados** (nunca gravados) com `Decimal` exato, sem arredondamento e sem float. O cadastro ganha um diálogo de lista (`PeopleDialog`) e um formulário (`PersonFormDialog`), acessíveis por um botão "Pessoas" na barra inferior, logo após "Cartões". Os combos de dono e devedor do lançamento de gastos passam a listar apenas Membros ativos e Devedores ativos, respectivamente.

Decisões de design:

- **Reuso do padrão Cartões.** Domínio, model, repositório, view model, validação, DTOs e diálogos seguem o mesmo layout de `card`. Isso minimiza risco e mantém a base consistente.
- **Compatibilidade do `PersonRepository`.** `add(name)`, `get`, `list_all` e `list_with_ids` mantêm assinatura e comportamento (muitos testes e o `ExpenseDialog` dependem deles). Novos métodos são aditivos.
- **Dinheiro em centavos inteiros no banco; `Decimal` apenas no cálculo.** Dízimo = bruto/10 e oferta = (bruto − dízimo) × pct/100 podem gerar frações de centavo. Elas são exibidas por `exact_centavos_to_reais_str` (2 a 8 casas) e nunca persistidas.
- **Sem exclusão.** Apenas `active` 0/1, preservando o histórico de gastos.
- **Pessoas inativas continuam resolvíveis.** O lookup de nomes da lista de parcelas usa a lista completa; só os combos usam listas filtradas.
- **Validação de dono/devedor no salvamento (Req 7.7)** no `ExpenseFormViewModel`, não apenas por filtro de combo.

Pesquisa: não foi necessária pesquisa externa. As decisões vêm da investigação do código existente (padrão Cartões, SQLite com `batch_alter_table`, `run_migrations` com backup do `.db`). Para propriedades usa-se Hypothesis, já disponível no projeto.

## Architecture

Camadas existentes do uv workspace: `core` (domínio e serviços puros), `db` (models, repositórios, migrations), `ui` (view models, DTOs, janelas) e `desktop` (composição, seed).

```mermaid
flowchart TD
    MW[MainWindow<br/>people_button] -->|people_dialog_factory| PD[PeopleDialog]
    PD --> PF[PersonFormDialog]
    PD --> PMVM[PersonManagementViewModel]
    PF --> PMVM
    PF --> PAY[core.services.person_pay]
    PF --> FMT[ui.formatting<br/>exact_centavos_to_reais_str]
    PD --> FMT
    PMVM --> PV[person_validation<br/>validate_person_form]
    PMVM --> UOW[UnitOfWork]
    PMVM --> PR[PersonRepository]
    PV --> PAY
    PR --> PM[db.models.Person]
    PR --> DOM[core.domain.Person]
    MW --> REF[ReferenceDataViewModel]
    REF --> PR
    ED[ExpenseDialog] --> REF
    ED --> EFVM[ExpenseFormViewModel]
    EFVM --> REF
    MIG[Migration 005] --> PM
```

Fluxo de cadastro: `PersonFormDialog` coleta `PersonFormValues` → `PersonManagementViewModel.create/update` → `validate_person_form` (usa `reais_str_to_centavos` e `person_pay`) → `PersonRepository.add_person/update_person` dentro de `UnitOfWork` → `PersonOperationResult`.

Fluxo de lançamento: `ReferenceDataViewModel` expõe `owners` (Membros ativos) e `debtors` (Devedores ativos) e `people_all` (lookup). `ExpenseFormViewModel` rejeita dono/devedor inativo ou de tipo errado.

## Components and Interfaces

### core/domain/person.py (Req 1.9)

```python
class PersonType(str, Enum):
    MEMBER = "member"
    DEBTOR = "debtor"

@dataclass(frozen=True)
class Person:
    """Pessoa cadastrada. Valores monetários em centavos inteiros.

    Exemplo: Person(id=1, name="Sueli", type=PersonType.MEMBER, gross_salary=500000,
                    salary_deductions=0, is_tither=True, is_offerer=False,
                    offering_percent=0, active=True)
    """
    id: int | None
    name: str
    type: PersonType
    gross_salary: int
    salary_deductions: int
    is_tither: bool
    is_offerer: bool
    offering_percent: int
    active: bool
```

### core/services/person_pay.py (Req 2)

```python
@dataclass(frozen=True)
class PersonPay:
    tithe: Decimal        # centavos, exato
    offering: Decimal     # centavos, exato
    net_salary: Decimal   # centavos, exato

class InvalidPayInputError(ValueError): ...  # mensagem: campo, valor recebido, esperado

def calculate_pay(gross_salary: int, salary_deductions: int, is_tither: bool,
                  is_offerer: bool, offering_percent: int) -> PersonPay:
    """Calcula dízimo, oferta e líquido sem arredondar.

    Exemplo: calculate_pay(500000, 50000, True, True, 10)
             -> PersonPay(Decimal("50000"), Decimal("45000"), Decimal("355000"))
    """
```

Regras: `tithe = Decimal(gross)/10` se dizimista, senão 0; `offering = (gross - tithe) * pct / 100` se ofertante, senão 0; `net = gross - tithe - offering - deductions`. Todas as operações usam `Decimal` (inteiros convertidos com `Decimal(int)`), nunca float. Entradas inválidas (bruto < 0, descontos < 0, pct fora de 0–100, tipos não inteiros/bool onde int é esperado) lançam `InvalidPayInputError` sem retornar valores. O contexto decimal local usa precisão alta (ex.: 50) para evitar arredondamento implícito; divisões por 10 e 100 de inteiros são exatas em decimal.

### db/models/person.py e PersonRepository (Req 1)

Colunas novas no model `Person`: `type` (String, CHECK in ('member','debtor'), default 'member'), `gross_salary` (Integer), `salary_deductions` (Integer), `is_tither` (Boolean/0-1), `is_offerer` (Boolean/0-1), `offering_percent` (Integer), `active` (Boolean/0-1, default 1).

Mappers em `_mappers.py`: `person_to_model(Person) -> PersonModel` e `model_to_person(PersonModel) -> Person`.

```python
class PersonRepository:
    # Mantidos sem alteração (Req 1.10)
    def add(self, name: str) -> int: ...
    def get(self, person_id: int) -> str | None: ...
    def list_all(self) -> list[str]: ...
    def list_with_ids(self) -> list[tuple[int, str]]: ...

    # Novos (aditivos)
    def add_person(self, person: Person) -> int: ...
    def update_person(self, person: Person) -> None: ...        # RecordNotFoundError
    def get_person(self, person_id: int) -> Person | None: ...
    def list_people(self) -> list[Person]: ...                  # todas, ordenadas por nome
    def list_active_by_type(self, type: PersonType) -> list[Person]: ...
    def set_active(self, person_id: int, active: bool) -> None: ...  # RecordNotFoundError
    def name_exists(self, name: str, exclude_id: int | None = None) -> bool: ...  # case-insensitive
```

`add(name)` cria Membro ativo com valores padrão. O repositório grava apenas bruto, descontos e percentual como inteiros, mais tipo e flags (Req 1.11); nenhum campo de dízimo/oferta/líquido existe no model. `type` inválido gera erro do CHECK (`IntegrityError`), traduzido para `InvalidRecordValueError` com valor e esperado.

### ui/formatting.py (Req 3)

```python
def exact_centavos_to_reais_str(value: Decimal) -> str:
    """Formata centavos (Decimal) em reais com 2 a 8 casas, sem arredondar.

    Exemplo: exact_centavos_to_reais_str(Decimal("12345.6")) -> "R$ 123,456"
    """
```

Algoritmo: valida `isinstance(value, Decimal)` e `value.is_finite()` (senão `ValueError` com o valor recebido); `reais = value / 100` (exato); formata em ponto fixo, remove zeros à direita até o mínimo de 2 casas, limita a 8 casas; agrupa milhar com ponto e usa vírgula decimal; sinal "-" logo após "R$ ". Funções existentes `centavos_to_reais_str` e `reais_str_to_centavos` ficam intocadas (Req 3.10).

Limite: valores com mais de 8 casas decimais em reais não ocorrem, pois o maior denominador do cálculo é 1000 em centavos (/10 e ×pct/100 → no máximo 3 casas em centavos → 5 em reais). Se ainda assim ocorrer, o formatador trunca a exibição em 8 casas (documentado no docstring).

### ui/dto.py (adições)

```python
@dataclass(frozen=True)
class PersonRow:
    id: int
    name: str
    type_label: str          # "Membro" | "Devedor"
    status_label: str        # "Ativa" | "Inativa"
    net_salary_text: str     # via exact_centavos_to_reais_str
    active: bool

@dataclass(frozen=True)
class PersonFormValues:
    name: str
    type: PersonType
    gross_salary_text: str
    salary_deductions_text: str
    is_tither: bool
    is_offerer: bool
    offering_percent_text: str

@dataclass(frozen=True)
class PersonFieldError:
    field: str
    message: str  # pt-BR: "recebido '<valor>'; esperado <formato>"

@dataclass(frozen=True)
class PersonOperationResult:
    ok: bool
    person_id: int | None
    errors: tuple[PersonFieldError, ...]
    message: str | None
```

### ui/viewmodels/person_validation.py (Req 4)

```python
def validate_person_form(
    values: PersonFormValues,
    existing_names: Collection[tuple[int, str]],
    editing_id: int | None,
) -> tuple[Person | None, list[PersonFieldError]]:
    """Valida o formulário e devolve a Person (id=editing_id) ou os erros.

    Exemplo: validate_person_form(values, [(1, "Ana")], None) -> (Person(...), [])
    """
```

Ordem de verificação: nome (vazio, >100, duplicado case-insensitive ignorando o próprio id), bruto/descontos via `reais_str_to_centavos` (propaga a mensagem do conversor), negativos, percentual 0–100 inteiro, descontos > bruto, líquido calculado < 0 (via `calculate_pay`). Funções pequenas por regra (`_check_name`, `_check_money`, `_check_percent`, `_check_net`). Devedor pode ser dizimista/ofertante e valores são gravados como informados (Req 4.10).

### ui/viewmodels/person_management.py (Req 4, 6)

```python
class PersonManagementViewModel:
    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None: ...
    def list_rows(self) -> list[PersonRow]: ...
    def get_form_values(self, person_id: int) -> PersonFormValues: ...
    def create(self, values: PersonFormValues) -> PersonOperationResult: ...
    def update(self, person_id: int, values: PersonFormValues) -> PersonOperationResult: ...
    def deactivate(self, person_id: int) -> PersonOperationResult: ...
    def reactivate(self, person_id: int) -> PersonOperationResult: ...
```

Segue o padrão de `CardManagementViewModel`: um único `_execute` captura exceções, faz rollback, registra log JSON e devolve `PersonOperationResult` com mensagem pt-BR. Não existe método de exclusão (Req 6.11). Em falha de desativar/reativar, a situação anterior permanece (rollback).

### ui/formatting de linha e lookups

`list_rows` calcula o líquido com `calculate_pay` e formata com `exact_centavos_to_reais_str`. Dados inconsistentes (ex.: líquido negativo gravado por fora) ainda são exibidos (valor negativo), não lançam erro.

### ui/windows/people_dialog.py (Req 6)

`PeopleDialog` (padrão `CardsDialog`): `QTableWidget` com colunas Nome, Tipo, Situação, Salário líquido; botões Cadastrar, Editar, Desativar, Reativar, Fechar; `status_label`; rótulo "Nenhuma pessoa cadastrada." quando vazio. Habilitação: Desativar só para ativa, Reativar só para inativa, nenhum botão de excluir. Desativar exibe `QMessageBox` com o nome e confirmar/cancelar; reativar não pede confirmação. Falhas exibem mensagem pt-BR e logam em JSON.

### ui/windows/person_form_dialog.py (Req 5)

`PersonFormDialog` (padrão `CardFormDialog`, `QFormLayout`, `error_label`, `QDialogButtonBox`, `apply_minimum_font`): campos nome, tipo, bruto, descontos, checkbox "Dizimista" + rótulo "Dízimo: R$ X", checkbox "Ofertante" + campo percentual (`QSpinBox` 0–100 ou `QLineEdit` com validação inteira) + rótulo "Oferta: R$ Y", líquido somente leitura. Um método `_recalculate` ligado aos sinais de alteração (com `QTimer` de coalescência ≤ 200 ms ou chamada direta) atualiza os rótulos usando `calculate_pay` e `exact_centavos_to_reais_str`. Percentual inválido mostra erro pt-BR e mantém o último valor válido nos cálculos. Se a validação ou gravação falha, o diálogo permanece aberto com os valores preservados.

### ui/windows/main_window.py (Req 6.1, 6.2, 6.12, 6.13)

- `people_button = QPushButton("Pessoas")` inserido em `_build_button_bar` imediatamente após `cards_button`.
- `PeopleDialogFactory` (Protocol) injetável, com `_default_people_dialog_factory`.
- `_open_people_dialog` abre o diálogo; erro → `_report_people_dialog_failure` (log JSON + `statusBar`), sem fechar a janela principal.
- Após fechar o diálogo, recarrega referências para atualizar combos.
- `test_main_window_cards` permanece válido ("Cartões" continua imediatamente à direita de "Lançar gasto").

### ReferenceDataViewModel e ExpenseFormViewModel (Req 7)

```python
@dataclass(frozen=True)
class PersonRef:
    id: int
    name: str

@dataclass(frozen=True)
class DialogReferences:
    categories: ...
    people: list[PersonRef]        # mantido por compatibilidade: Membros ativos
    owners: list[PersonRef]        # Membros ativos
    debtors: list[PersonRef]       # Devedores ativos

class ReferenceDataViewModel:
    def all_people_lookup(self) -> dict[int, str]: ...  # inclui inativas e todos os tipos
```

- Combos: `owner_combo` usa `owners`; `debtor_combo` usa `debtors`. Listas vazias geram combos com zero opções.
- A lista de parcelas da MainWindow usa `_build_ref_lookup(session)` com a lista completa (sem filtro), exibindo o nome completo de pessoas inativas (Req 7.4).
- `ExpenseFormViewModel` ganha verificação: dono deve estar em `owners`; devedor (quando `requires_debtor`) deve estar em `debtors`; senão devolve erro de campo (`owner`/`debtor`) em pt-BR com o valor, preservando o formulário (Req 7.7). Se a categoria deixa de exigir devedor, o `debtor_id` é descartado antes do envio (Req 7.6, já suportado por `compute_visibility`, reforçado no draft).
- Editar um gasto cujo dono atual está inativo: o combo não o lista, o salvamento é rejeitado até que o usuário escolha um dono válido (consequência direta do Req 7.7).

### desktop/seed.py

Sem mudança de lógica: "Sueli" é criada por `PersonRepository.add(name)` e vira Membro ativo pelos defaults.

### Mapeamento componente → requisitos

| Componente | Requisitos |
|---|---|
| Migration 005, `db.models.Person` | 1.1–1.8 |
| `core.domain.Person`, mappers | 1.9 |
| `PersonRepository` (mantidos + novos) | 1.10, 1.11, 4.3, 4.9, 6.8, 6.9 |
| `core.services.person_pay` | 2.1–2.11, 4.7 |
| `exact_centavos_to_reais_str` | 3.1–3.11, 5.2, 5.4, 6.3 |
| `person_validation` | 4.1–4.10 |
| `PersonManagementViewModel`, DTOs | 4.x, 5.9–5.11, 6.3, 6.8–6.11 |
| `PersonFormDialog` | 5.1–5.11 |
| `PeopleDialog` | 6.3–6.11 |
| `MainWindow` | 6.1, 6.2, 6.12, 6.13 |
| `ReferenceDataViewModel`, `ExpenseDialog`, `ExpenseFormViewModel`, `_build_ref_lookup` | 7.1–7.7 |
| `pyproject.toml` x4, `__version__`, `uv.lock` | 8.1, 8.2 |
| Suíte RED e fluxo `uv run pytest` | 9.1–9.5 |

## Data Models

### Tabela `person` após a migration 005

| Coluna | Tipo | Default servidor | Restrição |
|---|---|---|---|
| id | Integer PK | | |
| name | String | | UNIQUE (existente) |
| type | String | 'member' | CHECK type IN ('member','debtor') |
| gross_salary | Integer (centavos) | 0 | NOT NULL |
| salary_deductions | Integer (centavos) | 0 | NOT NULL |
| is_tither | Integer 0/1 | 0 | NOT NULL |
| is_offerer | Integer 0/1 | 0 | NOT NULL |
| offering_percent | Integer | 0 | NOT NULL |
| active | Integer 0/1 | 1 | NOT NULL |

Não existem colunas de dízimo, oferta ou líquido.

### Migration 005 (Req 1.1–1.8)

- `revision = "005"`, `down_revision = "004"`, arquivo em `packages/db/src/db/migrations/versions/`.
- `upgrade()`: dentro de `op.batch_alter_table("person")`, `add_column` de cada coluna com `server_default` (necessário para linhas existentes) e `create_check_constraint("ck_person_type", "type IN ('member','debtor')")`. Pessoas existentes mantêm id e nome, viram Membro ativo com zeros.
- `downgrade()`: `batch_alter_table` removendo a constraint e as colunas, preservando `id`, `name` e as FKs de `expense.person_id` e `expense.debtor_id`.
- Atomicidade (Req 1.8): SQLite com DDL transacional no Alembic (`transactional_ddl`) e o backup do `.db` feito por `run_migrations`; qualquer falha propaga a exceção com status de falha. Os testes verificam a revisão após falha simulada.
- Cuidado: o `batch_alter_table` recria a tabela em SQLite; com `PRAGMA foreign_keys` ligado, o teste de migração confirma que as contagens de `person` e `expense` não mudam.

### Representação em memória

`Person` é `frozen`; `PersonPay` carrega `Decimal`. Conversão `int → Decimal` apenas dentro de `calculate_pay`.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

Reflexão de redundância: as regras 2.1–2.5 viram uma única propriedade de fórmulas exatas; 2.8 é coberta pela verificação de tipo `Decimal` dessa propriedade; 3.1/3.2/3.8 viram uma propriedade de formato e 3.11 permanece como round-trip; 1.5–1.7 viram uma propriedade de migração (upgrade e downgrade); 6.8 e 7.5 viram uma propriedade de desativação; 7.1–7.3 viram uma propriedade de filtros.

### Property 1: Fórmulas exatas de pagamento

*Para qualquer* salário bruto ≥ 0, descontos ≥ 0, flags de dizimista e ofertante e percentual inteiro de 0 a 100, `calculate_pay` retorna valores `Decimal` com `tithe = bruto/10` se dizimista (senão 0), `offering = (bruto − tithe) × pct/100` se ofertante (senão 0), sem arredondamento (os valores calculados por `Fraction` são idênticos).

**Validates: Requirements 2.1, 2.2, 2.3, 2.4, 2.8**

### Property 2: Invariante do salário líquido

*Para qualquer* entrada válida, `net_salary == bruto − tithe − offering − descontos`.

**Validates: Requirements 2.5, 2.10**

### Property 3: Idempotência do cálculo

*Para qualquer* entrada válida, duas chamadas consecutivas de `calculate_pay` com as mesmas entradas retornam resultados iguais.

**Validates: Requirements 2.11**

### Property 4: Entradas inválidas do cálculo são rejeitadas

*Para qualquer* entrada com bruto < 0, descontos < 0 ou percentual fora de 0–100, `calculate_pay` lança `InvalidPayInputError` cuja mensagem contém o campo e o valor recebido, e não retorna valores.

**Validates: Requirements 2.9**

### Property 5: Formato do formatador exato

*Para qualquer* `Decimal` finito, `exact_centavos_to_reais_str` retorna texto que começa com "R$ ", usa ponto como milhar e vírgula como decimal, tem entre 2 e 8 casas decimais, não tem zero à direita além das 2 casas mínimas, e coloca "-" imediatamente após "R$ " somente quando o valor é negativo.

**Validates: Requirements 3.1, 3.2, 3.8**

### Property 6: Round-trip do formatador

*Para qualquer* `Decimal` finito cujo valor em reais tenha no máximo 6 casas decimais, remover "R$ " e pontos de milhar, trocar a vírgula por ponto e converter para `Decimal` produz o valor original em reais.

**Validates: Requirements 3.11**

### Property 7: Valores não finitos ou de tipo errado são rejeitados

*Para qualquer* valor que não seja `Decimal` finito (NaN, Infinity, int, float, str), o formatador lança `ValueError` cuja mensagem inclui o valor recebido.

**Validates: Requirements 3.9**

### Property 8: Round-trip do repositório

*Para qualquer* `Person` válida, `add_person` seguido de `get_person` retorna uma `Person` igual (mesmo id atribuído), e a tabela não contém colunas de dízimo, oferta ou líquido.

**Validates: Requirements 1.9, 1.11**

### Property 9: CHECK do tipo rejeita valores inválidos

*Para qualquer* texto diferente de 'member' e 'debtor', INSERT ou UPDATE de `person.type` falha por violação de CHECK e os dados existentes de `person` permanecem inalterados.

**Validates: Requirements 1.4**

### Property 10: Migration 005 preserva dados

*Para qualquer* conjunto de pessoas e gastos criados na revision 004, aplicar a migration 005 mantém id e nome de cada pessoa, a contagem de pessoas e gastos e as associações dos gastos, e define cada pessoa como Membro ativo com zeros; reverter para 004 preserva id, nome e gastos.

**Validates: Requirements 1.5, 1.6, 1.7**

### Property 11: Entradas inválidas do formulário são rejeitadas sem alterar dados

*Para qualquer* `PersonFormValues` com nome vazio ou só espaços, nome com mais de 100 caracteres (após strip), nome duplicado sem diferenciar caixa, valor monetário inválido ou negativo, percentual fora de 0–100, descontos maiores que o bruto ou líquido negativo, `validate_person_form` devolve erros que incluem o valor recebido (ou o limite esperado), e o repositório permanece inalterado.

**Validates: Requirements 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8**

### Property 12: Edição do próprio nome é aceita

*Para qualquer* pessoa existente, validar a edição mantendo o nome ou alterando apenas a caixa das letras não gera erro de duplicidade.

**Validates: Requirements 4.9**

### Property 13: Linhas da lista refletem as pessoas

*Para qualquer* conjunto de pessoas, `list_rows` retorna uma linha por pessoa, ativa ou inativa, com nome, tipo, situação ("Ativa"/"Inativa") e líquido formatado igual a `exact_centavos_to_reais_str(calculate_pay(...).net_salary)`.

**Validates: Requirements 6.3**

### Property 14: Desativação não altera gastos

*Para qualquer* conjunto de pessoas e gastos, desativar uma pessoa muda somente o `active` dela e mantém campos e quantidade de gastos e parcelas idênticos; reativar restaura `active` e demais dados da pessoa (round-trip).

**Validates: Requirements 6.8, 6.9, 7.5**

### Property 15: Filtros dos combos de dono e devedor

*Para qualquer* conjunto de pessoas, `owners` contém exatamente os Membros ativos e `debtors` exatamente os Devedores ativos; nenhuma pessoa inativa aparece em nenhum dos dois.

**Validates: Requirements 7.1, 7.2, 7.3**

### Property 16: Lookup de nomes inclui inativas

*Para qualquer* conjunto de pessoas, `all_people_lookup` mapeia o id de toda pessoa, ativa ou inativa, de qualquer tipo, ao nome completo sem truncamento.

**Validates: Requirements 7.4**

### Property 17: Salvamento rejeita dono ou devedor inválido

*Para qualquer* gasto cujo dono não é Membro ativo, ou cujo devedor (quando exigido) não é Devedor ativo, `ExpenseFormViewModel` rejeita o salvamento com erro no campo correspondente e nenhum gasto é gravado.

**Validates: Requirements 7.7**

## Error Handling

Princípio: mensagens de exceção incluem o valor recebido e o formato esperado; mensagens ao usuário em pt-BR; erros inesperados vão para log JSON estruturado.

| Situação | Origem | Tratamento |
|---|---|---|
| Entrada de cálculo inválida (bruto/descontos < 0, pct fora de 0–100) | `calculate_pay` | `InvalidPayInputError` com campo, valor e esperado; nenhum valor retornado (Req 2.9) |
| Valor não `Decimal` finito | `exact_centavos_to_reais_str` | `ValueError` com o valor recebido (Req 3.9) |
| Nome vazio, longo, duplicado; valores negativos; pct inválido; descontos > bruto; líquido < 0; valor monetário inválido | `validate_person_form` | Lista de `PersonFieldError` em pt-BR; nada é gravado (Req 4) |
| Tipo fora de member/debtor | CHECK do banco | `IntegrityError` traduzido para `InvalidRecordValueError`; dados inalterados (Req 1.4) |
| Pessoa inexistente em update/set_active | `PersonRepository` | `RecordNotFoundError` com o id |
| Falha ao gravar no formulário | `PersonManagementViewModel._execute` | Rollback, log JSON, mensagem "falha ao salvar"; diálogo aberto, valores preservados (Req 5.11) |
| Falha ao desativar/reativar | `PersonManagementViewModel._execute` | Rollback mantém situação anterior, log JSON, mensagem pt-BR (Req 6.10) |
| Falha ao abrir o diálogo | `MainWindow._open_people_dialog` | `_report_people_dialog_failure`: log JSON e mensagem no `statusBar`; janela principal continua aberta (Req 6.12) |
| Falha na migration 005 | Alembic / `run_migrations` | Transação desfeita, revisão permanece 004, exceção propagada; backup do `.db` disponível (Req 1.8) |
| Dono/devedor inativo ou de tipo errado | `ExpenseFormViewModel` | Erro no campo, formulário preservado, nada gravado (Req 7.7) |
| Percentual da oferta inválido no formulário | `PersonFormDialog` | Mensagem pt-BR, último valor válido usado nos cálculos (Req 5.7) |

## Testing Strategy

### Abordagem dupla

- **Testes de exemplo/unidade:** casos concretos (2.6, 2.7, 3.3–3.7), UI com `qt_app` offscreen, integração de migration e fluxo de diálogo.
- **Testes de propriedade (Hypothesis):** as 17 propriedades acima. PBT se aplica ao núcleo puro (cálculo, formatador, validação, filtros) e, com SQLite em memória/arquivo temporário, ao repositório e à migration. UI (layout, botões, textos) usa testes de exemplo, não PBT.
- Cada propriedade é implementada por **um único** teste Hypothesis com `@settings(max_examples=100)` no mínimo e comentário de tag: `# Feature: person-registration, Property N: <texto>`.
- Propriedades que usam banco (8, 9, 10, 14–17) usam `max_examples` 100 com banco recriado por exemplo via fixture/helper rápido (SQLite em memória) e `suppress_health_check=[HealthCheck.function_scoped_fixture]` quando necessário.
- Regra do projeto: comando único `uv run pytest`; todo comando Python via `uv run`.

### Fluxo TDD (Req 9)

1. Confirmar a suíte existente verde com `uv run pytest`.
2. Escrever **toda** a suíte nova abaixo (RED completo) e rodar `uv run pytest` como checkpoint: os novos testes devem falhar por import inexistente ou asserção não satisfeita.
3. Implementar task a task até ficar verde; nenhum teste existente é apagado ou enfraquecido.
4. Bump de versões (core 0.4.0, db 0.7.0, ui 0.9.0, desktop 0.4.0 e `__version__`), `uv sync` e `uv.lock` no mesmo commit.

### Suíte para o RED inicial

Arquivos novos (helpers análogos a `card_support.py`: `tests/ui/person_support.py` com reset/seed/snapshot; fakes nomeados como `FakePeopleDialog`):

| Arquivo | Testes | Cobre |
|---|---|---|
| `tests/core/test_person_pay.py` | exemplos 2.6/2.7; props 1, 2, 3, 4 | Req 2 |
| `tests/core/test_person_domain.py` | construção, `PersonType`, imutabilidade | Req 1.9 |
| `tests/ui/test_exact_formatting.py` | exemplos 3.3–3.7; props 5, 6, 7; regressão de `centavos_to_reais_str` | Req 3 |
| `tests/db/test_migration_005.py` | schema/defaults/CHECK; props 9, 10; downgrade; falha atômica | Req 1.1–1.8 |
| `tests/db/test_person_repository.py` | legados `add/get/list_all/list_with_ids`; prop 8; `name_exists`; `set_active`; `list_active_by_type`; `RecordNotFoundError` | Req 1.10, 1.11 |
| `tests/ui/test_person_validation.py` | props 11, 12; devedor dizimista (4.10) | Req 4 |
| `tests/ui/test_person_management.py` | create/update/deactivate/reactivate; prop 13; prop 14; falha com rollback | Req 4, 6.3, 6.8–6.10 |
| `tests/ui/test_person_form_dialog.py` | campos iniciais, visibilidade de dízimo/oferta, recálculo, percentual inválido, erro mantém diálogo, edição preenche | Req 5 |
| `tests/ui/test_people_dialog.py` | lista, vazio, habilitação dos botões, confirmação, cancelar, reativar sem confirmação, sem excluir | Req 6.3–6.11 |
| `tests/ui/test_main_window_people.py` | botão após "Cartões", abertura, falha com log JSON e statusBar; `test_main_window_cards` inalterado | Req 6.1, 6.2, 6.12, 6.13 |
| `tests/ui/test_references_people.py` | props 15, 16; combos vazios | Req 7.1–7.4 |
| `tests/ui/test_expense_form_people.py` | prop 17; devedor descartado ao trocar categoria; lista de parcelas mostra nome de inativa | Req 7.4, 7.6, 7.7 |
| `tests/test_versions.py` (ou equivalente) | versões 0.4.0/0.7.0/0.9.0/0.4.0 e `__version__` | Req 8.1 |

Os testes existentes (incluindo os que usam `PersonRepository.add/list_with_ids` e `ExpenseDialog`) permanecem sem alteração. Se um helper de teste existente precisar de ajuste de setup, isso será declarado explicitamente sem tocar em asserções.

### Observações de qualidade (Akita)

Funções de 4 a 20 linhas, arquivos abaixo de 500 linhas (validação separada do view model, formulário separado do diálogo de lista), tipos explícitos, sem `Dict`/`any`, dependências injetadas por construtor (UoW factory, dialog factories), fakes nomeados em vez de stubs inline, logs em JSON estruturado.
