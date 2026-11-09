# Implementation Plan

> Fluxo TDD obrigatório (`.kiro/steering/tdd-workflow.md`): para cada bloco, **escreva os testes
> primeiro e confirme que falham pelo motivo certo (red)**, depois implemente até ficarem verdes
> (green). Rode `uv run pytest` e confirme a suíte verde **antes** de começar a primeira task.
> Não apague nem enfraqueça testes existentes.

- [x] 1. Esqueleto do pacote `ui` e wiring no workspace
  - Criar `packages/ui/pyproject.toml` (name `ui`, `requires-python >=3.13`, deps `core`, `db`,
    `PySide6>=6.7`, `[tool.uv.sources]` core/db como workspace; `[tool.hatch.build.targets.wheel]`
    packages `src/ui`; versão `0.1.0`).
  - Criar a árvore `packages/ui/src/ui/` com `__init__.py` em `ui`, `viewmodels`, `widgets`,
    `windows`.
  - Atualizar o `pyproject.toml` raiz: adicionar `packages/ui` em
    `[tool.uv.workspace].members` e `packages/ui/src` em `[tool.pytest.ini_options].pythonpath`.
  - Criar `tests/ui/__init__.py` e `tests/ui/conftest.py` reusando os fixtures de
    `tests/db/conftest.py` (`db_url`, `migrated_engine`, `session`) + uma `session_factory`.
  - Rodar `uv sync` e `uv run pytest` (deve coletar `tests/ui/` sem `ImportError`).
  - _Requirements: 1.1, 1.2, 1.3, 1.5_

- [x] 2. (RED→GREEN) Módulo de formatação `ui/formatting.py`
  - Escrever `tests/ui/test_formatting.py` primeiro: `centavos_to_reais_str`,
    `reais_str_to_centavos`, `date_to_br`, `br_to_date`, incluindo erros com valor ofensor + formato.
  - Confirmar red (import inexistente), depois implementar `ui/formatting.py` até verde.
  - _Requirements: 10.3, 8.4_

- [x] 3. (RED→GREEN) Read helpers aditivos no pacote `db`
  - Escrever/estender `tests/db/` primeiro: `PersonRepository.list_with_ids`,
    `CategoryRepository.list_all`, `PaymentMethodRepository.list_all`,
    `CardRepository.list_all` e `CardRepository.get_by_payment_method`, afirmando shape e conteúdo
    contra o banco migrado; tabela vazia → `[]`.
  - Confirmar red, depois implementar os métodos **sem alterar** as assinaturas existentes.
  - Bump da versão de `packages/db` (MINOR) + `uv sync`.
  - _Requirements: 3.1, 3.2, 3.4_

- [x] 4. (RED→GREEN) DTOs de leitura `ui/dto.py`
  - Escrever `tests/ui/test_dto.py` mínimo (construção/imutabilidade dos frozen dataclasses
    usados pelos próximos viewmodels).
  - Implementar `ui/dto.py` (PersonRef, CategoryRef, PaymentMethodRef, CardRef, FieldVisibility,
    InstallmentPreview(+Line), ExpenseRow, ExpenseDraft, SaveResult).
  - _Requirements: 2.4, 3.3_

- [x] 5. (RED→GREEN) `ReferenceDataViewModel`
  - Escrever `tests/ui/test_references_vm.py` primeiro (usa fixture `session`): people/categories/
    payment_methods/cards retornam os DTOs certos a partir de dados semeados; vazio → `[]`.
  - Confirmar red, implementar `ui/viewmodels/references.py` até verde.
  - _Requirements: 3.3, 2.1, 2.2_

- [x] 6. (RED→GREEN) Visibilidade dinâmica de campos
  - Escrever `tests/ui/test_field_visibility.py` primeiro: matriz forma(card/não-card) ×
    categoria(requires_debtor T/F) → `FieldVisibility`.
  - Confirmar red, implementar `compute_visibility` em `ui/viewmodels/expense_form.py`.
  - _Requirements: 4.2, 4.3, 4.4, 4.5_

- [x] 7. (RED→GREEN) Preview de parcelas
  - Escrever `tests/ui/test_installment_preview.py` primeiro, cobrindo:
    - crédito set/2026, 12x, dia 10 → 1ª em 10/10/2026, 12ª em 10/09/2027 (aceitação nº1);
    - rateio de centavos (soma das parcelas == total, resto na 1ª);
    - boleto e pix/cash/débito usando os `due_date_for_*` para a 1ª;
    - casos inválidos → `InstallmentPreview(valid=False, summary=motivo)`.
  - Confirmar red, implementar `build_preview` + rotina de rateio em `expense_form.py`.
  - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_

- [x] 8. (RED→GREEN) Validação de rascunho de gasto
  - Escrever `tests/ui/test_expense_validate.py` primeiro: nome vazio, valor ≤ 0, parcelas < 1,
    ref_month fora de 1–12, data obrigatória ausente por forma de pagamento, split sem devedores.
    Cada erro traz valor ofensor em pt-BR.
  - Confirmar red, implementar `validate` em `expense_form.py`.
  - _Requirements: 10.2, 6.3_

- [x] 9. (RED→GREEN) Unit of Work transacional
  - Escrever `tests/ui/test_unit_of_work.py` primeiro: commit no caminho feliz; rollback quando o
    bloco levanta; sessão sempre fechada.
  - Confirmar red, implementar `ui/unit_of_work.py`.
  - _Requirements: 6.4, 6.3_

- [x] 10. (RED→GREEN) `save` sem split (persistência atômica)
  - Escrever `tests/ui/test_expense_save.py` primeiro (fixtures de `tests/db`): após `save` de um
    gasto válido, existem 1 Expense e N Installments; soma das parcelas == total; parcelas com os
    vencimentos do preview.
  - Confirmar red, implementar `ExpenseFormViewModel.save` (sem split) usando o UoW + repositories.
  - _Requirements: 6.1, 6.2, 6.4_

- [x] 11. (RED→GREEN) `save` com split (gastos irmãos)
  - Estender `tests/ui/test_expense_save.py`: split em N devedores → N+1 Expenses com mesmo
    `group_id`; soma dos `total_amount` == total original (resto no dono); cada irmão com suas
    parcelas.
  - Confirmar red, implementar o ramo de split em `save` via
    `core.services.expense_split.split_expense`.
  - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5_

- [x] 12. (RED→GREEN) Rollback em falha de persistência
  - Estender `tests/ui/test_expense_save.py`: injetar falha (ex.: repository stub que levanta no
    2º installment) e afirmar que nenhum Expense/Installment foi persistido.
  - Confirmar red, ajustar `save`/UoW se necessário até verde.
  - _Requirements: 6.3_

- [x] 13. (RED→GREEN) Listagem das parcelas do mês (db helpers + viewmodel)
  - Escrever `tests/db/` primeiro: `InstallmentRepository.list_by_due_period(year, month)`
    (parcelas com vencimento no período, ordenadas por vencimento/número; vazio → `[]`),
    `ExpenseRepository.list_by_ids(ids) -> dict[int, Expense]` e
    `PaymentRepository.total_paid_for_installments(ids) -> dict[int, int]`. Aditivos, sem
    alterar assinaturas existentes.
  - Implementar os três métodos em `db`.
  - Escrever `tests/ui/test_installment_list_vm.py` primeiro: `classify_installment_status`
    (pago/pendente/vencido, espelhando `core.installment_status.is_paid`) e
    `map_installment_to_row` (parcela `"n/total"`, reais pt-BR, vencimento `DD/MM/YYYY`,
    status), e `rows_for_period` (compra 6x em junho → 4ª parcela aparece em setembro; período
    vazio → `[]`).
  - Confirmar red, implementar `InstallmentRow` em `ui/dto.py` e
    `InstallmentListViewModel` (+ funções puras) em `ui/viewmodels/expense_list.py`.
  - Substituir os testes antigos de `ExpenseRow`/`map_expense_to_row`/`ExpenseListViewModel`
    pelos de parcela: o contrato da listagem mudou (Requisito 8 reformulado), então o teste
    antigo descrevia um comportamento removido — documentar a troca de contrato.
  - Bump MINOR de `packages/db` se ainda não feito nesta etapa + `uv sync`.
  - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7_

- [x] 14. (RED→GREEN) Teste de isolamento dos viewmodels
  - Escrever `tests/ui/test_isolation.py`: importar `ui.viewmodels.*` e afirmar que nenhum módulo
    `PySide6`/Qt foi importado por eles (espelha o teste de isolamento de `core`/`db`).
  - Implementar/ajustar imports até verde (os viewmodels não podem importar Qt).
  - _Requirements: 2.1, 2.2_

- [x] 15. Checkpoint — suíte inteira verde
  - Rodar `uv run pytest`. Toda a suíte (`core`, `db`, `desktop`, `ui`) deve estar verde, sem
    regressão. Se algo quebrou, corrigir a causa (nunca o teste).
  - _Requirements: 1.5, 2.3_

- [x] 16. Views Qt — janela master-detail (listagem por parcela)
  - Ajustar `ui/windows/main_window.py` (`QMainWindow`): MonthSelector no topo, tabela no meio
    (ligada a `InstallmentListViewModel`), barra com botão "Lançar gasto" embaixo; recarrega ao
    mudar período; aceita `session_factory` injetada (default via `db.session`). Colunas:
    **Nome, Parcela, Valor, Vencimento, Forma de pagamento, Categoria, Status** (coloração por
    status vermelho/verde conforme §9 é opcional nesta etapa).
  - Manter `ui/windows/expense_dialog.py` e `ui/widgets/month_selector.py` como estão (já
    implementados); apenas reconfirmar que o refresh da tabela após salvar usa a nova listagem.
  - _Requirements: 8.1, 8.3, 8.8, 9.1, 9.2, 9.3, 9.4, 9.5, 10.1, 10.4_

- [x] 17. Integração com `apps/desktop`
  - Apontar `desktop/main.py` para `ui.windows.MainWindow`, injetando a session factory de
    `db.session`; preservar a ordem configure_logging → bootstrap_database → QApplication →
    window.show() → app.exec().
  - Resolver o placeholder `desktop/window.py` (remover ou reexportar de `ui`) conferindo
    `tests/desktop/test_main.py` para não quebrar o teste existente; ajustar o teste de setup
    apenas se for defeito de setup (documentar), nunca enfraquecer asserção.
  - Bump MINOR de `apps/desktop` (`0.1.0 → 0.2.0`) + `uv sync`.
  - Rodar `uv run pytest` (suíte verde) e um smoke test manual: `uv run financas` abre a janela,
    lista o mês atual e lança um gasto.
  - _Requirements: 9.6, 1.4, 11.2, 11.3_

- [x] 18. Checkpoint final e versionamento
  - Confirmar `packages/ui` em `0.1.0`, `apps/desktop` em `0.2.0`, lockfile atualizado no mesmo
    conjunto de mudanças.
  - Rodar `uv run pytest` uma última vez: suíte inteira verde, sem regressão.
  - _Requirements: 11.1, 11.2, 11.3_

- [x] 19. Checkpoint final após rework da listagem por parcela
  - Rodar `uv run pytest`: suíte inteira verde, sem regressão (incluindo os testes antigos de
    `core`/`db`/`desktop` que não foram tocados).
  - Confirmar que a listagem por parcela e a view estão consistentes (nomes de coluna, DTO,
    viewmodel).
  - _Requirements: 8.1–8.8, 1.5, 2.3_
