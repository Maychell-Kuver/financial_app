# Implementation Plan: Cadastro de Pessoas (person-registration)

## Overview

Plano em TDD estrito: primeiro a suíte completa da feature (RED), depois a implementação por camada (GREEN), versionamento e verificação final. A linguagem é Python, e todo comando usa `uv run`. Nenhum teste existente pode ser apagado, comentado ou enfraquecido. Os testes de propriedade (Hypothesis) e a cobertura de testes não são opcionais neste projeto.

## Tasks

- [x] 1. Suíte completa de testes (RED) e checkpoint
  - [x] 1.1 Confirmar a suíte atual verde antes de qualquer alteração
    - Rodar `uv run pytest` na raiz e registrar o resultado
    - Se algo falhar, parar e corrigir a causa antes de seguir
    - _Requirements: 9.1, 9.4_

  - [x] 1.2 Escrever os testes do núcleo (`core`)
    - Criar `tests/core/test_person_domain.py` (construção, `PersonType`, imutabilidade)
    - Criar `tests/core/test_person_pay.py` com exemplos 2.6 e 2.7 e os testes de propriedade com Hypothesis (`max_examples` ≥ 100, tag `# Feature: person-registration, Property N`)
    - **Property 1: Fórmulas exatas de pagamento**
    - **Property 2: Invariante do salário líquido**
    - **Property 3: Idempotência do cálculo**
    - **Property 4: Entradas inválidas do cálculo são rejeitadas**
    - **Validates: Requirements 1.9, 2.1–2.11**

  - [x] 1.3 Escrever os testes do formatador exato
    - Criar `tests/ui/test_exact_formatting.py` com exemplos 3.3 a 3.7, regressão de `centavos_to_reais_str` e propriedades
    - **Property 5: Formato do formatador exato**
    - **Property 6: Round-trip do formatador**
    - **Property 7: Valores não finitos ou de tipo errado são rejeitados**
    - **Validates: Requirements 3.1–3.11**

  - [x] 1.4 Escrever os testes de banco (migration 005 e repositório)
    - Criar `tests/db/test_migration_005.py`: schema, defaults, CHECK, downgrade, falha atômica, contagens de `person` e `expense`
    - Criar `tests/db/test_person_repository.py`: métodos legados (`add`, `get`, `list_all`, `list_with_ids`), `add_person`, `update_person`, `get_person`, `list_people`, `list_active_by_type`, `set_active`, `name_exists`, `RecordNotFoundError`
    - **Property 8: Round-trip do repositório**
    - **Property 9: CHECK do tipo rejeita valores inválidos**
    - **Property 10: Migration 005 preserva dados**
    - **Validates: Requirements 1.1–1.11**

  - [x] 1.5 Escrever os testes de validação e do view model
    - Criar `tests/ui/person_support.py` (reset, seed, snapshot) seguindo `card_support.py`, com fakes nomeados
    - Criar `tests/ui/test_person_validation.py` e `tests/ui/test_person_management.py` (create, update, deactivate, reactivate, falha com rollback, ausência de método de exclusão)
    - **Property 11: Entradas inválidas do formulário são rejeitadas sem alterar dados**
    - **Property 12: Edição do próprio nome é aceita**
    - **Property 13: Linhas da lista refletem as pessoas**
    - **Property 14: Desativação não altera gastos**
    - **Validates: Requirements 4.1–4.10, 6.3, 6.8–6.11, 7.5**

  - [x] 1.6 Escrever os testes de UI (formulário, lista e janela principal)
    - Criar `tests/ui/test_person_form_dialog.py`: campos iniciais, visibilidade de dízimo e oferta, recálculo, percentual inválido, erro mantém o diálogo aberto, edição preenche os campos
    - Criar `tests/ui/test_people_dialog.py`: lista, vazio, habilitação dos botões, confirmação, cancelar, reativar sem confirmação, sem botão de excluir
    - Criar `tests/ui/test_main_window_people.py`: botão "Pessoas" após "Cartões", abertura, falha com log JSON e `statusBar`, `test_main_window_cards` inalterado
    - _Requirements: 5.1–5.11, 6.1–6.13_

  - [x] 1.7 Escrever os testes de integração com gastos
    - Criar `tests/ui/test_references_people.py` (combos vazios, filtros, lookup completo)
    - Criar `tests/ui/test_expense_form_people.py` (devedor descartado ao trocar categoria, lista de parcelas mostra nome de inativa, rejeição de dono/devedor inválido)
    - **Property 15: Filtros dos combos de dono e devedor**
    - **Property 16: Lookup de nomes inclui inativas**
    - **Property 17: Salvamento rejeita dono ou devedor inválido**
    - **Validates: Requirements 7.1–7.7**

  - [x] 1.8 Escrever o teste de versões
    - Criar `tests/test_versions.py` verificando core 0.4.0, db 0.7.0, ui 0.9.0, desktop 0.4.0 e `__version__` de `apps/desktop/src/desktop/__init__.py`
    - _Requirements: 8.1_

  - [x] 1.9 Checkpoint RED: rodar `uv run pytest`
    - Confirmar que os testes novos falham pelo motivo certo (import inexistente ou asserção não satisfeita), e não por erro de digitação ou setup quebrado
    - Confirmar que todos os testes antigos continuam verdes
    - Nenhum código de produção pode ser escrito antes deste passo
    - _Requirements: 9.1, 9.2, 9.4, 9.5_

- [x] 2. Domínio, cálculo de pagamento e formatador exato (GREEN)
  - [x] 2.1 Implementar `core/domain/person.py`
    - `PersonType` e `Person` (dataclass frozen) com docstring e exemplo
    - Exportar em `core.domain`
    - _Requirements: 1.9_

  - [x] 2.2 Implementar `core/services/person_pay.py`
    - `PersonPay`, `InvalidPayInputError` e `calculate_pay` com `Decimal`, sem float e sem arredondamento
    - Mensagens de erro com campo, valor recebido e valor esperado
    - _Requirements: 2.1–2.11_
    - Properties: 1, 2, 3, 4

  - [x] 2.3 Implementar `exact_centavos_to_reais_str` em `ui/formatting.py`
    - Manter `centavos_to_reais_str` e `reais_str_to_centavos` intocadas
    - Validar `Decimal` finito, com `ValueError` contendo o valor recebido
    - _Requirements: 3.1–3.11_
    - Properties: 5, 6, 7

- [x] 3. Checkpoint - Ensure all tests pass
  - Rodar `uv run pytest`: os testes de domínio, cálculo e formatador devem passar e os testes antigos continuam verdes.
  - Ensure all tests pass, ask the user if questions arise.

- [x] 4. Migration 005, ORM, mapper e PersonRepository (GREEN)
  - [x] 4.1 Criar a migration 005
    - `revision = "005"`, `down_revision = "004"`, em `packages/db/src/db/migrations/versions/`
    - `upgrade` com `batch_alter_table`, `server_default` e CHECK `ck_person_type`
    - `downgrade` preservando `id`, `name` e as FKs de `expense`
    - Falha deve desfazer tudo e propagar o erro
    - _Requirements: 1.1–1.8_
    - Properties: 9, 10

  - [x] 4.2 Estender o model `Person` e os mappers
    - Adicionar as colunas novas ao model, sem colunas de dízimo, oferta ou líquido
    - Criar `person_to_model` e `model_to_person` em `_mappers.py`
    - _Requirements: 1.9, 1.11_
    - Property: 8

  - [x] 4.3 Estender o `PersonRepository`
    - Manter `add`, `get`, `list_all` e `list_with_ids` sem mudança
    - Adicionar `add_person`, `update_person`, `get_person`, `list_people`, `list_active_by_type`, `set_active` e `name_exists`
    - Traduzir `IntegrityError` do CHECK para `InvalidRecordValueError`
    - _Requirements: 1.4, 1.10, 1.11, 4.3, 4.9, 6.8, 6.9_
    - Properties: 8, 9

- [x] 5. Checkpoint - Ensure all tests pass
  - Rodar `uv run pytest`: migration e repositório verdes, testes antigos de `PersonRepository` e de migrations inalterados.
  - Ensure all tests pass, ask the user if questions arise.

- [x] 6. Validação, DTOs e PersonManagementViewModel (GREEN)
  - [x] 6.1 Adicionar os DTOs de pessoa em `ui/dto.py`
    - `PersonRow`, `PersonFormValues`, `PersonFieldError` e `PersonOperationResult`
    - _Requirements: 4.1–4.10, 6.3_

  - [x] 6.2 Implementar `ui/viewmodels/person_validation.py`
    - `validate_person_form` com funções pequenas por regra (`_check_name`, `_check_money`, `_check_percent`, `_check_net`)
    - Mensagens em pt-BR com valor recebido e formato esperado
    - _Requirements: 4.1–4.10_
    - Properties: 11, 12

  - [x] 6.3 Implementar `ui/viewmodels/person_management.py`
    - `PersonManagementViewModel` com `list_rows`, `get_form_values`, `create`, `update`, `deactivate`, `reactivate`
    - `_execute` único com rollback, log JSON e mensagem pt-BR; sem método de exclusão
    - _Requirements: 4.x, 5.9–5.11, 6.3, 6.8–6.11_
    - Properties: 11, 12, 13, 14

- [x] 7. Checkpoint - Ensure all tests pass
  - Rodar `uv run pytest`: validação e view model verdes.
  - Ensure all tests pass, ask the user if questions arise.

- [x] 8. Diálogos de formulário e lista (GREEN)
  - [x] 8.1 Implementar `ui/windows/person_form_dialog.py`
    - Campos, rótulos de dízimo e oferta, líquido somente leitura e `_recalculate` em até 200 ms
    - Percentual inválido mantém o último valor válido; erro de validação ou gravação mantém o diálogo aberto com os valores preservados
    - _Requirements: 5.1–5.11_

  - [x] 8.2 Implementar `ui/windows/people_dialog.py`
    - Tabela com Nome, Tipo, Situação e Salário líquido, mensagem de lista vazia e botões Cadastrar, Editar, Desativar, Reativar e Fechar
    - Confirmação ao desativar, nenhuma ação de exclusão, falhas com mensagem pt-BR e log JSON
    - _Requirements: 6.3–6.11_

- [x] 9. Botão "Pessoas" na MainWindow (GREEN)
  - [x] 9.1 Adicionar o botão e a fábrica do diálogo em `ui/windows/main_window.py`
    - `people_button` logo após `cards_button`, `PeopleDialogFactory` injetável e `_open_people_dialog`
    - `_report_people_dialog_failure` com log JSON e `statusBar`, sem fechar a janela
    - Recarregar referências após fechar o diálogo; `test_main_window_cards` segue válido
    - _Requirements: 6.1, 6.2, 6.12, 6.13_

- [x] 10. Integração com lançamento de gastos (GREEN)
  - [x] 10.1 Filtrar os combos em `ReferenceDataViewModel`
    - `owners` (Membros ativos), `debtors` (Devedores ativos), `people` mantido por compatibilidade e `all_people_lookup`
    - _Requirements: 7.1, 7.2, 7.3, 7.4_
    - Properties: 15, 16

  - [x] 10.2 Usar o lookup completo na lista de parcelas da MainWindow
    - `_build_ref_lookup` passa a usar a lista completa, mostrando o nome de pessoas inativas
    - _Requirements: 7.4_
    - Property: 16

  - [x] 10.3 Validar dono e devedor no `ExpenseFormViewModel` e ligar os combos no `ExpenseDialog`
    - Dono deve estar em `owners` e devedor (quando exigido) em `debtors`, senão erro de campo em pt-BR sem gravar
    - Descartar `debtor_id` quando a categoria deixa de exigir devedor
    - _Requirements: 7.1, 7.2, 7.5, 7.6, 7.7_
    - Property: 17

- [x] 11. Checkpoint - Ensure all tests pass
  - Rodar `uv run pytest`: toda a UI e a integração com gastos verdes.
  - Ensure all tests pass, ask the user if questions arise.

- [x] 12. Versionamento
  - [x] 12.1 Atualizar as versões
    - Ler cada arquivo antes de editar; core 0.3.1 → 0.4.0, db 0.6.1 → 0.7.0, ui 0.8.1 → 0.9.0, desktop 0.3.2 → 0.4.0 nos quatro `pyproject.toml`
    - Atualizar `__version__` em `apps/desktop/src/desktop/__init__.py` e demais declarações encontradas por grep da versão antiga
    - _Requirements: 8.1_

  - [x] 12.2 Rodar `uv sync` e conferir o `uv.lock`
    - Garantir que o `uv.lock` reflete as novas versões, para entrar no mesmo commit
    - _Requirements: 8.2_

- [x] 13. Verificação final
  - [x] 13.1 Rodar a suíte inteira com `uv run pytest`
    - Todos os testes novos e antigos verdes
    - Conferir que nenhum teste existente foi apagado, comentado ou enfraquecido (`git diff` nos arquivos de teste antigos)
    - Se algum ajuste de setup em teste existente for necessário, declarar o que mudou e que nenhuma asserção foi tocada
    - _Requirements: 9.3, 9.4_

## Notes

- Nenhuma task de teste é opcional: o TDD é obrigatório neste projeto, e por isso nenhum item leva o sufixo `*`.
- A task 1 inteira (suíte RED) vem antes de qualquer código de produção; checkpoints seguintes só rodam `uv run pytest`.
- Todo comando Python passa por `uv run`.
- Cada propriedade do design é implementada por um único teste Hypothesis com `max_examples` ≥ 100.
- Commits devem terminar o título com ` - AI Generated` e incluir o `uv.lock` junto da mudança de versão.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2", "1.3", "1.4", "1.5", "1.6", "1.7", "1.8"] },
    { "id": 2, "tasks": ["1.9"] },
    { "id": 3, "tasks": ["2.1"] },
    { "id": 4, "tasks": ["2.2", "2.3", "4.1"] },
    { "id": 5, "tasks": ["4.2"] },
    { "id": 6, "tasks": ["4.3"] },
    { "id": 7, "tasks": ["6.1"] },
    { "id": 8, "tasks": ["6.2"] },
    { "id": 9, "tasks": ["6.3"] },
    { "id": 10, "tasks": ["8.1"] },
    { "id": 11, "tasks": ["8.2"] },
    { "id": 12, "tasks": ["9.1"] },
    { "id": 13, "tasks": ["10.1"] },
    { "id": 14, "tasks": ["10.2"] },
    { "id": 15, "tasks": ["10.3"] },
    { "id": 16, "tasks": ["12.1"] },
    { "id": 17, "tasks": ["12.2"] },
    { "id": 18, "tasks": ["13.1"] }
  ]
}
```
