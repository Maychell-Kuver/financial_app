# Implementation Plan: card-management

## Overview

A feature é desenvolvida em **TDD de duas fases** (Req 10, 11). A ordem das tarefas é fixa e não admite exceção:

1. Atualizar a steering de TDD (somente adições).
2. Confirmar a baseline verde.
3. **FASE RED** (tarefas 3 a 6): escrever toda a suíte da feature. Nenhum arquivo de produção da feature é criado ou alterado (Req 10.13). O checkpoint RED confirma que os testes novos falham por `ImportError`/`AttributeError`.
4. **FASE GREEN** (tarefas 7 a 10): implementar o código de produção até a suíte inteira ficar verde.
5. Versionamento, readme e verificação final (tarefa 11).

Regras que valem para todas as tarefas:

- Todo comando Python passa por `uv run` (nunca `python`, `pip` ou `pytest` diretos).
- Testes existentes não são apagados, comentados nem enfraquecidos. Se algum quebrar, corrige-se o código de produção (Req 10.15, 10.16).
- Funções com 4 a 20 linhas e arquivos com menos de 500 linhas.
- Testes no padrão de `tests/ui/test_expense_dialog.py`: SQLite real migrado e fixtures `qt_app` e `session_factory`; nenhum mock de I/O (Req 10.10).
- Cada módulo de teste novo importa **no topo** ao menos um símbolo novo de produção, para o RED falhar por `ImportError` e não por `TypeError` (Testing Strategy do design; Req 10.12).
- Os arquivos de teste de propriedade ficam separados dos de exemplo (sufixo `_properties`), para que os sub-tarefas opcionais não conflitem com as obrigatórias.
- Não commitar sem o usuário pedir. Se houver commit, o título é em inglês e termina com ` - AI Generated`.

## Tasks

- [x] 1. Atualizar a steering de TDD do projeto
  - [x] 1.1 Adicionar a seção "testes primeiro" em `.kiro/steering/tdd-workflow.md`
    - Ler o arquivo **inteiro**, do início ao fim, antes da primeira edição (Req 11.3).
    - Preservar 100% do conteúdo existente; apenas ADICIONAR uma nova seção ao final, sem remover nem alterar nenhuma linha original (Req 11.4).
    - A seção deve declarar explicitamente: (a) testes são sempre criados antes da implementação; (b) os testes novos devem ser executados e falhar pelo motivo certo (fase RED) antes de qualquer código de produção; (c) só depois as funções corretas são adicionadas até os testes passarem (fase GREEN); (d) nenhuma exceção à ordem.
    - Incluir a regra para features com várias tasks: escrever primeiro toda a suíte (RED completo, com checkpoint `uv run pytest`) e só então implementar.
    - Verificar com `git diff` que o diff contém apenas linhas adicionadas (`+`). Se houver linha original removida ou alterada, reverter a edição e refazê-la apenas com adições (Req 11.5).
    - Esta tarefa é anterior à criação de qualquer arquivo de teste ou de produção (Req 11.1).
    - _Requirements: 11.1, 11.2, 11.3, 11.4, 11.5_

- [x] 2. Baseline verde
  - [x] 2.1 Rodar a suíte existente antes de qualquer mudança
    - Executar `uv run pytest` na raiz e registrar a contagem de testes passando (referência para o Req 10.16).
    - Se qualquer teste falhar, PARAR e investigar a causa antes de seguir; não prosseguir para a fase RED com a suíte vermelha.
    - Este é o primeiro checkpoint da feature e nunca pode ser pulado.
    - _Requirements: 10.12, 10.16, 10.17_

- [x] 3. FASE RED: testes dos repositories e helpers compartilhados (somente testes)
  - [x] 3.1 Criar o helper de teste compartilhado `tests/ui/card_support.py`
    - Ler `tests/ui/conftest.py`, `tests/db/conftest.py` e `tests/ui/test_expense_dialog.py` para reaproveitar as fixtures `qt_app` e `session_factory` e o padrão de pessoas e categorias de apoio.
    - Implementar `reset_card_tables(session_factory)` (apaga `expense`, `card` e `payment_method` no início de cada exemplo do Hypothesis; é setup, não asserção).
    - Implementar helpers de semeadura (criar cartão válido, criar gasto vinculado) e de snapshot (linhas de `payment_method`, `card` e contagem de `expense`) usando os repositories existentes dentro de `unit_of_work`.
    - Este helper é código de teste: não cria nem altera nenhum arquivo de produção.
    - _Requirements: 10.10, 10.13_

  - [x] 3.2 Escrever `tests/db/test_payment_method_repository_write.py`
    - Primeira linha de import: `from db.repositories import RecordNotFoundError, InvalidRecordValueError, PaymentMethodInUseError` (símbolos novos, para falhar por `ImportError`).
    - `update_name`: renomeia e mantém demais atributos; id inexistente levanta `RecordNotFoundError` com o id; nome vazio, só espaços e com 101 caracteres levanta `InvalidRecordValueError` e preserva o nome anterior; nome com 100 caracteres é aceito.
    - `delete`: remove e some de `list_all`; id inexistente levanta `RecordNotFoundError`; comportamento de delete de `payment_method` referenciada por `expense` levanta `PaymentMethodInUseError` e preserva o registro.
    - `find_id_by_name_casefold`: acha por caixa diferente, com espaços nas extremidades e com acentos ("Ágil"/"ágil"); devolve `None` quando não existe.
    - Confirmar que `add` e `list_all` seguem com o comportamento atual (sem alterar os testes existentes).
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.13, 3.3_

  - [x] 3.3 Escrever `tests/db/test_card_repository_write.py`
    - Primeira linha de import: `from db.repositories import CARD_DAY_MIN, CARD_DAY_MAX, RecordNotFoundError, InvalidRecordValueError`.
    - `update`: altera apelido, banco, fechamento e vencimento mantendo `id`, `payment_method_id` e os demais cartões; id inexistente levanta `RecordNotFoundError`; dia 0 e 32 levantam `InvalidRecordValueError` e preservam os valores; dias 1 e 31 são aceitos.
    - `delete`: remove só a linha de `card` (`get` deixa de retorná-la, demais intactos); id inexistente levanta `RecordNotFoundError`.
    - `list_all_full`: devolve `core.domain.Card` com todos os campos; lista vazia quando não há cartões.
    - _Requirements: 6.6, 6.7, 6.8, 6.9, 6.10, 6.11, 6.13_

  - [x] 3.4 Escrever `tests/db/test_expense_count.py`
    - Primeira linha de import: `from db.repositories import ExpenseRepository` e uso de `count_by_payment_method` (o `AttributeError` é o motivo esperado da falha).
    - Casos: 0 gastos, 1 gasto e vários gastos; gastos de outra forma de pagamento não contam.
    - _Requirements: 5.6, 5.3_

  - [x] 3.5 Escrever teste de propriedade do round-trip do CardRepository
    - Arquivo `tests/db/test_card_repository_properties.py`, com `from db.repositories import CARD_DAY_MIN, CARD_DAY_MAX` no topo.
    - **Property 1: Round-trip do CardRepository**
    - Com Hypothesis (`max_examples=100`, comentário `# Feature: card-management, Property 1: ...`): `get(add(card).id)` devolve apelido, banco, `closing_day`, `due_day` e `payment_method_id` iguais.
    - **Validates: Requirements 3.5, 6.12**

  - [x] 3.6 Escrever teste de propriedade de dia fora do intervalo no repositório
    - Mesmo arquivo da 3.5 (`tests/db/test_card_repository_properties.py`).
    - **Property 4: Repositório rejeita dia fora do intervalo**
    - Para todo inteiro fora de 1 a 31, `update` levanta `InvalidRecordValueError` e a leitura devolve os valores anteriores.
    - **Validates: Requirements 6.8**

  - [x] 3.7 Escrever teste de propriedade do nome inválido no PaymentMethodRepository
    - Arquivo `tests/db/test_payment_method_repository_properties.py`, com `from db.repositories import InvalidRecordValueError` no topo.
    - **Property 14: Nome inválido no PaymentMethodRepository**
    - Nomes vazios, só espaços ou com mais de 100 caracteres levantam `InvalidRecordValueError` e preservam o nome; nomes de 1 a 100 caracteres sem colisão alteram só aquele registro.
    - **Validates: Requirements 6.1, 6.3**

- [x] 4. FASE RED: testes de validação e do viewmodel (somente testes)
  - [x] 4.1 Escrever `tests/ui/test_card_validation.py` (exemplos)
    - Primeira linha de import: `from ui.viewmodels.card_validation import parse_day, validate_card_form, NICKNAME_MAX_LENGTH`.
    - Dias: 0 e 32 rejeitados com a mensagem de formato "inteiro de 1 a 31"; 1 e 31 aceitos; vazio, decimal ("3.5"), sinal e texto não numérico rejeitados.
    - Apelido e banco: vazio, só espaços e 51 caracteres rejeitados; 50 caracteres e valor com espaços nas extremidades aceitos e devolvidos sem trim; mensagem contém o valor recebido e "texto não vazio de 1 a 50 caracteres".
    - Vários campos inválidos geram um erro por campo, na ordem apelido, banco, fechamento, vencimento.
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.9, 2.10, 10.2, 10.3_

  - [x] 4.2 Escrever teste de propriedade da análise de dia
    - Arquivo `tests/ui/test_card_validation_properties.py`, com `from ui.viewmodels.card_validation import parse_day` no topo.
    - **Property 3: Análise do dia de fechamento e de vencimento**
    - Para toda string, `parse_day` devolve inteiro se e somente se `raw.strip()` é só dígitos ASCII entre 1 e 31; o gerador inclui 0, 1, 31 e 32.
    - **Validates: Requirements 2.3, 2.4, 2.5, 2.6**

  - [x] 4.3 Escrever teste de propriedade da validação de texto
    - Mesmo arquivo da 4.2.
    - **Property 5: Validação de texto (apelido e banco)**
    - Aceita se e somente se `1 <= len(raw.strip()) <= 50`; erro contém o valor recebido e o formato esperado.
    - **Validates: Requirements 2.1, 2.2**

  - [x] 4.4 Escrever `tests/ui/test_card_management_vm.py` (exemplos, SQLite real)
    - Primeira linha de import: `from ui.viewmodels.card_management import CardManagementViewModel, CardLoadError` e `from ui.dto import CardFormValues, CardRow, CardOperationResult`.
    - Criar: grava `payment_method` (`type='card'`, `name` = apelido) e `card` em uma unidade de trabalho; trim de apelido e banco; persiste os quatro valores idênticos.
    - Editar: atualiza cartão e `name` da forma de pagamento; mantendo o mesmo apelido não conta como duplicidade e não altera o `name`; mudança só de caixa atualiza o nome; gastos vinculados permanecem inalterados; id inexistente devolve mensagem com o id.
    - Excluir: remove cartão e forma de pagamento quando não há gastos; id inexistente devolve mensagem com o id.
    - Validação de todos os campos (0/1/31/32, vazio, só espaços, 51 caracteres): rejeitada sem alterar o banco (snapshot antes e depois).
    - Duplicidade de apelido case-insensitive na criação e na edição: mensagem "Já existe uma forma de pagamento com o apelido '<valor>'." e nenhum registro novo (Req 10.8).
    - Rollback sem `payment_method` órfã: criar `TRIGGER ... BEFORE INSERT ON card ... RAISE(ABORT, ...)` no banco de teste e conferir que `payment_method` e `card` mantêm a contagem anterior; triggers equivalentes para edição (`BEFORE UPDATE ON card`) e exclusão (`BEFORE DELETE ON payment_method`); remover o trigger ao final (Req 10.7).
    - Exclusão bloqueada com 1 e com n gastos vinculados: mensagem com apelido e quantidade; cartão, forma de pagamento e gastos permanecem (Req 10.9).
    - `list_cards`: vazio, ordenado por apelido sem distinção de caixa; `CardLoadError` com mensagem "Não foi possível carregar os cartões." usando `session_factory` de um banco sem migração.
    - _Requirements: 1.3, 1.5, 2.7, 2.9, 3.1, 3.2, 3.3, 3.5, 3.6, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 4.9, 5.3, 5.5, 5.6, 5.7, 10.1, 10.7, 10.8, 10.9_

  - [x] 4.5 Escrever teste de propriedade da listagem completa e ordenada
    - Arquivo `tests/ui/test_card_management_vm_properties.py`, com `from ui.viewmodels.card_management import CardManagementViewModel` no topo; cada exemplo começa com `reset_card_tables` e usa `suppress_health_check=[HealthCheck.function_scoped_fixture]`.
    - **Property 2: Listagem completa e ordenada**
    - **Validates: Requirements 1.1, 1.3, 6.11**

  - [x] 4.6 Escrever teste de propriedade de um erro por campo e banco intacto
    - Mesmo arquivo da 4.5.
    - **Property 6: Um erro por campo inválido e banco intacto**
    - **Validates: Requirements 2.7, 2.10, 3.6, 4.7**

  - [x] 4.7 Escrever teste de propriedade do trim na gravação
    - Mesmo arquivo da 4.5.
    - **Property 7: Trim na gravação**
    - **Validates: Requirements 2.9, 3.1**

  - [x] 4.8 Escrever teste de propriedade da criação consistente
    - Mesmo arquivo da 4.5; confere também `ReferenceDataViewModel.payment_methods()` e `cards()`.
    - **Property 8: Criação grava forma de pagamento e cartão consistentes**
    - **Validates: Requirements 3.1, 8.1**

  - [x] 4.9 Escrever teste de propriedade da duplicidade de apelido
    - Mesmo arquivo da 4.5; variações por `swapcase`, `upper`, `lower` e espaços laterais.
    - **Property 9: Duplicidade de apelido sem distinção de caixa**
    - **Validates: Requirements 3.3, 4.4**

  - [x] 4.10 Escrever teste de propriedade da edição
    - Mesmo arquivo da 4.5; inclui edição que mantém o apelido e gastos vinculados semeados.
    - **Property 10: Edição atualiza o cartão e a forma de pagamento sem tocar nos gastos**
    - **Validates: Requirements 4.2, 4.3, 4.5, 4.9, 6.1, 6.6, 8.5, 8.7**

  - [x] 4.11 Escrever teste de propriedade da exclusão sem gastos
    - Mesmo arquivo da 4.5.
    - **Property 11: Exclusão de cartão sem gastos**
    - **Validates: Requirements 5.3, 6.4, 6.9, 8.6**

  - [x] 4.12 Escrever teste de propriedade da exclusão bloqueada
    - Mesmo arquivo da 4.5.
    - **Property 12: Exclusão bloqueada por gastos vinculados**
    - **Validates: Requirements 5.6**

  - [x] 4.13 Escrever teste de propriedade de identificadores inexistentes
    - Mesmo arquivo da 4.5; cobre também `CardRepository` e `PaymentMethodRepository` (`RecordNotFoundError` com o id no texto).
    - **Property 13: Identificadores inexistentes**
    - **Validates: Requirements 4.6, 5.7, 6.2, 6.5, 6.7, 6.10**

- [x] 5. FASE RED: testes das views, integração e isolamento (somente testes)
  - [x] 5.1 Escrever `tests/ui/test_card_form_dialog.py` (qt_app offscreen)
    - Primeira linha de import: `from ui.windows.card_form_dialog import CardFormDialog`.
    - Rótulos exatos e na ordem "Apelido", "Banco", "Dia de fechamento", "Dia de vencimento" em `QFormLayout`.
    - Valores inválidos mantêm o diálogo aberto, preservam todos os campos e mostram a mensagem pt-BR em `error_label`; falha de persistência (trigger) também preserva os valores.
    - Sucesso aceita o diálogo (`Accepted`) e persiste; modo edição abre preenchido com os valores atuais.
    - Fonte mínima de 12pt em todos os widgets; nenhuma regra de validação na view (a validação vem do viewmodel).
    - _Requirements: 2.8, 3.2, 3.4, 4.1, 9.1, 9.2, 9.3, 9.4, 9.6_

  - [x] 5.2 Escrever `tests/ui/test_cards_dialog.py` (qt_app offscreen)
    - Primeira linha de import: `from ui.windows.cards_dialog import CardsDialog`.
    - Linhas por cartão ordenadas por apelido; 0 linhas com "Novo cartão" habilitado; recarga após criar, editar e excluir sem reabrir.
    - "Editar" e "Excluir" desabilitados sem seleção e após excluir (seleção limpa).
    - Confirmação de exclusão em pt-BR com o apelido, "Confirmar"/"Cancelar" conduzida por `QTimer.singleShot(0, ...)` sobre `QApplication.activeModalWidget()`; recusa mantém cartão, forma de pagamento e seleção.
    - Falha de leitura mantém linhas anteriores, mostra mensagem de erro e mantém "Novo cartão" habilitado.
    - Textos em pt-BR e fonte mínima de 12pt.
    - _Requirements: 1.1, 1.2, 1.4, 1.5, 5.1, 5.2, 5.4, 5.8, 9.1, 9.3_

  - [x] 5.3 Escrever `tests/ui/test_card_reference_integration.py` com o `ExpenseDialog` real
    - Primeira linha de import: `from ui.viewmodels.card_management import CardManagementViewModel`.
    - Cartão criado aparece exatamente uma vez no combo "Forma de pagamento" (Req 10.4).
    - Selecionar o cartão revela o seletor crédito/débito; selecionar forma que não é cartão o oculta (Req 10.5).
    - Com crédito selecionado, o preview usa o `due_day` do cartão; edição do `due_day` reflete o novo valor; débito oculta o preview (Req 10.6).
    - Edição do apelido mostra o novo e omite o antigo; exclusão remove a opção; sem cartões o combo mostra só as formas que não são cartão, sem erro.
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7, 8.8, 10.4, 10.5, 10.6_

  - [x] 5.4 Escrever `tests/ui/test_main_window_cards.py` com 1 única fake class
    - Primeira linha de import: `from ui.windows.main_window import _CardsDialogFactory`.
    - Definir exatamente 1 fake class nomeada, `FakeCardsDialog` (com `exec_calls`, resultado configurável e erro opcional), usada só como retorno de `cards_dialog_factory`. O caso "factory lança exceção" usa função local; a contagem de chamadas da factory usa lista local (Req 10.11).
    - Botão "Cartões" visível, habilitado e imediatamente à direita de "Lançar gasto".
    - Acionar o botão chama a factory 1 vez e `exec` 1 vez; recarrega a tabela do período 1 vez, mantendo o período, tanto com diálogo aceito quanto rejeitado.
    - Exceção na factory e exceção em `exec`: janela continua utilizável, tabela inalterada, mensagem na status bar.
    - Sem `cards_dialog_factory`, é construído um `CardsDialog` real com `session_factory` e parent igual à janela.
    - "Cartões" não chama `dialog_factory` e "Lançar gasto" não chama `cards_dialog_factory`.
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 10.11_

  - [x] 5.5 Escrever `tests/ui/test_card_viewmodel_isolation.py` e o guard do Req 8.9
    - Primeira linha de import: `from ui.viewmodels import card_management, card_validation`.
    - Ler `tests/ui/test_viewmodel_isolation.py` por inteiro e REUTILIZAR a varredura (importar o helper, sem editar o arquivo existente): `card_management.py` e `card_validation.py` não importam Qt, `db.models`, `sqlalchemy.exc` nem usam `.query(`; só `sqlalchemy.orm.Session`/`sessionmaker`.
    - Guard de que `expense_dialog.py`, `_expense_dialog_build.py` (ou equivalente) e `expense_form.py`, além de `compute_visibility`, ficam inalterados: registrar o comando `git diff --exit-code -- <arquivos>` a ser rodado nos checkpoints e na tarefa 11.3 (verificação de comportamento por git, não por pytest).
    - _Requirements: 8.9, 9.5_

- [x] 6. Checkpoint RED
  - Rodar `uv run pytest` na raiz e confirmar que (a) 100% dos testes novos obrigatórios falham com `ImportError` ou `AttributeError` (não por sintaxe nem por setup) e (b) 100% dos testes existentes continuam verdes e na mesma contagem da tarefa 2.1.
  - Confirmar com `git status` que nenhum arquivo de produção da feature foi criado ou alterado (Req 10.13) e que `.kiro/steering/tdd-workflow.md` só teve adições.
  - Se algum teste novo falhar por `TypeError`, erro de sintaxe ou de setup, voltar e corrigir o teste antes de seguir para a fase GREEN.
  - Este é o primeiro checkpoint com testes novos e não pode ser pulado. Perguntar ao usuário se surgirem dúvidas.
  - _Requirements: 10.12, 10.13, 10.16_

- [x] 7. FASE GREEN: repositories e exceções de domínio
  - [x] 7.1 Criar `packages/db/src/db/repositories/errors.py` e exportar
    - Implementar `RecordNotFoundError`, `InvalidRecordValueError`, `DuplicatePaymentMethodNameError` e `PaymentMethodInUseError` conforme o design, com mensagens contendo o valor ofensivo e o formato esperado.
    - Exportar as exceções e `CARD_DAY_MIN`/`CARD_DAY_MAX`/`PAYMENT_METHOD_NAME_MAX_LENGTH` em `db/repositories/__init__.py`, sem remover nenhum export existente.
    - _Requirements: 6.2, 6.3, 6.5, 6.7, 6.8, 6.10_

  - [x] 7.2 Estender `PaymentMethodRepository`
    - Adicionar `update_name` (valida valor, depois existência, depois `flush`; `IntegrityError` vira `DuplicatePaymentMethodNameError`), `delete` (`IntegrityError` vira `PaymentMethodInUseError`) e `find_id_by_name_casefold` (compara `str.casefold()` em Python).
    - Manter `add` e `list_all` intactos. Funções curtas (4 a 20 linhas).
    - Objetivo: testes da 3.2, 3.7 e partes da 4.13 passam.
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.13, 3.3_

  - [x] 7.3 Estender `CardRepository`
    - Adicionar `CARD_DAY_MIN`/`CARD_DAY_MAX`, `update` (valida dias antes de tocar o banco; `RecordNotFoundError` quando `id` é `None` ou inexistente), `delete` (apenas a linha de `card`) e `list_all_full` (reaproveita `model_to_card`).
    - Manter `add`, `get`, `list_all` e `get_by_payment_method` intactos.
    - Objetivo: testes da 3.3, 3.5 e 3.6 passam.
    - _Requirements: 6.6, 6.7, 6.8, 6.9, 6.10, 6.11, 6.12, 6.13_

  - [x] 7.4 Adicionar `ExpenseRepository.count_by_payment_method`
    - Implementar a contagem de gastos por forma de pagamento (0 quando não há).
    - Objetivo: testes da 3.4 passam.
    - _Requirements: 5.6_

- [x] 8. FASE GREEN: DTOs, validação e viewmodel
  - [x] 8.1 Adicionar os DTOs de cartão em `packages/ui/src/ui/dto.py`
    - `CardRow`, `CardFormValues`, `CardFieldName`, `CardFieldError` e `CardOperationResult` (com a propriedade `messages`), todos `frozen`, sem Qt e sem SQLAlchemy. Preservar os DTOs existentes.
    - _Requirements: 1.3, 2.1, 2.10, 9.5_

  - [x] 8.2 Criar `packages/ui/src/ui/viewmodels/card_validation.py`
    - `NICKNAME_MAX_LENGTH`, `BANK_MAX_LENGTH`, `ValidatedCard`, `parse_day` (`re.fullmatch` de dígitos ASCII antes de `int`), `validate_text_field` e `validate_card_form` (um erro por campo, na ordem do formulário, mensagens pt-BR do design).
    - Importar os limites de dia de `db.repositories` (fonte única).
    - Objetivo: testes da 4.1, 4.2 e 4.3 passam.
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.9, 2.10_

  - [x] 8.3 Criar `packages/ui/src/ui/viewmodels/card_management.py`
    - `CardLoadError`, `CardHasExpensesError` (privada) e `CardManagementViewModel` com `list_cards`, `create`, `update` e `delete`; helpers `_execute` (único ponto que captura exceções, mapeamento na ordem do design e log JSON), `_create_in`, `_update_in`, `_delete_in` e `_ensure_nickname_free`.
    - Validar antes de abrir transação; usar `ui.unit_of_work.unit_of_work`; sem import de Qt, `db.models` ou `sqlalchemy.exc`.
    - Objetivo: testes da 4.4 a 4.13 e 5.5 (parte do viewmodel) passam.
    - _Requirements: 1.3, 1.5, 2.7, 3.1, 3.2, 3.3, 4.2, 4.3, 4.4, 4.5, 4.6, 4.8, 4.9, 5.3, 5.5, 5.6, 5.7, 9.5_

- [x] 9. FASE GREEN: views e janela principal
  - [x] 9.1 Criar `ui/windows/_card_style.py` e `ui/windows/card_form_dialog.py`
    - `apply_minimum_font` (12pt) e `CardFormDialog` com `QFormLayout`, quatro `QLineEdit`, `error_label` e botões "OK"/"Cancelar"; `on_accept` delega a `create`/`update` e só chama `accept()` quando `ok`; nenhuma regra de validação na view.
    - Objetivo: testes da 5.1 passam.
    - _Requirements: 2.8, 3.2, 3.4, 4.1, 9.1, 9.2, 9.3, 9.4, 9.6_

  - [x] 9.2 Criar `ui/windows/cards_dialog.py`
    - `CardsDialog` com tabela (Apelido, Banco, Fechamento, Vencimento), botões "Novo cartão", "Editar", "Excluir" e "Fechar", `status_label`, `reload`, `selected_card`, `_update_action_buttons`, `_confirm_delete` (padrão Cancelar) e `_open_form`.
    - Recarga que falha preserva a tabela; "Novo cartão" nunca é desabilitado.
    - Objetivo: testes da 5.2 e 5.3 passam.
    - _Requirements: 1.1, 1.2, 1.4, 1.5, 5.1, 5.2, 5.4, 5.8, 9.1, 9.3_

  - [x] 9.3 Alterar `ui/windows/main_window.py`
    - Adicionar `_CardsDialogFactory`, parâmetro `cards_dialog_factory` (depois de `dialog_factory`, default `None`), `cards_button` "Cartões", `_build_button_bar` (barra horizontal com "Lançar gasto", "Cartões" e stretch), `_default_cards_dialog_factory`, `_open_cards_dialog` (`try/except Exception`; recarrega só sem exceção) e `_report_cards_dialog_failure` (log JSON e aviso na status bar).
    - Não alterar o comportamento de "Lançar gasto" nem `_default_dialog_factory`.
    - Objetivo: testes da 5.4 passam.
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7_

- [x] 10. Checkpoint GREEN
  - Rodar `uv run pytest` na raiz e confirmar 0 falhas e 0 erros na suíte inteira (testes existentes e novos) e que a contagem de testes é igual ou maior que a da tarefa 2.1.
  - Rodar o guard do Req 8.9: `git diff --exit-code -- packages/ui/src/ui/windows/expense_dialog.py packages/ui/src/ui/windows/_expense_dialog_build.py packages/ui/src/ui/viewmodels/expense_form.py` deve sair com código 0.
  - Regra "skip-redundant-test-checkpoints": pode ser pulado somente se a tarefa 9.3 (última executada) tiver rodado a suíte inteira com sucesso e nenhum arquivo tiver mudado depois; caso contrário, executar normalmente. Perguntar ao usuário se surgirem dúvidas.
  - _Requirements: 8.9, 10.14, 10.15, 10.16_

- [x] 11. Versionamento, readme e verificação final
  - [x] 11.1 Bump MINOR dos pacotes e `uv sync`
    - Antes de alterar, ler as versões atuais em todos os arquivos que as declaram (`pyproject.toml` de cada pacote, `__version__`, `grep` pela string da versão). Se `db` não estiver em 0.4.0, `ui` em 0.6.0 ou `desktop` em 0.2.0, interromper o bump daquele pacote e reportar a divergência sem alterar arquivos (Req 12.7).
    - `db` 0.4.0 → 0.5.0, `ui` 0.6.0 → 0.7.0, `desktop` 0.2.0 → 0.3.0; `core` permanece inalterado (Req 12.4).
    - Executar `uv sync`; se sair com código diferente de 0, preservar as versões já alteradas, reportar a falha e não commitar um `uv.lock` desatualizado (Req 12.6). Garantir que `uv.lock` reflita as novas versões.
    - _Requirements: 12.1, 12.2, 12.3, 12.4, 12.5, 12.6, 12.7_

  - [x] 11.2 Atualizar `readme.md`
    - Ler o arquivo inteiro e apenas acrescentar/ajustar a documentação do cadastro de cartões (botão "Cartões", criar/editar/excluir, regras de validação e de exclusão bloqueada) e as novas versões, preservando o conteúdo existente.
    - _Requirements: 3.1, 4.2, 5.3, 5.6, 12.1, 12.2, 12.3_

  - [x] 11.3 Verificação final
    - Rodar `uv run pytest` na raiz (suíte inteira, código de saída 0) e o guard `git diff --exit-code` do Req 8.9.
    - Confirmar que nenhum teste existente foi apagado, comentado ou enfraquecido: `git diff --stat -- tests` deve mostrar apenas arquivos novos e nenhuma linha removida em testes existentes (`git diff -- tests | findstr /B "-"` sem remoções de asserções) e a contagem de testes é maior ou igual à da tarefa 2.1.
    - Não commitar sem o usuário pedir. Se houver commit, o título é em inglês e termina com ` - AI Generated`, e inclui o `uv.lock` atualizado.
    - _Requirements: 8.9, 10.14, 10.15, 10.16, 10.17, 12.5_

## Notes

- Tarefas marcadas com `*` são opcionais (testes de propriedade com Hypothesis) e podem ser puladas para um MVP mais rápido. Os testes de exemplo que cobrem os requisitos 10.1 a 10.9 (tarefas 4.1, 4.4 e 5.3) são obrigatórios.
- Cada propriedade do design tem sua própria sub-tarefa e referencia o número da propriedade e os requisitos validados.
- Os testes de propriedade ficam em arquivos `*_properties.py` separados dos testes de exemplo da design table para evitar conflitos entre sub-tarefas obrigatórias e opcionais.
- O Req 9.5 é interpretado como importação **direta** (ver "Ponto de atenção" do design); a varredura da tarefa 5.5 aplica essa interpretação.
- O checkpoint RED (6) e o primeiro checkpoint (2.1) nunca são pulados; o GREEN (10) só pode ser pulado conforme a regra "skip-redundant-test-checkpoints".

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["2.1"] },
    { "id": 2, "tasks": ["3.1"] },
    { "id": 3, "tasks": ["3.2", "3.3", "3.4", "4.1", "4.4", "5.1", "5.2", "5.3", "5.4", "5.5"] },
    { "id": 4, "tasks": ["3.5", "3.7", "4.2", "4.5"] },
    { "id": 5, "tasks": ["3.6", "4.3", "4.6"] },
    { "id": 6, "tasks": ["4.7"] },
    { "id": 7, "tasks": ["4.8"] },
    { "id": 8, "tasks": ["4.9"] },
    { "id": 9, "tasks": ["4.10"] },
    { "id": 10, "tasks": ["4.11"] },
    { "id": 11, "tasks": ["4.12"] },
    { "id": 12, "tasks": ["4.13"] },
    { "id": 13, "tasks": ["7.1", "8.1"] },
    { "id": 14, "tasks": ["7.2", "7.3", "7.4"] },
    { "id": 15, "tasks": ["8.2"] },
    { "id": 16, "tasks": ["8.3"] },
    { "id": 17, "tasks": ["9.1"] },
    { "id": 18, "tasks": ["9.2"] },
    { "id": 19, "tasks": ["9.3"] },
    { "id": 20, "tasks": ["11.1", "11.2"] },
    { "id": 21, "tasks": ["11.3"] }
  ]
}
```
