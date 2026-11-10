# Requirements Document

## Introduction

Esta feature adiciona o **cadastro de cartões** ao aplicativo de finanças. Hoje o `seed.py` cria apenas as formas de pagamento Dinheiro, Pix e Boleto, e a interface não oferece meio de cadastrar cartões. Sem uma `payment_method` com `type = 'card'`, o `ExpenseDialog` nunca exibe a opção "Cartão" nem o seletor crédito/débito (`compute_visibility` só revela a modalidade quando `type == 'card'`), e o preview de crédito não tem `due_day` para calcular vencimentos.

A feature entrega uma tela de gerenciamento de cartões (criar, editar e excluir), aberta por um botão "Cartões" na `MainWindow`, ao lado de "Lançar gasto". O `financas.db` atual não possui cartões, portanto **não há migração de dados**; também **não há mudança de schema**: as tabelas `payment_method` e `card` já existem.

A direção de dependência do projeto é preservada: `desktop → ui → core ← db`. A lógica de validação e orquestração fica em um viewmodel sem Qt (`CardManagementViewModel`, em `packages/ui/src/ui/viewmodels`); as views (`CardFormDialog`, `CardsDialog`) ficam em `packages/ui/src/ui/windows`; as transações usam `ui.unit_of_work.unit_of_work(session_factory)`. O `ExpenseDialog` **não é alterado**: ele já lê as formas de pagamento do banco, então o cartão cadastrado aparece nele automaticamente.

A feature é desenvolvida em **TDD de duas fases** (`.kiro/steering/tdd-workflow.md`): primeiro toda a suíte de testes da feature é escrita e confirmada falhando pelo motivo certo (fase RED); só depois o código de produção é implementado (fase GREEN). Todo comando Python passa pelo `uv`.

## Glossary

- **Sistema**: o aplicativo desktop de finanças (`apps/desktop`) em conjunto com os pacotes `core`, `db` e `ui`.
- **Cartão**: registro da tabela `card`, representado por `core.domain.Card` com os campos `id`, `payment_method_id`, `nickname`, `bank`, `closing_day` e `due_day`.
- **Forma_de_Pagamento**: registro da tabela `payment_method` com `name` (UNIQUE) e `type` em `'cash' | 'pix' | 'boleto' | 'card'`.
- **Apelido**: nome curto dado pelo usuário ao Cartão (`Card.nickname`); também é o `name` da Forma_de_Pagamento associada.
- **Banco**: nome da instituição emissora do Cartão (`Card.bank`).
- **Dia_de_Fechamento**: dia do mês (inteiro de 1 a 31) em que a fatura do Cartão fecha (`Card.closing_day`).
- **Dia_de_Vencimento**: dia do mês (inteiro de 1 a 31) em que a fatura do Cartão vence (`Card.due_day`).
- **Gasto_Vinculado**: registro de `expense` cujo `payment_method_id` é o da Forma_de_Pagamento do Cartão.
- **PaymentMethodRepository**: repository de `payment_method` em `packages/db`; ganha `update_name` e `delete`.
- **CardRepository**: repository de `card` em `packages/db`; ganha `update`, `delete` e `list_all_full`.
- **CardManagementViewModel**: viewmodel sem Qt com `list_cards`, `create`, `update` e `delete`.
- **CardFormDialog**: `QDialog` com `QFormLayout` para informar ou alterar os campos de um Cartão.
- **CardsDialog**: `QDialog` que lista os Cartões e oferece as ações Novo, Editar e Excluir.
- **MainWindow**: janela principal do aplicativo.
- **cards_dialog_factory**: fábrica sem argumentos, injetável na MainWindow, que constrói o diálogo de cartões.
- **ExpenseDialog**: diálogo de lançamento de gasto, existente e inalterado.
- **Unidade_de_Trabalho**: transação aberta por `ui.unit_of_work.unit_of_work(session_factory)`, com commit em sucesso e rollback em exceção.
- **Fase_RED**: etapa em que os testes novos são escritos e falham por `AttributeError` ou `ImportError`.
- **Fase_GREEN**: etapa em que o código de produção é implementado até os testes passarem.
- **Steering_TDD**: arquivo `.kiro/steering/tdd-workflow.md`.

---

## Requirements


### Requirement 1: Listar cartões cadastrados

**User Story:** Como usuário, quero ver todos os meus cartões cadastrados, para que eu saiba quais já existem antes de criar, editar ou excluir.

#### Acceptance Criteria

1. WHEN o CardsDialog é aberto, THE CardsDialog SHALL exibir uma linha por Cartão persistido, contendo Apelido, Banco, Dia_de_Fechamento (inteiro de 1 a 31) e Dia_de_Vencimento (inteiro de 1 a 31), ordenadas por Apelido em ordem alfabética crescente sem distinção de maiúsculas e minúsculas.
2. WHEN não existe nenhum Cartão persistido, THE CardsDialog SHALL exibir a lista com 0 linhas e manter o botão "Novo cartão" habilitado.
3. WHEN `CardManagementViewModel.list_cards` é chamado, THE CardManagementViewModel SHALL retornar uma coleção com todos os Cartões persistidos, cada item contendo `id`, `payment_method_id`, Apelido, Banco, Dia_de_Fechamento e Dia_de_Vencimento, e retornar uma coleção vazia quando não existir nenhum Cartão.
4. WHEN um Cartão é criado, editado ou excluído com sucesso, THE CardsDialog SHALL recarregar a lista a partir do banco e exibir o conjunto de Cartões persistidos após a operação, sem exigir que o usuário feche e reabra o diálogo.
5. IF a leitura dos Cartões no banco falhar ao abrir o CardsDialog ou ao recarregar a lista, THEN THE CardsDialog SHALL exibir uma mensagem de erro indicando falha ao carregar os cartões, manter as linhas previamente exibidas sem alteração e manter o botão "Novo cartão" habilitado.

### Requirement 2: Validar os campos do cartão

**User Story:** Como usuário, quero receber mensagens claras quando preencho um campo de cartão incorretamente, para que eu corrija o dado sem adivinhar o formato esperado.

#### Acceptance Criteria

1. IF o Apelido, após remoção dos espaços nas extremidades, tem 0 caracteres ou mais de 50 caracteres, THEN THE CardManagementViewModel SHALL rejeitar a operação com mensagem em pt-BR que informa o valor recebido e o formato esperado "texto não vazio de 1 a 50 caracteres".
2. IF o Banco, após remoção dos espaços nas extremidades, tem 0 caracteres ou mais de 50 caracteres, THEN THE CardManagementViewModel SHALL rejeitar a operação com mensagem em pt-BR que informa o valor recebido e o formato esperado "texto não vazio de 1 a 50 caracteres".
3. IF o Dia_de_Fechamento não é um número inteiro entre 1 e 31 (inclusive), incluindo valor vazio, decimal ou não numérico, THEN THE CardManagementViewModel SHALL rejeitar a operação com mensagem em pt-BR que informa o valor recebido e o formato esperado "inteiro de 1 a 31".
4. IF o Dia_de_Vencimento não é um número inteiro entre 1 e 31 (inclusive), incluindo valor vazio, decimal ou não numérico, THEN THE CardManagementViewModel SHALL rejeitar a operação com mensagem em pt-BR que informa o valor recebido e o formato esperado "inteiro de 1 a 31".
5. WHEN o Dia_de_Fechamento ou o Dia_de_Vencimento é igual a 1 ou igual a 31, THE CardManagementViewModel SHALL aceitar o valor.
6. IF o Dia_de_Fechamento ou o Dia_de_Vencimento é igual a 0 ou igual a 32, THEN THE CardManagementViewModel SHALL rejeitar o valor com a mensagem de formato "inteiro de 1 a 31".
7. IF a validação de qualquer campo falha, THEN THE CardManagementViewModel SHALL manter o banco de dados inalterado, sem criar, atualizar ou remover nenhum registro de cartão.
8. IF a validação de qualquer campo falha, THEN THE CardFormDialog SHALL permanecer aberto, preservar os valores digitados em todos os campos e exibir a mensagem de erro em pt-BR junto ao formulário.
9. WHEN o usuário informa o Apelido ou o Banco com espaços nas extremidades e a validação é bem-sucedida, THE CardManagementViewModel SHALL gravar o valor sem os espaços nas extremidades.
10. IF mais de um campo é inválido na mesma operação, THEN THE CardManagementViewModel SHALL rejeitar a operação com uma mensagem em pt-BR para cada campo inválido, cada uma informando o valor recebido e o formato esperado do respectivo campo.

### Requirement 3: Criar cartão

**User Story:** Como usuário, quero cadastrar um cartão com apelido, banco e dias de fechamento e vencimento, para que ele fique disponível ao lançar gastos.

#### Acceptance Criteria

1. WHEN o usuário confirma o CardFormDialog com campos válidos (Apelido com 1 a 50 caracteres após remoção de espaços nas extremidades, banco com 1 a 50 caracteres, `closing_day` e `due_day` inteiros de 1 a 31), THE CardManagementViewModel SHALL gravar uma Forma_de_Pagamento com `name` igual ao Apelido e `type` igual a `'card'`, e um Cartão com `payment_method_id` dessa Forma_de_Pagamento, em uma única Unidade_de_Trabalho.
2. IF a gravação do Cartão falha depois da gravação da Forma_de_Pagamento, THEN THE CardManagementViewModel SHALL desfazer a Unidade_de_Trabalho, deixar nenhuma Forma_de_Pagamento órfã no banco, manter o CardFormDialog aberto com os valores digitados preservados e exibir uma mensagem de erro amigável indicando que o cartão não pôde ser salvo.
3. IF já existe uma Forma_de_Pagamento com o mesmo `name` do Apelido informado (comparação sem distinção entre maiúsculas e minúsculas, após remoção de espaços nas extremidades), THEN THE CardManagementViewModel SHALL rejeitar a criação com a mensagem amigável "Já existe uma forma de pagamento com o apelido '<valor>'.", manter o CardFormDialog aberto com os valores digitados preservados e manter o banco inalterado.
4. WHEN a criação é concluída, THE CardFormDialog SHALL fechar com resultado aceito.
5. THE CardRepository SHALL persistir `closing_day`, `due_day`, `bank` e `nickname` com valores idênticos aos validados, de modo que a leitura do Cartão recém-criado retorne os mesmos quatro valores.
6. IF qualquer campo do CardFormDialog é inválido (Apelido ou banco vazio ou acima de 50 caracteres, `closing_day` ou `due_day` fora do intervalo de 1 a 31 ou não inteiro), THEN THE CardManagementViewModel SHALL rejeitar a criação sem gravar nada, manter o CardFormDialog aberto e exibir uma mensagem amigável indicando o campo inválido e o formato esperado.

### Requirement 4: Editar cartão

**User Story:** Como usuário, quero corrigir os dados de um cartão existente, para que o preview de crédito e a lista reflitam os dados atuais.

#### Acceptance Criteria

1. WHEN o usuário seleciona um Cartão e aciona "Editar", THE CardsDialog SHALL abrir o CardFormDialog preenchido com Apelido, Banco, Dia_de_Fechamento e Dia_de_Vencimento atuais do Cartão selecionado.
2. WHEN o usuário confirma a edição com campos válidos (Apelido com 1 a 50 caracteres após remoção de espaços nas extremidades, Banco com 1 a 50 caracteres, Dia_de_Fechamento e Dia_de_Vencimento inteiros de 1 a 31), THE CardManagementViewModel SHALL atualizar Apelido, Banco, Dia_de_Fechamento e Dia_de_Vencimento do Cartão em uma única Unidade_de_Trabalho.
3. WHEN o Apelido de um Cartão é alterado, THE CardManagementViewModel SHALL atualizar o `name` da Forma_de_Pagamento associada para o novo Apelido na mesma Unidade_de_Trabalho.
4. IF o novo Apelido coincide com o `name` de outra Forma_de_Pagamento, THEN THE CardManagementViewModel SHALL rejeitar a edição, exibir a mensagem amigável "Já existe uma forma de pagamento com o apelido '<valor>'." (onde <valor> é o Apelido informado) e manter Cartão e Forma_de_Pagamento inalterados, com o CardFormDialog permanecendo aberto com os valores digitados.
5. WHEN o usuário edita um Cartão mantendo o mesmo Apelido, THE CardManagementViewModel SHALL aceitar a edição sem tratá-la como duplicidade e sem alterar o `name` da Forma_de_Pagamento associada.
6. IF o identificador do Cartão a editar não existe, THEN THE CardManagementViewModel SHALL rejeitar a operação com mensagem que informa o identificador recebido e não criar nem alterar nenhum Cartão ou Forma_de_Pagamento.
7. IF qualquer campo da edição for inválido (Apelido ou Banco vazio ou acima de 50 caracteres, Dia_de_Fechamento ou Dia_de_Vencimento fora do intervalo de 1 a 31 ou não inteiro), THEN THE CardManagementViewModel SHALL rejeitar a edição com mensagem que identifica o campo inválido e manter Cartão e Forma_de_Pagamento inalterados.
8. IF a Unidade_de_Trabalho falhar durante a edição, THEN THE CardManagementViewModel SHALL reverter todas as alterações parciais do Cartão e da Forma_de_Pagamento e exibir mensagem de erro indicando que a edição não foi salva.
9. WHEN a edição é concluída, THE Sistema SHALL manter inalterados os Gastos_Vinculados do Cartão, preservando a quantidade, os valores e a associação de cada Gasto ao Cartão editado.

### Requirement 5: Excluir cartão

**User Story:** Como usuário, quero excluir um cartão que não uso mais, para que a lista e o formulário de gasto fiquem limpos, sem perder gastos já lançados.

#### Acceptance Criteria

1. WHEN o usuário aciona "Excluir" com um Cartão selecionado, THE CardsDialog SHALL exibir um diálogo de confirmação em pt-BR contendo o Apelido do Cartão, com as opções "Confirmar" e "Cancelar", antes de qualquer remoção.
2. IF o usuário recusa a confirmação (aciona "Cancelar" ou fecha o diálogo de confirmação), THEN THE CardsDialog SHALL manter o Cartão e a Forma_de_Pagamento no banco, manter o Cartão selecionado na lista e não invocar o CardManagementViewModel para exclusão.
3. WHEN o usuário confirma a exclusão e o Cartão não possui Gastos_Vinculados, THE CardManagementViewModel SHALL remover o Cartão e a Forma_de_Pagamento associada em uma única Unidade_de_Trabalho.
4. WHEN a exclusão do Cartão é concluída com sucesso, THE CardsDialog SHALL remover o Cartão da lista exibida, limpar a seleção e desabilitar as ações "Editar" e "Excluir" em até 1 segundo.
5. IF a remoção do Cartão ou da Forma_de_Pagamento falha durante a Unidade_de_Trabalho, THEN THE CardManagementViewModel SHALL desfazer toda a Unidade_de_Trabalho, manter Cartão e Forma_de_Pagamento no banco e informar mensagem de erro em pt-BR.
6. IF o Cartão possui um ou mais Gastos_Vinculados, THEN THE CardManagementViewModel SHALL bloquear a exclusão, manter Cartão e Forma_de_Pagamento no banco, manter todos os Gastos_Vinculados inalterados e informar mensagem em pt-BR com o Apelido e a quantidade de gastos vinculados.
7. IF o identificador do Cartão a excluir não existe, THEN THE CardManagementViewModel SHALL rejeitar a operação sem alterar o banco e informar mensagem em pt-BR que contém o identificador recebido.
8. WHILE nenhum Cartão está selecionado, THE CardsDialog SHALL manter desabilitadas as ações "Editar" e "Excluir".

### Requirement 6: Persistência nos repositories

**User Story:** Como desenvolvedor, quero operações de atualização e remoção nos repositories, para que o viewmodel orquestre a transação sem acessar o ORM.

#### Acceptance Criteria

1. WHEN `update_name(payment_method_id, name)` é chamado com um `payment_method_id` existente e um `name` de 1 a 100 caracteres, THE PaymentMethodRepository SHALL alterar o `name` da Forma_de_Pagamento correspondente e manter inalterados todos os demais atributos dela e das demais Formas_de_Pagamento.
2. IF `update_name` é chamado com um `payment_method_id` inexistente, THEN THE PaymentMethodRepository SHALL sinalizar erro indicando o `payment_method_id` não encontrado e não alterar nenhuma Forma_de_Pagamento.
3. IF `update_name` é chamado com `name` vazio, contendo apenas espaços ou com mais de 100 caracteres, THEN THE PaymentMethodRepository SHALL sinalizar erro de validação indicando o valor recebido e o formato esperado, e preservar o `name` anterior.
4. WHEN `delete(payment_method_id)` é chamado com um `payment_method_id` existente, THE PaymentMethodRepository SHALL remover a Forma_de_Pagamento correspondente, de modo que ela deixe de aparecer em `list_all` e as demais Formas_de_Pagamento permaneçam inalteradas.
5. IF `delete` é chamado com um `payment_method_id` inexistente, THEN THE PaymentMethodRepository SHALL sinalizar erro indicando o `payment_method_id` não encontrado e não remover nenhum registro.
6. WHEN `update(card)` é chamado com um Cartão cujo `id` existe, THE CardRepository SHALL alterar Apelido, Banco, Dia_de_Fechamento e Dia_de_Vencimento do Cartão de mesmo `id` e manter inalterados o `id`, a Forma_de_Pagamento associada e os demais Cartões.
7. IF `update(card)` é chamado com um `id` inexistente, THEN THE CardRepository SHALL sinalizar erro indicando o `id` não encontrado e não alterar nenhum Cartão.
8. IF `update(card)` é chamado com Dia_de_Fechamento ou Dia_de_Vencimento fora do intervalo de 1 a 31, THEN THE CardRepository SHALL sinalizar erro de validação indicando o valor recebido e o intervalo esperado, e preservar os valores anteriores do Cartão.
9. WHEN `delete(card_id)` é chamado com um `card_id` existente, THE CardRepository SHALL remover o Cartão correspondente, de modo que `get(card_id)` deixe de retorná-lo e os demais Cartões permaneçam inalterados.
10. IF `delete` é chamado com um `card_id` inexistente, THEN THE CardRepository SHALL sinalizar erro indicando o `card_id` não encontrado e não remover nenhum registro.
11. WHEN `list_all_full()` é chamado, THE CardRepository SHALL retornar todos os Cartões persistidos como instâncias de `core.domain.Card`, contendo `id`, Apelido, Banco, Dia_de_Fechamento, Dia_de_Vencimento e Forma_de_Pagamento associada, ou uma lista vazia quando não há Cartões.
12. FOR ALL Cartões válidos, criar com `add`, recuperar com `get` e comparar SHALL produzir um Cartão equivalente ao original em todos os atributos (propriedade round-trip).
13. THE PaymentMethodRepository e THE CardRepository SHALL manter inalterado o comportamento de `add` e `list_all` (PaymentMethodRepository) e de `add`, `get`, `list_all` e `get_by_payment_method` (CardRepository), conforme verificado pela suíte de testes existente passando sem alteração de asserções.

### Requirement 7: Botão "Cartões" na janela principal

**User Story:** Como usuário, quero abrir o cadastro de cartões pela janela principal, para que eu o encontre junto de "Lançar gasto".

#### Acceptance Criteria

1. THE MainWindow SHALL exibir um botão visível e habilitado com o texto "Cartões", posicionado imediatamente à direita do botão "Lançar gasto" na mesma linha de botões.
2. THE MainWindow SHALL aceitar o parâmetro opcional `cards_dialog_factory`, um chamável sem argumentos que retorna um diálogo modal, no mesmo padrão do `dialog_factory`.
3. WHERE `cards_dialog_factory` não é informado, THE MainWindow SHALL construir um CardsDialog real com `session_factory` e parent igual à MainWindow.
4. WHEN o usuário aciona o botão "Cartões", THE MainWindow SHALL chamar `cards_dialog_factory` exatamente uma vez e executar o diálogo retornado de forma modal exatamente uma vez.
5. WHEN o diálogo de cartões é fechado, independentemente de ter sido aceito ou rejeitado, THE MainWindow SHALL recarregar a tabela do período selecionado exatamente uma vez, mantendo o mesmo período selecionado, para refletir nomes de Forma_de_Pagamento editados.
6. IF `cards_dialog_factory` ou a execução do diálogo de cartões lançar uma exceção, THEN THE MainWindow SHALL permanecer aberta e utilizável, sem alterar a tabela exibida e sem encerrar a aplicação.
7. THE MainWindow SHALL manter inalterado o comportamento do botão "Lançar gasto" e do `dialog_factory`, de modo que acionar "Cartões" não chame `dialog_factory` e acionar "Lançar gasto" não chame `cards_dialog_factory`.

### Requirement 8: Integração com o formulário de gasto

**User Story:** Como usuário, quero escolher meu cartão cadastrado ao lançar um gasto, para que crédito e débito sejam registrados com o vencimento correto.

#### Acceptance Criteria

1. WHEN um Cartão é criado e o ExpenseDialog é aberto em seguida, THE ExpenseDialog SHALL listar o Apelido desse Cartão exatamente uma vez no combo "Forma de pagamento".
2. WHEN o usuário seleciona no combo uma Forma_de_Pagamento de Cartão, THE ExpenseDialog SHALL exibir o seletor crédito/débito com nenhuma modalidade pré-selecionada, ou com a modalidade padrão já definida pelo ExpenseDialog existente.
3. WHEN o usuário seleciona uma Forma_de_Pagamento de Cartão com modalidade crédito, THE ExpenseDialog SHALL calcular o preview de parcelas usando o Dia_de_Vencimento (inteiro de 1 a 31) armazenado nesse Cartão.
4. WHEN o usuário seleciona uma Forma_de_Pagamento de Cartão com modalidade débito, THE ExpenseDialog SHALL ocultar o preview de parcelas de crédito.
5. WHEN o Apelido de um Cartão é editado e o ExpenseDialog é aberto em seguida, THE ExpenseDialog SHALL listar o novo Apelido e omitir o Apelido anterior no combo "Forma de pagamento".
6. WHEN um Cartão é excluído e o ExpenseDialog é aberto em seguida, THE ExpenseDialog SHALL omitir o Apelido desse Cartão do combo "Forma de pagamento".
7. WHEN o Dia_de_Vencimento de um Cartão é editado e o ExpenseDialog é aberto em seguida, THE ExpenseDialog SHALL usar o novo valor no preview de crédito e não usar o valor anterior.
8. IF não existe nenhum Cartão cadastrado quando o ExpenseDialog é aberto, THEN THE ExpenseDialog SHALL exibir o combo "Forma de pagamento" apenas com as formas de pagamento que não são Cartão, sem erro.
9. THE Sistema SHALL manter o código-fonte do ExpenseDialog, de `compute_visibility` e de `ExpenseFormViewModel` byte a byte idêntico ao estado anterior à implementação desta funcionalidade, de modo que a diferença (diff) desses arquivos seja vazia.
   - **Nota (exceção aprovada pelo usuário):** por decisão do usuário, a ligação do `modality_combo` ao `refresh_preview` (ExpenseDialog) e o tratamento de cartão com `modality == "debit"` pelo caminho não-crédito em `_due_dates_for` (ExpenseFormViewModel) foram alterados para cumprir os Req 8.4 e 10.6. `compute_visibility` permanece inalterado. O baseline de guarda foi atualizado em `guard-baseline.txt`.

### Requirement 9: Interface em pt-BR

**User Story:** Como usuário brasileiro, quero a tela de cartões em português e legível, para que eu a use sem esforço.

#### Acceptance Criteria

1. THE CardFormDialog e THE CardsDialog SHALL exibir todos os rótulos, botões, títulos e mensagens ao usuário em pt-BR, sem nenhum texto em outro idioma visível ao usuário.
2. THE CardFormDialog SHALL usar `QDialog` com `QFormLayout` e os rótulos "Apelido", "Banco", "Dia de fechamento" e "Dia de vencimento", exibidos nessa ordem e com esses textos exatos.
3. THE CardFormDialog e THE CardsDialog SHALL aplicar fonte de tamanho mínimo 12pt ao diálogo e a todos os seus widgets filhos (rótulos, campos de entrada, botões, tabelas e mensagens).
4. THE CardFormDialog SHALL permanecer livre de lógica de negócio, delegando validação e persistência ao CardManagementViewModel, de modo que nenhuma regra de validação (limites de dia, campos obrigatórios, tamanho máximo) seja implementada no CardFormDialog.
5. THE CardManagementViewModel SHALL permanecer sem importar Qt nem SQLAlchemy, de modo que nenhum módulo importado direta ou transitivamente pelo CardManagementViewModel pertença aos pacotes `PySide6`, `PyQt` ou `sqlalchemy`.
6. IF o CardManagementViewModel retornar um erro de validação ou de persistência, THEN THE CardFormDialog SHALL exibir ao usuário uma mensagem de erro em pt-BR indicando o motivo da falha, manter o diálogo aberto e preservar os valores já digitados nos campos.

### Requirement 10: Testes em TDD de duas fases

**User Story:** Como mantenedor, quero toda a suíte da feature escrita e falhando antes do código de produção, para que a rede de regressão proteja o comportamento existente.

#### Acceptance Criteria

1. THE Sistema SHALL ter testes automatizados que cubram criar, editar e excluir Cartão, validando os campos Apelido, Banco, Dia_de_Fechamento e Dia_de_Vencimento.
2. THE Sistema SHALL ter testes que validem Dia_de_Fechamento e Dia_de_Vencimento nos valores 0 e 32 (rejeitados, com o Cartão não persistido) e nos valores 1 e 31 (aceitos, com o Cartão persistido).
3. THE Sistema SHALL ter testes que validem o Apelido nos casos vazio, composto só por espaços e acima do tamanho máximo definido no Requisito de cadastro de Cartão (rejeitados) e no caso dentro do limite (aceito).
4. THE Sistema SHALL ter testes que verifiquem que um Cartão cadastrado aparece como uma opção no combo "Forma de pagamento" do ExpenseDialog.
5. THE Sistema SHALL ter testes que verifiquem que, ao selecionar um Cartão no combo "Forma de pagamento", o ExpenseDialog torna visível o seletor crédito/débito, e que o oculta ao selecionar uma Forma_de_Pagamento que não seja Cartão.
6. THE Sistema SHALL ter testes que verifiquem que, com crédito selecionado, o preview do ExpenseDialog usa o `due_day` do Cartão selecionado.
7. THE Sistema SHALL ter testes que verifiquem que, IF a criação de Cartão falha após a criação da Forma_de_Pagamento associada, THEN o banco permanece sem nenhuma Forma_de_Pagamento órfã (rollback completo).
8. THE Sistema SHALL ter testes que verifiquem que, IF um Apelido já existente é informado, THEN o cadastro é rejeitado com indicação de duplicidade e nenhum registro novo é persistido.
9. THE Sistema SHALL ter testes que verifiquem que, IF o Cartão possui ao menos 1 Gasto_Vinculado, THEN a exclusão é bloqueada com indicação do motivo e o Cartão e seus Gastos_Vinculados permanecem no banco.
10. THE testes SHALL usar um banco SQLite real migrado e as fixtures `qt_app` e `session_factory`, no padrão de `tests/ui/test_expense_dialog.py`.
11. THE testes SHALL usar exatamente 1 fake class nomeada, restrita ao diálogo injetado na MainWindow por `cards_dialog_factory`, sem outros mocks ou stubs de I/O.
12. WHEN a Fase_RED termina, THE checkpoint SHALL executar `uv run pytest` e confirmar que 100% dos testes novos falham com `AttributeError` ou `ImportError` (e não por erro de sintaxe ou de setup) e que 100% dos testes existentes passam.
13. WHILE a Fase_RED não foi concluída, THE desenvolvimento SHALL manter o código de produção da feature sem implementação, com nenhum arquivo de produção da feature criado ou alterado.
14. WHEN a Fase_GREEN termina, THE checkpoint SHALL executar `uv run pytest` e confirmar 0 falhas e 0 erros na suíte inteira, incluindo os testes existentes e os novos.
15. IF um teste existente falhar após uma mudança de produção, THEN THE desenvolvimento SHALL corrigir o código de produção e manter o teste inalterado.
16. THE desenvolvimento SHALL preservar todos os testes existentes, mantendo a contagem de testes e de asserções igual ou maior que a anterior, sem apagá-los, comentá-los ou enfraquecer suas asserções.
17. THE desenvolvimento SHALL executar todo comando Python por meio de `uv run`, sem invocar `python`, `pip` ou `pytest` diretamente.

### Requirement 11: Atualização da steering de TDD

**User Story:** Como mantenedor, quero que a steering de TDD declare a ordem testes-primeiro, para que futuros agentes sigam o fluxo sem exceção.

#### Acceptance Criteria

1. WHEN uma feature começa, THE desenvolvimento SHALL concluir a atualização do Steering_TDD como primeira tarefa da feature, antes da criação de qualquer arquivo de teste e de qualquer arquivo de código de produção.
2. THE Steering_TDD atualizado SHALL conter uma seção que declara, de forma explícita, as quatro regras seguintes: (a) os testes são sempre criados antes da implementação; (b) os testes novos devem ser executados e falhar pelo motivo esperado (fase red) antes de qualquer código de produção ser escrito; (c) somente após a fase red as funções de produção são adicionadas até os testes passarem (fase green); (d) nenhuma exceção à ordem é permitida.
3. WHEN o desenvolvimento for editar o Steering_TDD, THE desenvolvimento SHALL ler o arquivo inteiro, do início ao fim, antes da primeira edição.
4. WHEN o Steering_TDD for editado, THE desenvolvimento SHALL preservar 100% das seções, regras, checklists e comentários existentes, de modo que nenhuma linha original seja removida ou alterada; somente linhas ou seções novas podem ser adicionadas.
5. IF a edição do Steering_TDD resultar na remoção ou alteração de qualquer linha original, THEN THE desenvolvimento SHALL reverter a edição, restaurando o conteúdo original, e refazê-la apenas com adições.

### Requirement 12: Versionamento

**User Story:** Como mantenedor, quero as versões incrementadas ao fim da feature, para que o histórico semântico reflita a mudança.

#### Acceptance Criteria

1. WHEN a Fase_GREEN termina com a suíte verde (comando `uv run pytest` com 0 testes falhando e código de saída 0), THE desenvolvimento SHALL incrementar a versão MINOR do pacote `db` de 0.4.0 para 0.5.0 em todos os arquivos que declaram a versão desse pacote.
2. WHEN a Fase_GREEN termina com a suíte verde (comando `uv run pytest` com 0 testes falhando e código de saída 0), THE desenvolvimento SHALL incrementar a versão MINOR do pacote `ui` de 0.6.0 para 0.7.0 em todos os arquivos que declaram a versão desse pacote.
3. WHEN a Fase_GREEN termina com a suíte verde (comando `uv run pytest` com 0 testes falhando e código de saída 0), THE desenvolvimento SHALL incrementar a versão MINOR do pacote `desktop` de 0.2.0 para 0.3.0 em todos os arquivos que declaram a versão desse pacote.
4. THE desenvolvimento SHALL manter a versão do pacote `core` inalterada, de modo que o valor declarado após a feature seja idêntico ao valor declarado antes dela.
5. WHEN as versões dos pacotes `db`, `ui` e `desktop` são incrementadas, THE desenvolvimento SHALL executar `uv sync` com código de saída 0 e incluir o `uv.lock` atualizado no mesmo commit das mudanças de versão.
6. IF `uv sync` terminar com código de saída diferente de 0, THEN THE desenvolvimento SHALL interromper o commit, preservar as versões já alteradas nos arquivos e reportar a falha do comando, sem commitar um `uv.lock` desatualizado.
7. IF a versão atual declarada de um pacote (`db`, `ui` ou `desktop`) for diferente da versão de origem esperada (0.4.0, 0.6.0 ou 0.2.0, respectivamente), THEN THE desenvolvimento SHALL interromper o incremento desse pacote e reportar a divergência entre a versão encontrada e a esperada, sem alterar nenhum arquivo desse pacote.
