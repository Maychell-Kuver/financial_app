# FinancialApp — Desktop

Programa desktop para gerenciamento mensal de contas pessoais, criado para
substituir uma planilha Excel com foco em simplicidade de uso leigo.

## Objetivo

- Lançar, editar e excluir gastos com o mínimo de esforço
- Gerenciar parcelamentos e divisões de gastos entre pessoas (devedores)
- Visualização mensal por cartão/forma de pagamento, categoria e devedor
- Backup automático em Excel ao fechar o programa

## Stack

| Camada | Tecnologia |
|---|---|
| Linguagem | Python 3.13 |
| Gerenciador de projeto | UV (monorepo com workspaces) |
| UI | PySide6 |
| Banco de dados | SQLite (`financas.db`, local, sem senha) |
| ORM | SQLAlchemy 2.0 (declarativo tipado, `Mapped[...]`) |
| Migrações | Alembic (`upgrade head` no startup) |
| Gráficos | QtCharts (nativo do PySide6) |
| Distribuição | PyInstaller `--onefile` (.exe) |
| Testes | pytest (TDD a partir de `tests/core/`) |
| Log | `RotatingFileHandler` (5 MB, 3 arquivos) na pasta do `.exe` |

## Convenções

| Convenção | Valor |
|---|---|
| Código | Inglês (entidades: `expense`, `parcel`, `payment`) |
| UI | Português |
| Nomes de tabelas/colunas | Inglês, snake_case |
| Moeda | Centavos em INTEGER — `R$ 42,50` = `4250` |
| Datas | ISO 8601 — `YYYY-MM-DD` |
| Integridade referencial | `PRAGMA foreign_keys = ON` em toda conexão |

## Estrutura do monorepo

```text
financial-app/
├── pyproject.toml                # workspace raiz (UV)
├── alembic.ini
├── packages/
│   ├── core/                     # domínio + regras de negócio (sem Qt, sem SQLAlchemy)
│   │   └── src/core/
│   │       ├── domain/           # entidades, value objects (Money, Parcel)
│   │       ├── services/         # calcular vencimento, dividir gasto, status de parcela
│   │       └── repositories/     # interfaces (Protocol)
│   ├── db/                       # SQLAlchemy + Alembic
│   │   └── src/db/
│   │       ├── models/           # modelos SQLAlchemy (1 arquivo por tabela)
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

## Modelo de dados (resumo)

Sete tabelas: `person`, `category`, `payment_method`, `card`, `expense`, `parcel`, `payment`.

- `expense` é o registro central; cada compra gera uma ou mais parcelas em `installment`.
- Pagamentos vão para `payment` (suporta quitação parcial em múltiplas etapas).
- `card` é subtipo 1:1 de `payment_method` — colunas de fechamento/vencimento ficam em `card`.
- Divisão entre N pessoas gera gastos irmãos com o mesmo `group_id`.

Veja o detalhamento completo em [`docs/database.md`](docs/database.md).

## Regras de negócio principais

- **Parcela quitada** = `SUM(payment.amount) >= parcel.amount`
- **Debtor** (`debtor_id`): visível na UI apenas quando `category.requires_debtor = 1`; ao trocar a categoria, exibir/ocultar e limpar o campo
- **Valores sempre em centavos** — conversão para reais apenas na exibição
- **ref_month / ref_year** representam o mês de competência, independente do `due_date` da parcela
- **Modalidade** (`credit` / `debit`) fica no `expense`, não na `payment_method` — o mesmo cartão pode ser usado nas duas modalidades sem duplicar cadastro
- Renomear `person` / `category` / `payment_method` não afeta o histórico (vínculos por `id`)

## Telas (janela única, master-detail)

### Dashboard (aba inicial)

- Total previsto, pago e em aberto do mês
- Gráfico de barras: gastos por mês
- Gráfico de pizza: gastos por categoria
- Resumo de dívidas por devedor

### Gastos

- Tabela com filtros: mês/ano, cartão, pessoa/devedor, status pago/pendente
- Botões: + Novo gasto, ✓ Registrar pagamento, ✏️ Editar, 🗑️ Excluir
- Formulário com campos dinâmicos:
  - categoria exige devedor → campo devedor aparece
  - forma é cartão → seletor crédito/débito aparece
  - parcelado → preview ("12x de R$ X — 1ª em 10/10")
- Exclusão com confirmação explícita

### Cadastros

- Categorias (com flag `requires_debtor`), pessoas, formas de pagamento e cartões

### Cartões

O botão **Cartões** fica na janela principal, ao lado de **Lançar gasto**, e abre a
lista de cartões cadastrados (ordenada por apelido, sem distinguir maiúsculas de minúsculas).
Ao fechar a janela, a tabela de gastos do período é recarregada.

- **Criar**: botão "Novo cartão"; informe apelido, banco, dia de fechamento e dia de vencimento
- **Editar**: selecione o cartão e use "Editar"; o formulário abre preenchido. Trocar o apelido
  não afeta os gastos já lançados (o vínculo é por `id`)
- **Excluir**: selecione o cartão e use "Excluir"; há confirmação explícita antes de remover

Regras de validação:

- Apelido e banco: texto de 1 a 50 caracteres, contados após remover espaços das extremidades
- Dia de fechamento e dia de vencimento: números inteiros de 1 a 31
- Apelido único, sem distinção de maiúsculas/minúsculas, entre todas as formas de pagamento
  (um cartão "Nubank" conflita com "nubank" e também com uma forma de pagamento de mesmo nome)
- Valor inválido mantém o formulário aberto, preserva o que foi digitado e mostra a mensagem em português

Exclusão bloqueada: um cartão com gastos vinculados não pode ser excluído. A mensagem informa o
apelido e a quantidade de gastos; nada é removido.

Integração com o lançamento de gasto: o cartão passa a aparecer no combo "Forma de pagamento".
Ao selecioná-lo, aparece o seletor crédito/débito:

- **Crédito**: o preview de parcelas usa o dia de vencimento do cartão
- **Débito**: usa a data da compra

Criar, editar e excluir cartões atualiza o combo sem reiniciar o programa.

## Princípios de UX

- Tipografia 12pt+, botões largos, linguagem leiga (sem jargão contábil)
- Cores por status: vermelho = vencido/aberto, verde = pago
- Confirmação (`QMessageBox`) antes de salvar edição e antes de excluir

## Seed inicial

- Formas de pagamento: Dinheiro (`cash`), Pix (`pix`), Boleto (`boleto`)
- Categorias: Mercado, Contas fixas, Lazer, Saúde, Devem (`requires_debtor = 1`)
- Pessoas: Sueli
- Cartões: cadastrados pelo usuário via UI

## Comandos

```sh
uv sync                            # instalar dependências
uv run financas                    # rodar o app
uv run pytest                      # testes (paralelo, perfil Hypothesis "dev")
uv run pyinstaller financas.spec   # gerar build
```

Testes:

- `uv run pytest` roda em paralelo (`pytest-xdist`, `-n auto --dist loadfile` no `pyproject.toml`).
  Para depurar em série (ex.: com `pdb`): `uv run pytest -n 0 tests/caminho/test_x.py`.
- Property tests que usam SQLite ou Qt limitam os exemplos a 20 no perfil `dev` (padrão).
  Para a cobertura completa (100 exemplos), use o perfil `ci`:
  `$env:HYPOTHESIS_PROFILE="ci"; uv run pytest` (PowerShell) ou `HYPOTHESIS_PROFILE=ci uv run pytest`.
- Detalhes e medições em `docs/test-performance.md`.

## Distribuição e dados

- PyInstaller `--onefile`; banco e log ficam na pasta do `.exe`
- Caminho calculado via `Path(sys.executable).parent` → função `get_app_dir()` no bootstrap
- Backup automático em `planilha_gastos_financialapp.xlsx` ao fechar o programa
- Manter o arquivo fora de pastas sincronizadas (OneDrive, rede) para evitar corrupção e exposição
