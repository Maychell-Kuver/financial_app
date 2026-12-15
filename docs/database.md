# Documentação — Banco de Dados `financas.db`

## 1. Visão geral

| Item | Valor |
|---|---|
| Motor | SQLite |
| ORM | SQLAlchemy 2.0 (declarativo tipado, `Mapped[...]`) |
| Migrações | Alembic (`upgrade head` rodado no startup do app) |
| Arquivo | `financas.db` (mesma pasta do `.exe`) |
| Criptografia | Não aplicável — banco local sem senha |
| Convenção de nomes | Tabelas e colunas em **inglês** (snake_case) |
| Convenção de moeda | Valores em **centavos** (INTEGER) — `R$ 42,50` = `4250` |
| Convenção de datas | ISO 8601 — `YYYY-MM-DD` |
| Integridade referencial | `PRAGMA foreign_keys = ON` em toda conexão |

## 2. Modelo relacional

```
payment_method 1──────────────────────────────* expense
     │                                              │
     │ 1                                            │* (grupo_id)
     ├── 1 card                        person ──────┘
     └── 1 voucher_card ──── * voucher_recharge_term
                                       (pessoa_id / devedor_id)

expense 1──── * installment 1──── * payment
                       │
              category ──────┘ (categoria_id)
```

- **expense** referencia `payment_method`, `category` e `person` por FK obrigatória.
- **card** é um subtipo de `payment_method` (1:1 via FK UNIQUE) — colunas específicas de cartão nunca vão para `payment_method`.
- **installment** pertence a um `expense`; **payment** pertence a um `installment` (pagamentos parciais = múltiplas linhas).
- **voucher_card** (Vale) é outro subtipo 1:1 de `payment_method`, com dono em `person`. Sua recarga fica em **voucher_recharge_term**: uma linha por mudança de valor/dia, válida a partir de um ano/mês.
- `group_id` em `expense` agrupa gastos irmãos gerados por uma divisão entre N pessoas.
- **expense_item** (migração 012) são os itens de um gasto detalhado: pertencem a um `expense` e apontam para um `product` e para o par `item_group` > `item_subgroup`. Essa classificação é separada de `category`: o gasto pode ser "Mercado" e seus itens "Dieta" ou "Besteira". Um gasto simples não tem linhas em `expense_item`.

## 3. DDL completo

```sql
PRAGMA foreign_keys = ON;

-- ============================================================
-- Table: person (pessoa)
-- Pessoas envolvidas nos gastos (responsável ou devedor).
-- Migrações 005 (salário, dízimo, oferta) e 009 (papéis).
-- ============================================================
CREATE TABLE person (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    name              TEXT    NOT NULL UNIQUE,      -- nome da pessoa
    can_own           INTEGER NOT NULL DEFAULT 1,   -- 1 = pode ser dona de gastos
    can_be_debtor     INTEGER NOT NULL DEFAULT 0,   -- 1 = pode ser devedora
    can_be_creditor   INTEGER NOT NULL DEFAULT 0,   -- 1 = pode ser credora (migração 013)
    payment_info      TEXT    NOT NULL DEFAULT '',  -- texto livre: como pagar a credora (migração 013)
    gross_salary      INTEGER NOT NULL DEFAULT 0,   -- centavos
    salary_deductions INTEGER NOT NULL DEFAULT 0,   -- centavos
    is_tither         INTEGER NOT NULL DEFAULT 0,
    is_offerer        INTEGER NOT NULL DEFAULT 0,
    offering_percent  INTEGER NOT NULL DEFAULT 0,   -- 0 a 100
    active            INTEGER NOT NULL DEFAULT 1,
    CONSTRAINT ck_person_has_role CHECK (can_own = 1 OR can_be_debtor = 1 OR can_be_creditor = 1)
);

-- ============================================================
-- Table: category (categoria)
-- Categorias de gasto. requires_debtor sinaliza que a categoria
-- exige um devedor — a UI exibe o campo e o modelo valida.
-- ============================================================
CREATE TABLE category (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL UNIQUE,
    requires_debtor  INTEGER NOT NULL DEFAULT 0, -- 1 = exige devedor
    active           INTEGER NOT NULL DEFAULT 1  -- 0 = oculta em novos gastos (migração 010)
);

-- ============================================================
-- Table: payment_method (forma de pagamento)
-- Tipo: 'cash' | 'pix' | 'boleto' | 'card' | 'voucher' | 'person_debt'
-- (voucher desde a migração 006; person_debt = dívida com pessoa, desde a 013)
-- ============================================================
CREATE TABLE payment_method (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT    NOT NULL UNIQUE,
    type TEXT    NOT NULL CONSTRAINT ck_payment_method_type
                          CHECK (type IN ('cash', 'pix', 'boleto', 'card', 'voucher', 'person_debt'))
);

-- ============================================================
-- Table: card (cartão)
-- Subtipo 1:1 de payment_method. Uma linha por cartão físico.
-- Colunas de fechamento e vencimento NUNCA vão para payment_method.
-- ============================================================
CREATE TABLE card (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    payment_method_id  INTEGER NOT NULL UNIQUE REFERENCES payment_method(id),
    nickname           TEXT    NOT NULL,   -- apelido do cartão (ex.: "Nubank")
    bank               TEXT    NOT NULL,   -- banco emissor
    closing_day        INTEGER NOT NULL,   -- dia de fechamento da fatura
    due_day            INTEGER NOT NULL    -- dia de vencimento da fatura
);

-- ============================================================
-- Table: voucher_card (Vale) — migrações 006 e 008
-- Subtipo 1:1 de payment_method, sem fechamento nem vencimento:
-- o gasto é quitado na data da compra, como no débito.
-- ============================================================
CREATE TABLE voucher_card (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    payment_method_id    INTEGER NOT NULL UNIQUE REFERENCES payment_method(id),
    owner_person_id      INTEGER NOT NULL REFERENCES person(id),
    nickname             TEXT    NOT NULL,
    consider_in_tithe    BOOLEAN NOT NULL DEFAULT 0,   -- migração 008
    consider_in_offering BOOLEAN NOT NULL DEFAULT 0    -- migração 008
);

-- ============================================================
-- Table: voucher_recharge_term (vigência da recarga do Vale)
-- Uma linha por mudança de valor ou dia; vale a partir do ano/mês.
-- ============================================================
CREATE TABLE voucher_recharge_term (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    voucher_card_id   INTEGER NOT NULL REFERENCES voucher_card(id),
    valid_from_year   INTEGER NOT NULL,
    valid_from_month  INTEGER NOT NULL,
    amount_centavos   INTEGER NOT NULL,
    recharge_day      INTEGER NOT NULL,
    CONSTRAINT uq_voucher_term_period UNIQUE (voucher_card_id, valid_from_year, valid_from_month),
    CONSTRAINT ck_voucher_term_month  CHECK (valid_from_month BETWEEN 1 AND 12),
    CONSTRAINT ck_voucher_term_amount CHECK (amount_centavos > 0),
    CONSTRAINT ck_voucher_term_day    CHECK (recharge_day BETWEEN 1 AND 31)
);

-- ============================================================
-- Table: expense (gasto)
-- Registro central: cada compra ou conta lançada.
-- valor_total armazena o valor DA PARTE (em divisões entre N pessoas).
-- ============================================================
CREATE TABLE expense (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id           INTEGER,            -- gastos irmãos da mesma compra dividida
    recurrence_id      INTEGER,            -- gastos mensais da mesma compra recorrente (migração 011)
    name               TEXT    NOT NULL,   -- nome do gasto ('Mercado', 'Luz'...)
    total_amount       INTEGER NOT NULL,   -- valor da parte, em centavos
    purchase_date      TEXT,              -- data de compra (ISO, opcional)
    ref_month          INTEGER NOT NULL CHECK (ref_month BETWEEN 1 AND 12),
    ref_year           INTEGER NOT NULL,
    person_id          INTEGER NOT NULL REFERENCES person(id),      -- responsável pelo lançamento
    debtor_id          INTEGER          REFERENCES person(id),      -- NULL = parte da própria pessoa
    creditor_id        INTEGER          REFERENCES person(id),      -- a quem se deve (só person_debt, migração 013)
    category_id        INTEGER NOT NULL REFERENCES category(id),
    payment_method_id  INTEGER NOT NULL REFERENCES payment_method(id),
    modality           TEXT    CHECK (modality IN ('credit', 'debit')), -- NULL para não-cartão
    total_installments INTEGER NOT NULL DEFAULT 1  -- 1 = à vista
);

-- ============================================================
-- Table: installment (parcela)
-- Uma linha por parcela de um expense.
-- ============================================================
CREATE TABLE installment (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    expense_id INTEGER NOT NULL REFERENCES expense(id),
    number     INTEGER NOT NULL,   -- número da parcela (1, 2, ..., N)
    amount     INTEGER NOT NULL,   -- valor em centavos
    due_date   TEXT    NOT NULL,   -- vencimento ISO (YYYY-MM-DD)
    reference_month INTEGER NOT NULL,  -- mês de competência da parcela (migração 002)
    reference_year  INTEGER NOT NULL   -- ano de competência da parcela (migração 002)
);

-- ============================================================
-- Table: payment (pagamento)
-- N pagamentos por installment permitem pagamentos parciais.
-- Installment considerado quitado quando SUM(payment.amount) >= installment.amount.
-- ============================================================
CREATE TABLE payment (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    installment_id  INTEGER NOT NULL REFERENCES installment(id),
    date            TEXT    NOT NULL,   -- data do pagamento (ISO)
    amount          INTEGER NOT NULL    -- valor pago em centavos
);

-- ============================================================
-- Catálogo de itens (migração 012): grupo > subgrupo, e produtos.
-- Classificação dos ITENS de um gasto detalhado; independe de category.
-- Nada é apagado: active = 0 só esconde da próxima nota.
-- ============================================================
CREATE TABLE item_group (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    name   TEXT    NOT NULL UNIQUE,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE item_subgroup (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL REFERENCES item_group(id),
    name     TEXT    NOT NULL,
    active   INTEGER NOT NULL DEFAULT 1,
    CONSTRAINT uq_item_subgroup_group_name UNIQUE (group_id, name)
);

CREATE TABLE product (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    unit_family TEXT    NOT NULL,   -- 'mass' (KG/G) | 'volume' (L/ML) | 'count' (UN)
    group_id    INTEGER NOT NULL REFERENCES item_group(id),
    subgroup_id INTEGER NOT NULL REFERENCES item_subgroup(id),
    active      INTEGER NOT NULL DEFAULT 1,
    CONSTRAINT ck_product_unit_family CHECK (unit_family IN ('mass', 'volume', 'count'))
);

-- ============================================================
-- Table: expense_item (item de um gasto detalhado)
-- A soma de amount dos itens é o total do gasto.
-- ============================================================
CREATE TABLE expense_item (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    expense_id    INTEGER NOT NULL REFERENCES expense(id),
    product_id    INTEGER NOT NULL REFERENCES product(id),
    quantity_base INTEGER NOT NULL,   -- na menor unidade: g, ml ou un
    unit_input    TEXT    NOT NULL,   -- unidade digitada: KG, G, L, ML, UN
    amount        INTEGER NOT NULL,   -- centavos pagos pela linha inteira
    group_id      INTEGER NOT NULL REFERENCES item_group(id),
    subgroup_id   INTEGER NOT NULL REFERENCES item_subgroup(id),
    CONSTRAINT ck_expense_item_quantity CHECK (quantity_base >= 0),
    CONSTRAINT ck_expense_item_amount   CHECK (amount >= 0)
);

-- ============================================================
-- Indexes
-- ============================================================
CREATE INDEX idx_expense_item_expense  ON expense_item (expense_id);
CREATE INDEX idx_expense_item_product  ON expense_item (product_id);
CREATE INDEX idx_expense_period        ON expense     (ref_year, ref_month);
CREATE INDEX idx_expense_person        ON expense     (person_id);
CREATE INDEX idx_expense_debtor        ON expense     (debtor_id);
CREATE INDEX idx_expense_group         ON expense     (group_id);
CREATE INDEX idx_expense_recurrence    ON expense     (recurrence_id);
CREATE INDEX idx_installment_reference ON installment (reference_year, reference_month);
CREATE INDEX idx_installment_expense   ON installment (expense_id);
CREATE INDEX idx_installment_due       ON installment (due_date);
CREATE INDEX idx_payment_installment   ON payment     (installment_id);
```

## 4. Dicionário de dados

### 4.1 `person` (pessoa)

| Coluna | Tipo | Regras | Descrição |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Identificador |
| `name` | TEXT | NOT NULL, UNIQUE | Nome da pessoa |
| `can_own` | INTEGER | NOT NULL, DEFAULT 1 | 1 = pode ser dona de gastos (`expense.person_id`) |
| `can_be_debtor` | INTEGER | NOT NULL, DEFAULT 0 | 1 = pode ser devedora (`expense.debtor_id`) |
| `can_be_creditor` | INTEGER | NOT NULL, DEFAULT 0 | 1 = pode ser credora, alguém a quem se deve (`expense.creditor_id`). Migração 013 |
| `payment_info` | TEXT | NOT NULL, DEFAULT '' | Texto livre sobre como pagar a credora ("Pix para CPF: ...", "Depositar na conta X"), até 500 caracteres. Migração 013 |
| `gross_salary` | INTEGER | NOT NULL, DEFAULT 0 | Salário bruto em centavos |
| `salary_deductions` | INTEGER | NOT NULL, DEFAULT 0 | Descontos em centavos |
| `is_tither` | INTEGER | NOT NULL, DEFAULT 0 | 1 = dizimista |
| `is_offerer` | INTEGER | NOT NULL, DEFAULT 0 | 1 = ofertante |
| `offering_percent` | INTEGER | NOT NULL, DEFAULT 0 | Percentual de oferta, 0 a 100 |
| `active` | INTEGER | NOT NULL, DEFAULT 1 | 0 = inativa (some dos combos, histórico preservado) |

CHECK `ck_person_has_role`: `can_own = 1 OR can_be_debtor = 1 OR can_be_creditor = 1`. As flags podem ser 1 ao mesmo tempo. O downgrade da migração 013 é recusado se existir pessoa que seja só credora; quem tem credor e outro papel perde a flag de credor e o `payment_info`.
Dízimo, oferta e salário líquido **não são gravados**: `core.services.person_pay` calcula na hora.
A migração 009 substituiu a coluna `type` (`member`/`debtor`) por essas flags; no downgrade, quem pode ser dono volta a `member` e quem tinha os dois papéis perde o de devedor.

### 4.2 `category` (categoria)

| Coluna | Tipo | Regras | Descrição |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Identificador |
| `name` | TEXT | NOT NULL, UNIQUE | Nome da categoria |
| `requires_debtor` | INTEGER | NOT NULL, DEFAULT 0 | **1** = categoria que exige devedor; a UI exibe o campo `debtor_id` e o model valida. **0** = campo oculto, `debtor_id` fica NULL |
| `active` | INTEGER | NOT NULL, DEFAULT 1 | **0** = categoria desativada: some do combo de novos gastos, mas gastos e relatórios antigos mantêm o rótulo. Adicionada pela migração 010 |

A categoria **"Devem"** é builtin, identificada pelo nome (`db.repositories.BUILTIN_CATEGORY_NAME`): não pode ser renomeada nem desativada, e nenhuma outra categoria pode usar esse nome. Categorias criadas pelo usuário (menu Cadastros > Categorias) têm `requires_debtor = 0`. Nomes são únicos ignorando maiúsculas/minúsculas e espaços nas pontas. Não há exclusão: só desativar/reativar.

### 4.3 `payment_method` (forma de pagamento)

| Coluna | Tipo | Regras | Descrição |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Identificador |
| `name` | TEXT | NOT NULL, UNIQUE | Nome da forma de pagamento |
| `type` | TEXT | CHECK ∈ {cash, pix, boleto, card, voucher, person_debt} | Tipo: `cash` = dinheiro, `pix`, `boleto`, `card` = cartão, `voucher` = Vale, `person_debt` = dívida com pessoa ("Dívida com pessoa", criada quando a primeira pessoa recebe o papel de credora) |

### 4.4 `card` (cartão)

| Coluna | Tipo | Regras | Descrição |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Identificador |
| `payment_method_id` | INTEGER | FK → payment_method, UNIQUE | Vínculo 1:1 com `payment_method` |
| `nickname` | TEXT | NOT NULL | Apelido do cartão (ex.: "Nubank") |
| `bank` | TEXT | NOT NULL | Banco emissor |
| `closing_day` | INTEGER | NOT NULL | Dia de fechamento da fatura |
| `due_day` | INTEGER | NOT NULL | Dia de vencimento da fatura |

### 4.4.1 `voucher_card` (Vale)

| Coluna | Tipo | Regras | Descrição |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Identificador |
| `payment_method_id` | INTEGER | FK → payment_method, UNIQUE | Vínculo 1:1 com `payment_method` (tipo `voucher`) |
| `owner_person_id` | INTEGER | FK → person, NOT NULL | Dono do Vale |
| `nickname` | TEXT | NOT NULL | Apelido (ex.: "Alelo") |
| `consider_in_tithe` | BOOLEAN | NOT NULL, DEFAULT 0 | 1 = o Vale conta no dízimo do dono |
| `consider_in_offering` | BOOLEAN | NOT NULL, DEFAULT 0 | 1 = o Vale conta na oferta do dono |

### 4.4.2 `voucher_recharge_term` (vigência da recarga)

| Coluna | Tipo | Regras | Descrição |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Identificador |
| `voucher_card_id` | INTEGER | FK → voucher_card, NOT NULL | Vale |
| `valid_from_year` | INTEGER | NOT NULL | Ano em que a vigência começa |
| `valid_from_month` | INTEGER | NOT NULL, 1–12 | Mês em que a vigência começa |
| `amount_centavos` | INTEGER | NOT NULL, > 0 | Valor da recarga em centavos |
| `recharge_day` | INTEGER | NOT NULL, 1–31 | Dia da recarga |

UNIQUE (`voucher_card_id`, `valid_from_year`, `valid_from_month`). Para um mês, vale a vigência mais recente que já começou (`core.services.recharge_terms.current_term`).

### 4.5 `expense` (gasto)

| Coluna | Tipo | Regras | Descrição |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Identificador |
| `group_id` | INTEGER | NULL permitido | Liga gastos irmãos de uma mesma compra dividida |
| `recurrence_id` | INTEGER | NULL permitido | Liga os gastos mensais de uma compra recorrente (migração 011). Gastos anteriores à migração ficam NULL e se comportam como gastos simples ao excluir |
| `name` | TEXT | NOT NULL | Nome do gasto |
| `total_amount` | INTEGER | NOT NULL | Valor da parte, em **centavos** |
| `purchase_date` | TEXT | ISO, opcional | Data em que a compra foi feita |
| `ref_month` | INTEGER | NOT NULL, 1–12 | Mês de competência (informado pelo usuário) |
| `ref_year` | INTEGER | NOT NULL | Ano de competência (informado pelo usuário) |
| `person_id` | INTEGER | FK → person | Responsável pelo lançamento / dono do cartão |
| `debtor_id` | INTEGER | FK → person, NULL | Quem deve; NULL = parte da própria pessoa |
| `creditor_id` | INTEGER | FK → person, NULL | A quem o usuário deve. Só gastos de forma `person_debt` têm valor; NULL nos demais. Migração 013 |
| `category_id` | INTEGER | FK → category | Categoria do gasto |
| `payment_method_id` | INTEGER | FK → payment_method | Forma de pagamento usada |
| `modality` | TEXT | CHECK ∈ {credit, debit}, NULL | `credit` ou `debit` para cartão; NULL para demais |
| `total_installments` | INTEGER | NOT NULL, DEFAULT 1 | Total de parcelas (1 = à vista) |

### 4.6 `installment` (parcela)

| Coluna | Tipo | Regras | Descrição |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Identificador |
| `expense_id` | INTEGER | FK → expense | Gasto ao qual pertence |
| `number` | INTEGER | NOT NULL | Número da parcela (1, 2, …, N) |
| `amount` | INTEGER | NOT NULL | Valor da parcela em centavos |
| `due_date` | TEXT | NOT NULL, ISO | Data de vencimento (YYYY-MM-DD) |
| `reference_month` | INTEGER | NOT NULL | Mês de competência em que a parcela é listada e entra nos relatórios. Sem valor na inserção, vale o mês de `due_date` (regra dos gastos fora do crédito) |
| `reference_year` | INTEGER | NOT NULL | Ano de competência, com a mesma regra |

### 4.7 `payment` (pagamento)

| Coluna | Tipo | Regras | Descrição |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Identificador |
| `installment_id` | INTEGER | FK → installment | Parcela à qual o pagamento se aplica |
| `date` | TEXT | NOT NULL, ISO | Data do pagamento |
| `amount` | INTEGER | NOT NULL | Valor pago em centavos |

### 4.8 Itens de um gasto detalhado (migração 012)

`item_group` e `item_subgroup` classificam os itens (ex.: Dieta > Carne). Nomes de grupo e de produto são únicos ignorando maiúsculas/minúsculas e espaços nas pontas; o nome de um subgrupo é único dentro do seu grupo. A migração insere Dieta (Carne, Carboidrato, Verdura, Fruta), Besteira (Chocolate, Salgadinho, Refrigerante) e Limpeza (Geral).

`product` guarda a família de unidade (`unit_family`) e o grupo e subgrupo padrão. O repositório exige que o subgrupo pertença ao grupo.

| `expense_item` | Tipo | Regras | Descrição |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Identificador |
| `expense_id` | INTEGER | FK → expense | Gasto a que o item pertence |
| `product_id` | INTEGER | FK → product | Produto comprado |
| `quantity_base` | INTEGER | CHECK ≥ 0 | Quantidade na menor unidade: 0,5 KG e 500 g valem 500 |
| `unit_input` | TEXT | NOT NULL | Unidade digitada, para exibir a quantidade como foi informada |
| `amount` | INTEGER | CHECK ≥ 0 | Centavos pagos pela linha inteira (não é preço por kg) |
| `group_id` / `subgroup_id` | INTEGER | FK | Classificação do item |

`quantity_base` e `amount` aceitam 0 porque, num rateio, uma parte pode receber a fração de um item sem quantidade (1 UN dividida entre 2 pessoas). O formulário exige valores acima de zero no que o usuário digita. Apagar um gasto apaga seus itens (`ExpenseRepository.delete`).

## 5. Regras de negócio

1. **Installment quitado** = `SUM(payment.amount WHERE installment_id = X) >= installment.amount`.
   Pagamentos parciais são suportados — múltiplas linhas em `payment` por `installment`.
2. **Debtor** (`debtor_id`): no formulário, o campo aparece conforme `category.requires_debtor`.
   Gastos divididos entre pessoas também gravam `debtor_id` em categorias que não exigem devedor,
   e a tabela principal mostra o devedor sempre que existir. O devedor deve ter `can_be_debtor = 1`
   e o dono `can_own = 1`; a mesma pessoa pode ter os dois papéis, mas nunca ser dona e devedora do mesmo gasto.
2.2. **Dívida com pessoa** (`person_debt`, `creditor_id`): o formulário mostra o campo "Credor"
   (pessoa ativa com `can_be_creditor = 1`) e exige a data de vencimento, como no boleto; as parcelas
   seguem mês a mês e podem começar na parcela N de X (as anteriores entram pagas). O credor nunca é o
   dono do gasto. Nunca nasce paga: a baixa é manual ("Marcar como paga" na lista de gastos ou no relatório
   "Em aberto"), grava um `payment` pelo saldo da parcela e pode ser desfeita (remove os pagamentos da parcela).
   O agrupamento "Quem devo (em aberto)" dos Relatórios soma, por credor, as parcelas com saldo (`amount > soma dos pagamentos`) da competência do mês selecionado.
2.1. **Pagamento imediato**: ao salvar, as parcelas de gastos em `cash`, `voucher` e cartão de débito
   já ganham um `payment` do valor total. Pix à vista também; pix parcelado paga só a parcela do mês de
   referência. `boleto` e crédito nunca nascem pagos (`core.services.auto_payment`, migração 007).
2.2. **Compra recorrente**: de 2 a 60 meses. Cada mês é um `expense` 1/1 independente (não usa `group_id`
   nem parcelas), com o dia limitado a 28. Os gastos da mesma série compartilham `recurrence_id`.
3. **Valores sempre em centavos** — conversão para reais apenas na exibição (`amount / 100.0`).
4. **ref_month / ref_year** representam o mês de competência informado pelo usuário,
   independente do `due_date` da parcela.
5. **Renomear** `person` / `category` / `payment_method` não afeta o histórico — vínculos por `id`.
6. **Exclusão** é DELETE físico, sempre com confirmação na UI.
6.1. **Edição** (duplo clique na linha, `core.services.expense_edit` + `ui.viewmodels.expense_edit`):
   campos do `expense` (nome, pessoa, categoria, forma, modalidade, devedor, data de compra) valem
   para todas as parcelas; `amount` e `due_date` valem para a parcela clicada ou para ela e as de
   número maior (vencimentos seguintes avançam mês a mês, dia limitado a 28). `expense.total_amount`
   acompanha a diferença das parcelas alteradas. Parcela com `payment` que a regra de pagamento
   automático não explica (pagamento manual ou parcial) é protegida: não muda e é informada.
   Nas demais, o `payment` automático é apagado e registrado de novo. A competência da parcela
   acompanha o novo vencimento, exceto no crédito. Quantidade de parcelas não é editável.
7. **Modalidade no gasto** (`expense.modality`), não na forma de pagamento: o mesmo cartão
   pode ser usado em crédito e débito no mesmo dia sem duplicar cadastro em `payment_method`.
8. **Padrão supertipo/subtipo**: `card` liga 1:1 a `payment_method` via FK `UNIQUE`.
   Colunas de fechamento e vencimento ficam exclusivamente em `card`.
9. **Divisão entre N pessoas** gera gastos irmãos com o mesmo `group_id`:
   - Parte da responsável → `debtor_id = NULL`
   - Parte de cada devedor → `debtor_id` preenchido
   - Divisão desigual é permitida; as partes devem somar o total da compra.
   - O resto inteiro da divisão (ex.: 500 ÷ 3 = 1 centavo) vai para a primeira parte.

## 6. Regras de vencimento dos installments

- **Banco grava ISO (YYYY-MM-DD); UI exibe DD/MM/YYYY.**
- **Cartão crédito**: vencimento calculado a partir de `card.due_day` sobre o mês de
  referência do gasto. Ex.: `due_day = 10`, gasto de set/2026 → 10/10/2026; gasto de
  dez/2026 → 10/01/2027 (rolamento de ano).
- **Competência no crédito** (`reference_month`/`reference_year`): é o mês do salário que paga a
  fatura, ou seja, o **mês de vencimento da parcela 1 menos 1**, para qualquer cartão. A compra
  fecha na fatura do próprio mês se o dia ≤ `closing_day`, senão na do mês seguinte; a fatura vence
  nesse mês se `due_day > closing_day`, senão no seguinte. Ex.: fecha 25 / vence 5, compra 24/11 →
  vence 05/12, competência nov; compra 26/11 → vence 05/01/2027, competência dez. Fecha 3 / vence 11,
  compra 02/12 → vence 11/12, competência nov; compra 04/12 → vence 11/01/2027, competência dez.
  Sem `purchase_date`, a competência é o mês de referência informado.
- **Primeira parcela de compra parcelada**: vence no mês **seguinte** ao de referência.
  Ex.: compra set/2026, 12x, `due_day = 10` → parcela 1 em 10/10/2026, parcela 12 em 10/09/2027.
- **Boleto**: vencimento informado manualmente pelo usuário.
- **Pix / dinheiro / débito / Vale**: vencimento = `purchase_date`; se ausente, o usuário informa.

## 7. Consultas de referência

```sql
-- Gastos em aberto do mês (installments sem pagamento suficiente)
SELECT e.name,
       i.due_date,
       i.amount / 100.0 AS amount_rs,
       p.name AS person
FROM expense e
JOIN installment i   ON i.expense_id = e.id
JOIN person p        ON p.id = e.person_id
LEFT JOIN payment pg ON pg.installment_id = i.id
WHERE e.ref_year = 2026 AND e.ref_month = 10
GROUP BY i.id
HAVING COALESCE(SUM(pg.amount), 0) < i.amount
ORDER BY i.due_date;

-- Quanto cada devedor deve (todas as installments em aberto)
SELECT p.name AS debtor,
       SUM(i.amount - COALESCE(pg_sum.total_paid, 0)) / 100.0 AS balance_rs
FROM expense e
JOIN person p ON p.id = e.debtor_id
JOIN installment i ON i.expense_id = e.id
LEFT JOIN (
    SELECT installment_id, SUM(amount) AS total_paid FROM payment GROUP BY installment_id
) pg_sum ON pg_sum.installment_id = i.id
WHERE e.debtor_id IS NOT NULL
GROUP BY e.debtor_id
HAVING balance_rs > 0;

-- Listagem agrupada por grupo de compra dividida (para exibição por cartão)
SELECT e.group_id,
       MIN(e.name)            AS name,
       SUM(e.total_amount) / 100.0 AS total_rs,
       GROUP_CONCAT(
           CASE WHEN e.debtor_id IS NULL
                THEN p.name || ' (própria)'
                ELSE pd.name || ': ' || printf('%.2f', e.total_amount / 100.0)
           END, ' | '
       ) AS split_detail
FROM expense e
JOIN person p  ON p.id  = e.person_id
LEFT JOIN person pd ON pd.id = e.debtor_id
WHERE e.payment_method_id = :card_id
  AND e.ref_year = :year AND e.ref_month = :month
GROUP BY e.group_id;

-- Categorias que exigem devedor (para a UI decidir o formulário)
SELECT id, name FROM category WHERE requires_debtor = 1;
```

## 8. Dados iniciais sugeridos (seed)

```sql
INSERT INTO payment_method (name, type) VALUES
    ('Dinheiro', 'cash'),
    ('Pix',      'pix'),
    ('Boleto',   'boleto');

INSERT INTO category (name, requires_debtor) VALUES
    ('Mercado',      0),
    ('Contas fixas', 0),
    ('Lazer',        0),
    ('Saúde',        0),
    ('Devem',        1);

INSERT INTO person (name) VALUES ('Sueli');
```

> Cartões são cadastrados pelo usuário via UI (insert em `payment_method` + `card`).

## 9. Observações de implementação

- **Acesso ao banco**: SQLAlchemy 2.0 declarativo tipado (`Mapped[...]`). Um arquivo por modelo em `packages/db/src/db/models/`.
- **Migrações**: Alembic. `upgrade head` é chamado programaticamente no startup via `apps/desktop/src/desktop/main.py`. Nunca editar o schema manualmente fora de uma migration.
- **Caminho do banco**: usar `Path(sys.executable).parent` para localizar `financas.db` junto ao `.exe`. A função `get_app_dir()` no bootstrap é a única responsável por esse cálculo.
- **Backup**: o banco é um arquivo único — uma cópia do `financas.db` com o app fechado já serve. Manter fora de pastas sincronizadas (OneDrive, rede) para evitar corrupção e exposição.
- **Mensagens de erro**: exceções do banco vêm em inglês — traduzir no tratamento de exceção da UI para a usuária final.
