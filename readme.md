# FinancialApp — Desktop

Programa desktop para gerenciamento mensal de contas pessoais, criado para
substituir uma planilha Excel com foco em simplicidade de uso leigo.

## Objetivo

- Lançar, editar e excluir gastos com o mínimo de esforço
- Gerenciar parcelamentos e divisões de gastos entre pessoas (devedores)
- Visualização mensal por cartão/forma de pagamento, categoria e devedor
- Cópia de segurança do banco (`financas.db.bak-AAAAMMDD-HHMMSS`) antes de aplicar migrações. Backup em Excel ao fechar está planejado, mas **ainda não existe**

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
| Distribuição | PyInstaller `--onedir` (zip com `financas.exe`, em GitHub Releases) |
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

Treze tabelas: `person`, `category`, `payment_method`, `card`, `voucher_card`, `voucher_recharge_term`, `expense`, `installment`, `payment`, `item_group`, `item_subgroup`, `product`, `expense_item`.

- `expense` é o registro central; cada compra gera uma ou mais parcelas em `installment`. `installment.reference_month/year` guardam o mês de competência da parcela (no crédito, pode diferir do mês do vencimento).
- `expense.recurrence_id` liga os gastos mensais de uma compra recorrente.
- `expense_item` guarda os itens de um gasto detalhado, ligados a `product` e ao par `item_group` > `item_subgroup`.
- Pagamentos vão para `payment` (suporta quitação parcial em múltiplas etapas).
- `card` é subtipo 1:1 de `payment_method` — colunas de fechamento/vencimento ficam em `card`.
- `voucher_card` é subtipo 1:1 de `payment_method` (tipo `voucher`, o Vale). A recarga fica em `voucher_recharge_term`: valor e dia valem a partir de um mês/ano, com uma linha por mudança (nunca uma por mês).
- `person` tem os papéis `can_own` (pode ser dona de gastos), `can_be_debtor` (pode ser devedora) e `can_be_creditor` (credora: alguém a quem você deve, com `payment_info` em texto livre sobre como pagar), ao menos um obrigatório. Uma mesma pessoa pode ter mais de um. Uma dívida com pessoa é um gasto de forma `person_debt` com `expense.creditor_id`. Também guarda salário bruto, descontos, dizimista, ofertante, percentual de oferta e `active`.
- Divisão entre N pessoas gera gastos irmãos com o mesmo `group_id`.

Veja o detalhamento completo em [`docs/database.md`](docs/database.md).

## Regras de negócio principais

- **Parcela quitada** = `SUM(payment.amount) >= parcel.amount`
- **Debtor** (`debtor_id`): visível na UI apenas quando `category.requires_debtor = 1`; ao trocar a categoria, exibir/ocultar e limpar o campo
- **Valores sempre em centavos** — conversão para reais apenas na exibição
- **ref_month / ref_year** representam o mês de competência, independente do `due_date` da parcela
- **Modalidade** (`credit` / `debit`) fica no `expense`, não na `payment_method` — o mesmo cartão pode ser usado nas duas modalidades sem duplicar cadastro
- Renomear `person` / `category` / `payment_method` não afeta o histórico (vínculos por `id`)
- **Pagamento imediato**: gastos em dinheiro, Vale e cartão de débito nascem com todas as parcelas pagas. Pix à vista também. Pix parcelado paga só a parcela do mês de referência. Boleto e crédito nunca nascem pagos (`core.services.auto_payment`; a migração 007 corrigiu os gastos antigos)
- **Dízimo, oferta e salário líquido** são calculados na hora e nunca gravados. Dízimo = 10% do bruto, arredondado para cima ao centavo. Oferta = percentual sobre (bruto − dízimo), também para cima. Líquido = bruto − dízimo − oferta − descontos (`core.services.person_pay`)
- **Dízimo e oferta de Vales**: cada Vale marcado com "Considerar no dízimo" / "Considerar na oferta" gera dízimo (10% da recarga vigente no mês) e oferta (percentual da pessoa sobre recarga − dízimo), ambos para cima. Só vale se a pessoa for dizimista / ofertante. Esses valores também saem do líquido, na lista de pessoas, no diálogo e no orçamento do relatório (`core.services.voucher_pay`). Na lista e no diálogo de pessoas a recarga do Vale também **soma** ao líquido (o quanto a pessoa realmente recebe); o relatório não soma, porque já conta o Vale como orçamento separado
- **Dono e devedor**: uma pessoa pode ter os dois papéis, mas nunca ser dona e devedora do mesmo gasto
- **Compra recorrente**: de 2 a 60 meses, contando o mês da compra. Não é parcelamento: cada mês vira um gasto 1/1 independente, que pode ser pago, editado ou excluído sozinho. O dia é limitado a 28 para não cair em mês curto. Não combina com parcelas nem com divisão entre devedores

## Telas (janela única, master-detail)

A janela tem duas páginas, **Gastos** (abre primeiro) e **Relatórios**, trocadas pela barra de
navegação na parte de baixo. Abrir Relatórios relê os dados.

### Relatórios

Rosquinha dos gastos do mês de competência, com legenda (nome, valor e percentual) e seletor de
mês/ano próprio. Os percentuais somam sempre 100,0%.

- **Tipo de relatório** (abas no topo da tela): **Categoria** (padrão) ou **Método de pagamento**.
  No método, o cartão se divide em duas fatias, crédito e débito (ex.: "Nubank (crédito)"). Pix,
  dinheiro, boleto e Vale não têm essa divisão. Trocar de aba fecha os dropdowns abertos
- **Fatias azuis**: parte do salário da família ainda não usada e, para cada Vale, a parte da
  recarga ainda não usada. O gasto pago com um Vale sai só desse Vale; o resto sai só do salário.
  Se o gasto passa do orçamento, a fatia some e aparece um aviso em vermelho ("Gastos acima do
  salário em R$ …"). Orçamento 0 não gera fatia nem aviso. A caixa "Considerar o que devem no
  cálculo de dinheiro/vale não usado?" decide se os gastos com devedor entram nesse desconto
- **Devedores**: as partes de devedor entram nas fatias só pelo valor em aberto; o que o devedor
  já pagou sai do gráfico
- **Dropdown da legenda** (clique na linha com ▸/▾):
  - por **Categoria**: a categoria abre os grupos de itens das compras detalhadas e cada grupo abre
    seus subgrupos. Categoria sem compra detalhada não abre. "Sem itens detalhados" soma os gastos
    simples da categoria
  - por **Método de pagamento**: a forma de pagamento abre as suas categorias, com o valor e o
    percentual sobre o total daquela forma (somam 100,0% dentro dela). Para no nível de categoria,
    sem grupos nem subgrupos. As fatias azuis não abrem
- **Por devedor**: tabela abaixo da rosquinha com Total, Pago e Em aberto de cada devedor no mês,
  mais a linha de totais; cada devedor abre a lista dos seus gastos. Gastos sem devedor ficam de fora
- **Quem devo (em aberto)**: terceira aba do tipo de relatório. A rosca mostra uma fatia por credor, com o que falta
  pagar na competência do mês selecionado (como os outros agrupamentos; sem as fatias azuis de salário/Vale). Clicar
  no credor abre o texto "Como pagar" e as parcelas em aberto. Selecione uma parcela, escolha a data do pagamento e
  clique em "Marcar paga". Para desfazer, use "Desfazer pagamento" no menu de contexto da lista de gastos
- Sem gastos no mês aparece "Sem gastos no período"

### Gastos

- Tabela com filtros: mês/ano, cartão, pessoa/devedor, status pago/pendente
- Total em reais na barra de filtros, sempre visível: sem filtro é o total do mês; com filtro
  é o total das linhas filtradas, com a quebra por status
  (ex.: `Total: R$ 1.200,00 (Pendente R$ 800,00 · Pago R$ 400,00)`)
- Ordenação: a tabela abre ordenada por vencimento (crescente). Cada clique no cabeçalho de uma
  coluna alterna crescente (▲), decrescente (▼) e sem critério; no 3º clique volta ao padrão.
  Várias colunas combinam na ordem em que foram clicadas (o cabeçalho mostra ▲1, ▼2…).
  Ordena por valor real (data, centavos, nº da parcela, texto sem acento/caixa; Status:
  Vencido, Pendente, Pago) e mantém o critério ao trocar de mês, filtrar ou editar
- Botões: + Novo gasto, ✓ Registrar pagamento, ✏️ Editar, 🗑️ Excluir
- Formulário com campos dinâmicos:
  - categoria exige devedor → campo devedor aparece
  - forma é cartão → seletor crédito/débito aparece
  - parcelado → preview ("12x de R$ X — 1ª em 10/10")
- Exclusão com confirmação explícita
- **Editar um gasto**: duplo clique em qualquer coluna da linha abre o formulário preenchido. Em gasto parcelado, mudar nome, categoria, forma de pagamento etc. pede confirmação e vale para todas as parcelas; mudar valor ou vencimento pergunta "Só esta parcela" ou "Esta e as seguintes". Parcelas com pagamento manual não mudam e são avisadas. Quantidade de parcelas não se edita: exclua e lance de novo

### Cadastros

- Categorias (com flag `requires_debtor`), pessoas, formas de pagamento e cartões
- **Itens** (menu Cadastros > Itens): janela com três abas, **Grupos**, **Subgrupos** e **Produtos**. Cadastrar, editar, desativar e reativar; não há exclusão. A migração já traz Dieta (Carne, Carboidrato, Verdura, Fruta), Besteira (Chocolate, Salgadinho, Refrigerante) e Limpeza (Geral). Um subgrupo pertence a um grupo e o nome é único dentro do grupo. Um produto tem nome único, família de unidade (massa, volume ou unidade) e o grupo e subgrupo padrão. Desativado, some das novas notas e continua nos gastos antigos. Grupos e subgrupos dos itens são independentes das categorias do gasto
- **Categorias** (menu Cadastros > Categorias): cadastrar, editar o nome, desativar e reativar. Não há exclusão. A categoria **Devem** é builtin e não pode ser editada nem desativada. Categoria desativada some do combo de novos gastos e continua nos gastos e relatórios antigos

### Cartões

A janela principal abre maximizada e tem uma barra de menu: **Gastos** > Lançar gasto e
**Cadastros** > Cartões, Vales, Pessoas, Categorias e Itens. **Cadastros > Cartões** abre a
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

### Vales

**Cadastros > Vales** abre a lista de vales (vale-refeição, alimentação etc.). O Vale não tem
fechamento nem vencimento: o gasto é quitado na data da compra, como no débito.

- **Criar/editar**: apelido, dono (membro ativo), valor da recarga (R$) e dia da recarga (1 a 31)
- **Vigência da recarga**: ao editar, escolha "Corrigir vigência atual" ou "Nova a partir do mês"
  (informe MM/AAAA). Meses anteriores mantêm o valor e o dia que valiam na época
- **Dízimo e oferta**: o formulário pergunta "Considerar no dízimo" e "Considerar na oferta"
- No lançamento de gasto, escolher um Vale esconde os campos de parcelamento

### Pessoas

**Cadastros > Pessoas** lista as pessoas e abre o formulário com nome, papéis ("Membro (pode ser dono)"
e "Devedor (pode ser devedor)"), salário bruto, descontos, "Dizimista", "Ofertante" e percentual
de oferta (0 a 100). Dízimo, oferta e salário líquido aparecem recalculados enquanto você digita.
Ao editar uma pessoa que tem Vales, a seção **Vales** aparece antes do salário líquido, com todos os
Vales dela que têm recarga no mês atual (mesmo quem não é dizimista nem ofertante): "Apelido: R$
recarga" e, embaixo, "Dízimo: R$ …" e "Oferta: R$ …" quando se aplicam. O salário líquido desconta
esse dízimo e essa oferta e soma a recarga.
A lista de pessoas tem as colunas **Total Dízimo** e **Total Oferta**: o dízimo e a oferta do salário
somados aos dos Vales do mês atual. O líquido é bruto − descontos − esses dois totais + recarga dos
Vales. Mostra "—" para quem não é dizimista (dízimo) ou ofertante (oferta).
A tabela principal de gastos tem a coluna **Devedor**.

**Dívida com pessoa**: marque a pessoa como "Credor (pode receber)" e escreva em "Como pagar" o que quiser
("Pix para CPF: ...", "Depositar na conta X"). No novo gasto, escolha a forma "Dívida com pessoa" (criada ao salvar o
primeiro credor), o credor, a data de vencimento, o número de parcelas e a parcela atual (N de X). O clique direito
em uma linha da lista de gastos oferece "Marcar como paga" e "Desfazer pagamento".

### Gasto recorrente

No formulário de gasto, "Recorrente" = Sim mostra a quantidade de meses (2 a 60, padrão 12).

### Gasto detalhado (itens da compra)

O formulário tem o seletor **Modo**: **Simples** (o de sempre) ou **Detalhado**. No Detalhado, o botão "Adicionar itens" abre uma janela com a tabela de itens da compra e o "Total da nota".

- Cada item tem **produto**, **quantidade**, **unidade**, **valor** (o total pago por aquele item, não o preço por kg ou por unidade), **grupo** e **subgrupo**. Escolher o produto já preenche a unidade, o grupo e o subgrupo, que podem ser trocados.
- O **total do gasto é a soma dos itens**: o campo Valor fica somente leitura. A categoria do gasto (ex.: Mercado) continua obrigatória e é independente do grupo dos itens (ex.: Dieta).
- **Unidades**: KG e G (massa), L e ML (volume), UN (contagem). A quantidade é guardada na menor unidade (g, ml ou un): 0,5 KG e 500 g são o mesmo valor, 500. Cada produto tem uma família de unidade e só aceita as unidades dela.
- Parcelas, recorrência e divisão entre devedores continuam valendo, sobre o total da soma. Na recorrência, os itens são copiados em cada mês. No rateio, cada parte recebe uma fração proporcional de cada item (valor e quantidade) e os itens de cada parte somam exatamente o valor dela.
- **Editar**: o duplo clique reabre o gasto detalhado com seus itens. Trocar os itens recalcula o valor e segue as mesmas perguntas de escopo da edição de valor. Os itens só mudam no gasto editado: parcelas e partes do rateio que o escopo não alcança não são alteradas. O modo (Simples/Detalhado) não muda na edição.
- **Excluir** um gasto apaga também os itens. Apagar só algumas parcelas de um plano mantém os itens.
- O formulário sempre abre em Simples, mesmo depois de salvar um gasto detalhado.

## Princípios de UX

- Tipografia 12pt+, botões largos, linguagem leiga (sem jargão contábil)
- Cores por status: vermelho = vencido/aberto, verde = pago
- Confirmação (`QMessageBox`) antes de salvar edição e antes de excluir

## Seed inicial

- Formas de pagamento: Dinheiro (`cash`), Pix (`pix`), Boleto (`boleto`)
- Categorias: Mercado, Contas fixas, Lazer, Saúde, Devem (`requires_debtor = 1`)
- Pessoas: Sueli
- Cartões: cadastrados pelo usuário via UI

O seed vive em `apps/desktop/src/desktop/seed.py` e roda **uma vez**, na primeira abertura com
banco novo (`desktop.bootstrap`), depois das migrações. Banco existente não é re-semeado.

## Instalação em máquina nova (usuário final)

Não precisa instalar Python, `uv` nem Git.

1. Abra a página **Releases** do repositório no GitHub e baixe `financas-vX.Y.Z-win64.zip`.
2. Extraia o zip numa pasta onde você tem permissão de escrita, como `Documentos`
   (evite `C:\Program Files`). O programa grava o banco ao lado do `.exe`.
3. Abra `financas\financas.exe` com dois cliques.
4. Windows SmartScreen ou antivírus podem avisar sobre "aplicativo não reconhecido", pois o
   `.exe` não é assinado. Em SmartScreen use "Mais informações" > "Executar assim mesmo".

Na primeira abertura o programa cria o banco e os cadastros iniciais (veja "Seed inicial").

**Onde ficam os dados:** `financas.db` (banco) e `financas.log` (log) ficam na mesma pasta do
`financas.exe`. Antes de aplicar uma migração, o programa copia o banco para
`financas.db.bak-AAAAMMDD-HHMMSS`.

**Levar seus dados para outro computador:** feche o programa, copie `financas.db` do computador
antigo e cole na pasta do `financas.exe` do novo (antes de abrir pela primeira vez, ou
substituindo o banco vazio). Guarde uma cópia de `financas.db` em local seguro: **não existe
backup em Excel ainda**.

**Atualizar para uma versão nova:** baixe e extraia o novo zip em outra pasta, feche o programa
antigo e copie o `financas.db` antigo para a pasta do novo `financas.exe`. As migrações rodam
sozinhas ao abrir.

## Comandos (desenvolvedor)

Pré-requisito: [`uv`](https://docs.astral.sh/uv/getting-started/installation/). O `uv sync`
baixa o Python 3.13 se necessário.

```sh
uv sync                            # instalar dependências
uv run financas                    # rodar o app (banco na pasta atual)
uv run pytest                      # testes (paralelo, perfil Hypothesis "dev")
./scripts/build_release.ps1        # build + fumaça + dist/financas-vX.Y.Z-win64.zip
```

Passos do `build_release.ps1`: `uv sync`, `uv run pyinstaller financas.spec --noconfirm`,
`scripts/smoke_exe.ps1` (abre o `.exe` numa pasta limpa e confere banco, log e seed) e zip.
Para publicar, crie uma release no GitHub com a tag `vX.Y.Z` e anexe o zip (ou use
`gh release create vX.Y.Z dist/financas-vX.Y.Z-win64.zip --title "vX.Y.Z"`).
O `.exe` e o zip **não** vão para o git (`build/` e `dist/` estão no `.gitignore`).

Testes:

- `uv run pytest` roda em paralelo (`pytest-xdist`, `-n auto --dist loadfile` no `pyproject.toml`).
  Para depurar em série (ex.: com `pdb`): `uv run pytest -n 0 tests/caminho/test_x.py`.
- Property tests que usam SQLite ou Qt limitam os exemplos a 20 no perfil `dev` (padrão).
  Para a cobertura completa (100 exemplos), use o perfil `ci`:
  `$env:HYPOTHESIS_PROFILE="ci"; uv run pytest` (PowerShell) ou `HYPOTHESIS_PROFILE=ci uv run pytest`.
- Detalhes e medições em `docs/test-performance.md`.

## Distribuição e dados

- PyInstaller `--onedir`; banco e log ficam na pasta do `.exe` (fora de `_internal/`)
- Caminho calculado via `Path(sys.executable).parent` → função `get_app_dir()` no bootstrap
- Backup em Excel (`planilha_gastos_financialapp.xlsx`) ao fechar: **planejado, não implementado**
- Manter o arquivo fora de pastas sincronizadas (OneDrive, rede) para evitar corrupção e exposição
