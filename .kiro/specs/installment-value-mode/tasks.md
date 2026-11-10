# Implementation Plan: installment-value-mode

## Overview

Plano de implementação incremental, 100% dentro de `packages/ui` (sem mudança de schema e sem
alteração de `core`/`db`). Todos os campos novos dos DTOs têm defaults que preservam o
comportamento atual, então nenhum teste existente precisa ser editado. A conversão
"valor da parcela → total" acontece só no limite da view (`draft_from_dialog`); os viewmodels
permanecem puros e sem Qt.

> Fluxo TDD obrigatório (`.kiro/steering/tdd-workflow.md`): para cada task marcada
> `(RED→GREEN)`, **escreva os testes primeiro e confirme que falham pelo motivo certo (red)**
> (ex.: `TypeError` por parâmetro/campo inexistente, asserção não satisfeita), depois implemente
> até ficarem verdes (green). Rode `uv run pytest` e confirme a suíte verde **antes** de começar
> a primeira task. Nunca apague, comente nem enfraqueça testes existentes; se um teste antigo
> quebrar, corrija a causa na implementação.

## Tasks

- [x] 1. (RED→GREEN) Novos campos nos DTOs (`ui/dto.py`)
  - Escrever primeiro, em `tests/ui/test_dto.py` (apenas acrescentar testes): `ExpenseDraft`
    com `value_type == "total"` e `current_installment == 1` por default e ambos mutáveis;
    `InstallmentPreviewLine.is_existing is False` por default e imutável (frozen);
    `FieldVisibility.show_value_type is False` por default.
  - Confirmar red (atributo inexistente), depois adicionar em `ui/dto.py`:
    `ExpenseDraft.value_type: Literal["installment", "total"] = "total"`,
    `ExpenseDraft.current_installment: int = 1`, `InstallmentPreviewLine.is_existing: bool = False`
    e `FieldVisibility.show_value_type: bool = False`.
  - Os campos novos ficam por último, com default, para que todos os construtores existentes
    continuem válidos sem editar nenhum teste.
  - _Requirements: 1.4, 2.2, 5.2, 8.2_

- [x] 2. (RED→GREEN) `compute_visibility` com `total_installments`
  - Escrever primeiro, em `tests/ui/test_field_visibility.py` (apenas acrescentar): matriz
    `total_installments` ∈ {1, 2, 12} × tipo de forma de pagamento × `requires_debtor`,
    afirmando `show_value_type == (total_installments > 1)`; chamada sem o novo parâmetro mantém
    `show_value_type is False`.
  - Confirmar red (`TypeError` por argumento inesperado), depois adicionar o parâmetro
    `total_installments: int = 1` a `compute_visibility` em `ui/viewmodels/expense_form.py`,
    preenchendo `show_value_type=(total_installments > 1)`.
  - [x] 2.1 Escrever property test para visibilidade do seletor de tipo de valor
    - **Property 3: Visibilidade do seletor é função pura de total_installments**
    - Hypothesis, `@settings(max_examples=100)`, comentário
      `# Feature: installment-value-mode, Property 3: ...`
    - **Validates: Requirements 1.1, 1.2, 8.2**
  - _Requirements: 1.1, 1.2, 8.2_

- [x] 3. (RED→GREEN) `build_preview`: `is_existing`, resumo e validação de faixa
  - Escrever primeiro, em `tests/ui/test_installment_preview.py` (apenas acrescentar):
    - plano completo: M linhas numeradas 1..M mesmo com `current_installment > 1`;
    - `current_installment == 1` → todas `is_existing=False`; `current_installment == N > 1` →
      linhas 1..N-1 `True` e N..M `False`;
    - vencimentos de cada linha iguais ao cálculo do plano completo (cartão de crédito via
      `calculate_due_dates`; demais formas = primeiro vencimento + (N-1) meses);
    - resumos: `value_type="total"`, N=1 mantém `"12x de R$ 83,34 — 1ª em 10/10/2026"`;
      `"installment"` inclui `"(Total: R$ 1.200,00)"`; N>1 usa `"— a partir da 5ª em {data}"`;
    - `current_installment` < 1 ou > M → `InstallmentPreview(valid=False)` com motivo pt-BR
      contendo ambos os valores.
  - Confirmar red, depois em `ui/viewmodels/expense_form.py`:
    - `build_preview` marca `is_existing=(i + 1 < draft.current_installment)` e passa
      `draft.value_type` e `draft.current_installment` a `_build_summary`;
    - `_build_summary(lines, value_type, current_installment)` com as quatro variantes da tabela
      do design;
    - `_validation_reason` ganha a checagem `1 <= current_installment <= total_installments`
      (depois da checagem de parcelas).
  - [x] 3.1 Escrever property test para o plano completo e `is_existing`
    - **Property 4: Plano completo gera uma linha por parcela, numeradas 1..M**
    - **Property 5: Flags `is_existing` seguem `current_installment`**
    - **Validates: Requirements 5.1, 5.3, 5.4**
  - [x] 3.2 Escrever property test para vencimentos do plano completo
    - **Property 6: Vencimentos coincidem com o cálculo do plano completo**
    - **Validates: Requirements 3.1, 3.2, 3.3**
  - [x] 3.3 Escrever property test para os valores das parcelas por tipo de valor
    - **Property 2: Valores das parcelas refletem o tipo de valor**
    - **Validates: Requirements 1.6, 7.4, 7.5**
  - [x] 3.4 Escrever property test para resumo e preview inválido
    - **Property 8: Preview inválido para `current_installment` fora da faixa**
    - **Property 11: Resumo reflete `value_type`**
    - **Property 12: Resumo reflete `current_installment`**
    - **Property 13: Caminho default permanece inalterado (não-regressão)**
    - **Validates: Requirements 5.5, 6.4, 6.5, 6.6, 6.7, 8.4**
  - _Requirements: 1.6, 3.1, 3.2, 3.3, 5.1, 5.2, 5.3, 5.4, 5.5, 6.4, 6.5, 6.6, 6.7, 8.3, 8.4_

- [x] 4. (RED→GREEN) Função pura `render_preview_text`
  - Escrever primeiro `tests/ui/test_render_preview.py`: preview válido com M linhas gera
    M + 1 linhas separadas por `\n`, a primeira sendo o resumo; linha com `is_existing=True`
    renderiza `"✓ N/M — R$ X — DD/MM/YYYY (paga)"`; linha com `is_existing=False` renderiza
    `"N/M — R$ X — DD/MM/YYYY"` sem "✓" nem "(paga)"; preview inválido devolve apenas o motivo
    (`summary`).
  - Confirmar red (import inexistente), depois implementar `render_preview_text` e o helper
    `_render_preview_line` em `ui/viewmodels/expense_form.py` (puros, sem Qt).
  - [x] 4.1 Escrever property test para a renderização multi-linha
    - **Property 9: Renderização tem uma linha por parcela mais o resumo**
    - **Property 10: Parcelas existentes recebem "✓" e "(paga)"**
    - **Validates: Requirements 6.1, 6.2, 6.3**
  - _Requirements: 6.1, 6.2, 6.3, 8.3_

- [x] 5. (RED→GREEN) Regra de validação `_check_current_installment`
  - Escrever primeiro, em `tests/ui/test_validation.py` (apenas acrescentar):
    `current_installment` 0 e 13 de 12 retornam erro pt-BR contendo ambos os valores
    (`"Parcela atual inválida: 13 de 12. Informe um valor entre 1 e 12."`); valores 1, 5 e 12
    de 12 não geram erro; com `total_installments < 1` a regra não duplica o erro (só o de
    `_check_installments` aparece).
  - Confirmar red, depois implementar `_check_current_installment` e adicioná-la a
    `_VALIDATION_RULES` logo após `_check_installments`.
  - [x] 5.1 Escrever property test para a validação da parcela atual
    - **Property 7: Validação da parcela atual nomeia ambos os valores**
    - **Validates: Requirements 4.1, 4.2**
  - _Requirements: 4.1, 4.2_

- [x] 6. (RED→GREEN) Persistência apenas das parcelas restantes
  - [x] 6.1 Testes de `save` sem split em `tests/ui/test_save_no_split.py`
    - Acrescentar primeiro (usando `session_factory`): `current_installment=1` persiste as M
      parcelas (comportamento atual); `current_installment=5, M=12` persiste somente as parcelas
      5..12 mantendo os números originais (sem renumerar para 1..8) e os vencimentos do plano
      completo; `Expense.total_amount` guarda o total cheio e `total_installments == 12`;
      `value_type="installment"` (com `total_amount = valor × M`) persiste valores todos iguais;
      `value_type="total"` segue `split_centavos` com resto na 1ª parcela do plano.
    - Confirmar red (hoje todas as linhas são inseridas), depois adicionar o guard
      `if line.is_existing: continue` em `_persist_installments`.
    - _Requirements: 2.3, 2.4, 2.5, 2.6, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 8.4_
  - [x] 6.2 Testes de `save` com split em `tests/ui/test_save_split.py`
    - Acrescentar primeiro: split com `current_installment=5, M=12` faz cada gasto irmão persistir
      somente as parcelas 5..12, compartilhando `current_installment` e `value_type` do rascunho
      original, com `Expense.total_amount` igual ao total cheio da respectiva parte.
    - Confirmar o motivo do red (ou verde imediato se o guard da 6.1 já cobrir o caminho, pois
      `_draft_for_part` usa `dataclasses.replace`) e ajustar apenas se algum teste falhar.
    - _Requirements: 7.6, 8.6_

- [x] 7. (RED→GREEN) Diálogo: widgets, conversão na borda, sinais e preview
  - [x] 7.1 Conversão em `draft_from_dialog` (função testável sem regras de Qt na lógica)
    - Escrever primeiro `tests/ui/test_value_type_conversion.py` (e, se o `QApplication`
      offscreen já for usado em `tests/ui/test_expense_dialog.py`, os casos de widget lá):
      modo "installment" com M > 1 → `total_amount = digitado × M`; modo "total" → `total_amount`
      igual ao digitado; M == 1 → `value_type == "total"` mesmo com o combo no default;
      `current_installment` copiado do spin; `ExpenseDraft.total_amount` sempre é o total cheio.
    - Confirmar red, depois em `ui/windows/_expense_dialog_build.py`: constante `_VALUE_TYPES`
      (`("Valor da parcela", "installment")`, `("Valor total", "total")`), helper
      `_value_type_of(dialog, total_installments)` e a conversão em `draft_from_dialog`
      preenchendo `value_type` e `current_installment`.
    - [x] 7.1.1 Escrever property test para a conversão de valor
      - **Property 1: Conversão de tipo de valor produz o total cheio da compra**
      - **Validates: Requirements 1.5, 1.7**
    - _Requirements: 1.4, 1.5, 1.7, 8.5_
  - [x] 7.2 Widgets, layout, sinais, visibilidade e preview em `ExpenseDialog`
    - Escrever primeiro os testes em `tests/ui/test_expense_dialog.py` (apenas acrescentar):
      `value_type_combo` visível com `installments_spin > 1` e oculto com 1; default
      "Valor da parcela" (índice 0); `current_installment_spin` sempre visível, default 1, com
      máximo acompanhando `installments_spin` e valor reduzido quando o máximo cai;
      `preview_label` com texto multi-linha (resumo + uma linha por parcela, com "✓ ... (paga)"
      nas existentes); modo parcela com 100,00 e 12 parcelas gera `total_amount == 120000`.
    - Confirmar red, depois implementar: `value_type_combo`, `value_type_label` e
      `current_installment_spin` (`setRange(1, 1)`, `setValue(1)`) em `_expense_dialog_build.py`
      com linhas "Parcela atual" e "Tipo de valor" abaixo de "Parcelas"; em `expense_dialog.py`
      os sinais (`current_installment_spin.valueChanged` e `value_type_combo.currentIndexChanged`
      → `refresh_preview`), o handler `_on_installments_changed` (ajusta máximo, clamp,
      `refresh_visibility`, `refresh_preview`), `refresh_visibility` passando
      `installments_spin.value()` e alternando `value_type_label/combo`, e `refresh_preview`
      usando `render_preview_text`.
    - _Requirements: 1.1, 1.2, 1.3, 2.1, 6.1, 6.2, 6.3_

- [x] 8. Checkpoint, suíte completa e versionamento
  - [x] 8.1 Garantir que todos os testes passam
    - Rodar `uv run pytest` na raiz e confirmar a suíte inteira verde, incluindo todos os testes
      antigos (sem apagar nem enfraquecer nenhum). Confirmar que
      `tests/ui/test_viewmodel_isolation.py` continua afirmando que `ui.viewmodels` não importa
      `PySide6`.
    - _Requirements: 8.1, 8.3_
  - [x] 8.2 Bump de versão e lockfile
    - Em `packages/ui/pyproject.toml`: `version` de `0.5.0` para `0.6.0` (MINOR) e acrescentar
      `hypothesis>=6.100` a `[project.optional-dependencies].dev`, conforme o design.
    - Rodar `uv sync` e incluir o `uv.lock` atualizado na mesma mudança; rodar `uv run pytest`
      novamente para confirmar o verde.
    - _Requirements: 9.1, 9.2_

## Notes

- Sub-tarefas marcadas com `*` são opcionais (property tests com Hypothesis) e podem ser puladas
  para um MVP mais rápido; cada uma roda no mínimo 100 iterações e leva o comentário
  `# Feature: installment-value-mode, Property N: ...`.
- Tarefas `(RED→GREEN)` exigem testes escritos e vistos falhando pelo motivo certo antes da
  implementação.
- Os defaults dos novos campos mantêm os testes existentes válidos; apenas acrescente testes.
- Sem mudança de schema nem de assinaturas em `core`/`db`; `value_type` e `current_installment`
  não são persistidos.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2"] },
    { "id": 2, "tasks": ["2.1", "3", "5"] },
    { "id": 3, "tasks": ["3.1", "3.2", "3.3", "3.4", "4", "5.1", "6.1"] },
    { "id": 4, "tasks": ["4.1", "6.2", "7.1"] },
    { "id": 5, "tasks": ["7.1.1", "7.2"] },
    { "id": 6, "tasks": ["8.2"] }
  ]
}
```
