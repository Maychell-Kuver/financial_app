# FinancialApp — Documento de Decisões do Projeto

> App desktop para controle de contas de casa. Substitui uma planilha complexa
> por uma ferramenta simples e segura para uso leigo.

## 1. Visão e objetivo

- Substituir a planilha usada pela mãe do desenvolvedor, que era complexa demais para ela operar.
- Prioridades: **simplicidade**, **baixa chance de edição equivocada**, e facilidade para
  lançar **gastos parcelados** e **divididos entre pessoas**.
- Público único: uso doméstico. Nada de jargão contábil na interface.

## 2. Nomenclatura

- **"Gastos"** é o termo oficial para os registros cadastrados (UI e documentação).
  - "Contas" fica reservado para conceitos distintos (conta bancária, contas fixas futuras).
  - "Despesas" descartado (tom empresarial). "Transações" descartado (o sistema não registra receitas na v1).
- **Código em inglês, UI em português**: entidades como `expense`, `installment`, `payment`;
  termos em português apenas nas telas.

## 3. Stack

| Componente | Escolha |
|---|---|
| Linguagem | Python 3.13 |
| Gerenciador | UV (monorepo com workspaces) |
| UI | PySide6 |
| Banco | SQLite (valores monetários em **centavos, INTEGER**) |
| ORM | SQLAlchemy 2.0 (estilo declarativo tipado, `Mapped[...]`) |
| Migrações | Alembic (`upgrade head` rodado programaticamente no startup do app) |
| Empacotamento | PyInstaller `--onedir` (pasta com `financas.exe`, distribuída em zip no GitHub Releases) |
| Testes | pytest, TDD (partindo do `tests/core/`) |
| Log | `RotatingFileHandler` (5 MB, 3 arquivos) na pasta do `.exe` |

## 4. Estrutura do monorepo

```
financial-app/
├── pyproject.toml                # workspace raiz (UV)
├── alembic.ini
├── packages/
│   ├── core/                     # domínio + regras de negócio (sem Qt, sem SQLAlchemy)
│   │   └── src/core/
│   │       ├── domain/           # entidades, value objects (Money, Parcela)
│   │       ├── services/         # calcular vencimento, dividir gasto, status de parcela
│   │       └── repositories/     # interfaces (Protocol)
│   ├── db/                       # SQLAlchemy + Alembic
│   │   └── src/db/
│   │       ├── models/           # entidades SQLAlchemy (1 arquivo por tabela)
│   │       ├── repositories/     # implementações SQLite das interfaces do core
│   │       ├── migrations/
│   │       └── session.py        # engine, factory, bootstrap
│   └── ui/                       # PySide6
│       └── src/ui/
│           ├── windows/
│           ├── widgets/
│           └── viewmodels/       # chamam os services do core
├── apps/desktop/                 # entrypoint + empacotamento
│   └── src/desktop/main.py       # bootstrap: migrações, logger, MainWindow
└── tests/
    ├── conftest.py               # banco em memória, factories
    ├── core/                     # TDD das regras
    └── db/                       # testes de repositories
```

Direção de dependências (uma via apenas): `desktop → ui → core ← db`.
O **core nunca importa Qt nem SQLAlchemy** — regras de negócio testadas com objetos puros.

## 5. Modelo de dados

### 5.1 Tabelas

```sql
pessoa            (id, nome)
categoria         (id, nome, exige_devedor BOOLEAN)

forma_pagamento   (id, nome, tipo)          -- tipo: 'dinheiro' | 'pix' | 'boleto' | 'cartao' (+ 'vale', ver seção 12)
cartao            (id, forma_pagamento_id UNIQUE FK, apelido, banco,
                   dia_fechamento, dia_vencimento)   -- 1 linha por cartão físico

gasto             (id,
                   grupo_id,                -- gastos irmãos da mesma compra dividida
                   nome,
                   valor_total,             -- centavos (INTEGER), valor da PARTE
                   data_compra, mes_ref, ano_ref,
                   pessoa_id,               -- dona do cartão / responsável pelo lançamento
                   devedor_id,              -- NULL = parte da própria pessoa
                   categoria_id,
                   forma_pagamento_id,
                   modalidade,              -- 'credito' | 'debito' | NULL (não-cartão)
                   parcela_total)           -- 1 = à vista

parcela           (id, expense_id, numero, valor, vencimento)  -- vencimento: DATE ISO

pagamento         (id, installment_id, data, valor)  -- N pagamentos por installment = parciais
```

### 5.2 Regras do modelo

- **Modalidade no gasto, não na forma de pagamento**: um cartão é uma linha só em `cartao`.
  O mesmo cartão pode ser usado em crédito e débito no mesmo dia sem duplicar cadastro.
  No Excel, "Nubank - Crédito" é reconstruído concatenando nome + modalidade no export.
- **Padrão supertipo/subtipo**: `cartao` liga 1:1 a `forma_pagamento` via FK `UNIQUE`.
  Colunas específicas de cartão (vencimento, fechamento) NUNCA vão para `forma_pagamento`.
- **Divisão entre N pessoas** gera **gastos irmãos** com o mesmo `grupo_id` — uma linha
  por parte, cada uma com suas parcelas e pagamentos. Não existe tabela de "devedores":
  - Parte da mãe → gasto com `devedor_id = NULL`
  - Parte de cada devedor → um gasto com o `devedor_id` dele
  - Se a mãe não paga nada (ex.: cimento dividido só entre irmãos), TODOS os gastos
    do grupo têm `devedor_id` preenchido.
  - Divisão desigual permitida: o formulário permite ajustar o valor de cada parte
    (as partes devem somar o total).
- **Arredondamento**: valores em centavos; o resto da divisão (ex.: 500 ÷ 3) vai para a
  **primeira parte** do grupo.
- **Pagamento mora na parcela** (tabela `pagamento`), não no gasto. Pagamentos parciais =
  múltiplas linhas. Parcela considerada paga quando `SUM(pagamentos) >= valor` dela.
- **Exclusão**: DELETE físico, sempre com confirmação na UI.

### 5.3 Regras de vencimento

- **Banco guarda ISO (YYYY-MM-DD); UI exibe DD/MM/YYYY.**
- **Cartão (crédito)**: vencimento calculado do `dia_vencimento` do cartão sobre o mês de
  referência do gasto. Ex.: vencimento dia 10, gasto referente a set/2026 → 10/10/2026;
  referente a dez/2026 → 10/01/2027 (rolamento de ano).
- **Competência no crédito**: mês do salário que paga a fatura = mês de vencimento da parcela 1
  menos 1, para qualquer cartão. Ex.: fecha 25 / vence 5, compra 04/12/2026 → vence 05/01/2027,
  competência dez/2026 (detalhes em `database.md`, seção de regras de data).
- **Primeira parcela de compra parcelada**: vence no mês **seguinte** ao de referência
  (compra em set/2026, 12x, dia 10 → parcela 1 em 10/10/2026, parcela 12 em 10/09/2027).
- **Boleto**: o usuário informa o vencimento manualmente.
- **PIX / dinheiro / cartão débito**: vencimento = data da compra; se não houver data de
  compra, o usuário informa o vencimento.

## 6. Comportamento do sistema

### 6.1 Cadastros básicos
- Formas de pagamento (nome, tipo; cartões ganham apelido, banco, fechamento e vencimento).
- Pessoas (nome, papéis, salário, dízimo e oferta; ver seção 12). A própria mãe é cadastrada como pessoa.
- Categorias (nome, se exige devedor). Campos de devedor só aparecem no formulário
  quando a categoria exige.

### 6.2 Lançamento de gasto
- Campos: nome, mês/ano de referência, forma de pagamento (+ modalidade se cartão),
  valor, data de compra, categoria, pessoa, devedor (condicional), parcelamento.
- **Gasto dividido**: opção "dividir" → seleciona N pessoas → gera N gastos irmãos
  (mesmo `grupo_id`), valores ajustáveis por parte.
- Parcelado: cria todas as parcelas futuras de uma vez, com vencimentos calculados.

### 6.3 Edição e proteção
- Confirmação (`QMessageBox`) antes de salvar edição e antes de excluir.
- Edição de parcelado: escolha entre **editar a compra inteira** ou **só uma parcela**.
- Regra de proteção: alterações na compra inteira **não sobrescrevem parcelas já pagas**
  (apenas as futuras) — histórico de pagamento nunca é apagado por um ajuste.
- Registrar pagamento: sempre **adiciona** um lançamento em `pagamento` (suporta
  pagamentos em etapas).

### 6.4 Consultas / exibição

**Listagem por cartão (agrupa grupo):** a compra dividida aparece como UMA linha
("Airbnb Chalé — R$ 500,00") com a divisão sinalizada (pai: 250 | própria: 250):

```sql
SELECT g.grupo_id,
       MIN(g.nome)     AS nome,
       SUM(g.valor_total) AS valor_total,
       GROUP_CONCAT(CASE WHEN g.devedor_id IS NULL
                         THEN p.nome || ' (própria)'
                         ELSE p2.nome || ': ' || printf('%.2f', g.valor_total/100.0)
                    END, ' | ') AS divisao
FROM gasto g
JOIN pessoa p      ON p.id  = g.pessoa_id
LEFT JOIN pessoa p2 ON p2.id = g.devedor_id
WHERE g.forma_pagamento_id = :cartao
  AND g.ano_ref = :ano AND g.mes_ref = :mes
GROUP BY g.grupo_id;
```

**Total que X deve (geral, qualquer cartão):** soma das parcelas em aberto dos gastos
em que `devedor_id = X` (inclui grupos divididos — cada parte vale o seu valor):

```sql
SELECT g.nome, SUM(pa.valor - COALESCE(SUM(pg.valor), 0)) AS saldo_aberto
FROM gasto g
JOIN parcela pa       ON pa.gasto_id = g.id
LEFT JOIN pagamento pg ON pg.parcela_id = pa.id
WHERE g.devedor_id = :pessoa
GROUP BY g.id
HAVING saldo_aberto > 0;
```

**Relatórios da v1 (filtros fixos):** mês/ano, cartão, pessoa/devedor, status pago/pendente.
Visões essenciais: gastos do mês por cartão, quem deve, quem já pagou, parcelas restantes,
projeção do mês seguinte.

**Relatório por devedor (aba Relatórios):** tabela "Por devedor" abaixo do donut, para o mês de
competência selecionado. Colunas: Total (soma das parcelas do mês dos gastos com `debtor_id`),
Pago (pagamentos da parcela, limitado ao valor dela) e Em aberto (Total − Pago), mais uma linha
de totais. Gastos sem devedor ficam de fora. Ordenado pelo maior valor em aberto
(`ui.viewmodels.debtor_report`).

**Rosquinha e devedores:** as partes de devedor entram na rosquinha (categoria e método de
pagamento) e no desconto de salário/vale só pelo valor em aberto; o que o devedor já pagou sai
do gráfico, e uma parcela totalmente paga não gera fatia (`ui.viewmodels.category_spending.period_entries`).

## 7. Backup em Excel

> **Status: NÃO implementado.** Esta seção é o desenho planejado; hoje o programa não gera
> o `.xlsx`. O que existe é a cópia `financas.db.bak-AAAAMMDD-HHMMSS` feita antes de aplicar
> migrações pendentes.

- **O banco SQLite é a única fonte de verdade.** O Excel é apenas **export de backup**.
- Export **ao fechar o programa** (determinístico). Botão "exportar agora" opcional depois.
- Arquivo: `planilha_gastos_financialapp.xlsx`, aba `base_de_dados`.
- Colunas: Vencimento (DD/MM/YYYY), Nome do Gasto, Mês (int), Ano (int),
  Forma de Pagamento ("Nubank - Crédito"), Parcela ("5 - 12"), Valor (contábil, 2 casas, R$),
  Data de Compra, Pertence a, Categoria, Devedor, Data de Pagamento, Valor Pago.
- Tratar lock do arquivo (Excel aberto no momento do export) sem falhar silenciosamente.

## 8. Operação (desktop Windows)

- **Caminho do .exe**: no build congelado, `__file__` aponta para `_internal/` (ou temp, em onefile).
  SEMPRE usar `Path(sys.executable).parent` para localizar banco, log e Excel.
  Função única `get_app_dir()` no bootstrap — nenhum outro módulo calcula caminho.
- Banco de dados: na **pasta do .exe** (mesma pasta do executável).
- Log: `RotatingFileHandler` na mesma pasta.
- Entrada: abrir com dois cliques (duplo clique no `.exe`).
- Testar o `.exe` no Windows real **cedo** (antivírus às vezes marca .exe do PyInstaller; o onedir reduz, mas não elimina).

## 9. UI/UX (decisões assumidas)

- **Janela única master-detail**: tabela de gastos do mês no topo, ações embaixo.
- **Seletor de mês/ano** no topo controla tabela, totais e "quem deve".
- **Formulários em diálogo modal** (`QDialog` + `QFormLayout`), com campos dinâmicos:
  - categoria exige devedor → campo devedor aparece
  - forma é cartão → seletor crédito/débito aparece
  - parcelado → preview ("12x de R$ X — 1ª em 10/10")
- Tipografia grande (12pt+), botões largos, linguagem leiga ("crédito/débito" visível,
  sem a palavra "modalidade").
- Cores por status: vermelho = vencido/aberto, verde = pago.

## 10. Roadmap de implementação

1. **Migração 001** — schema completo (models SQLAlchemy + Alembic) com as regras acima
2. **Esqueleto do monorepo** — workspaces UV, `get_app_dir()`, setup de log
3. **Core em TDD** — teste de aceitação nº 1: compra mês 9, 12x, vencimento dia 10
   → parcela 1 em 10/10/2026, parcela 12 em 10/09/2027; depois divisão em N,
   pagamentos parciais e rolamento de ano em dezembro
4. **UI mínima** — lançar gasto + listar
5. **Empacotamento cedo** — primeiro `.exe` funcional cedo, não no fim
6. **Relatórios por último** — refinados com dados reais de uso

## 11. Limitações conscientes da v1

- Um devedor por parte (a divisão em N gera N gastos — não há frações dentro de um gasto).
- Sem receitas/entradas (o modelo `transação` fica para uma v2, se necessário).
- Sem conciliação de fatura (tabela `fatura` futura, se houver demanda real).

## 12. Evolução depois da v1

Mudanças feitas depois das decisões acima. Os nomes aqui seguem o código (inglês); o schema
atual está em `docs/database.md`.

- **Pessoas** (migrações 005 e 009): ganharam salário bruto, descontos, dizimista, ofertante,
  percentual de oferta e `active`. O papel é dado por duas flags independentes, `can_own` e
  `can_be_debtor`, e a mesma pessoa pode ter as duas (ex.: cônjuge). A migração 013 acrescentou o
  papel `can_be_creditor` (alguém a quem se deve) e o texto livre `payment_info`, mais `expense.creditor_id` e
  a forma de pagamento `person_debt`. Dízimo, oferta e salário
  líquido não são gravados; `core.services.person_pay` calcula na hora, arredondando para cima
  ao centavo.
- **Vale** (migrações 006 e 008): novo tipo de forma de pagamento `voucher`, subtipo 1:1 como o
  cartão, mas sem fechamento nem vencimento (quitado na data da compra). A recarga (valor e dia)
  fica em vigências por mês/ano. Cada Vale indica se conta no dízimo e na oferta do dono.
- **Pagamento imediato** (migração 007): dinheiro, Vale, débito e Pix à vista nascem pagos.
  Pix parcelado paga só a parcela do mês de referência (`core.services.auto_payment`).
- **Compra recorrente**: N gastos 1/1 independentes, um por mês (2 a 60). Não é parcelamento e
  não aceita divisão entre devedores.
- **UI**: a janela abre maximizada, com barra de menu (`Gastos > Lançar gasto`;
  `Cadastros > Cartões / Vales / Pessoas / Categorias / Itens`) e duas páginas, Gastos e
  Relatórios, trocadas por uma barra de navegação embaixo. A tabela principal tem a coluna Devedor.
- **Categorias** (migração 010): coluna `active`; categoria desativada some dos novos gastos e
  continua no histórico. A categoria builtin "Devem" não se edita nem se desativa.
- **Recorrência** (migração 011): `expense.recurrence_id` liga os gastos mensais de uma série, para
  a exclusão perguntar o escopo (só este ou este e os seguintes).
- **Gasto detalhado** (migração 012): itens do gasto (`expense_item`) com produto, quantidade na
  menor unidade, valor e classificação grupo > subgrupo (`item_group`, `item_subgroup`, `product`),
  independente da categoria. O total do gasto é a soma dos itens.
- **Edição de gasto**: duplo clique abre o formulário preenchido; campos do gasto valem para todas
  as parcelas e valor/vencimento valem para a parcela clicada ou para ela e as seguintes
  (`core.services.expense_edit`).
- **Relatórios**: rosquinha do mês de competência, agrupada por categoria ou por forma de
  pagamento (cartão separa crédito e débito), com fatias azuis de salário e Vale não usados. A
  legenda abre em dropdown: por categoria, grupos e subgrupos de itens; por forma de pagamento,
  as categorias da forma (valor e percentual sobre o total dela, sem grupos). Tabela "Por devedor"
  com dropdown dos gastos de cada devedor. Veja `readme.md` (seção Relatórios).