# Fluxo TDD obrigatório: red antes de green

Este projeto é desenvolvido em TDD. Para QUALQUER nova função, serviço, repository,
endpoint ou módulo, a ordem é sempre a mesma e não pode ser invertida.

## Regra central

1. **RED primeiro.** Escreva os testes ANTES da implementação. Rode a suíte e confirme
   que os novos testes falham pelo motivo certo (import inexistente, asserção não
   satisfeita) — não por erro de digitação ou setup quebrado.
2. **GREEN depois.** Só então implemente o código de produção até os testes passarem.
3. Nunca escreva a implementação antes de ter um teste que a exija.

## Por que isso importa aqui

O objetivo não é cerimônia: é **proteger funções e comportamentos que já existem**.
A fase red cria uma rede de regressão. Antes de alterar ou adicionar qualquer coisa:

- A suíte existente DEVE estar verde. Rode `uv run pytest` na raiz antes de começar.
- Se um teste que já passava quebrar depois da sua mudança, isso é uma regressão —
  pare e corrija a causa, não o teste.
- Não apague, não comente e não enfraqueça testes existentes para "fazer passar".
  Remover uma asserção para forçar o verde esconde exatamente o tipo de perda de
  função que este fluxo existe para evitar.

## Preservar o que já existe

- Antes de reescrever um arquivo, LEIA o arquivo inteiro. Nunca sobrescreva código
  (funções, métodos, validações, comentários de intenção) que você não leu.
- Ao refatorar, mantenha a assinatura e o comportamento público a menos que um teste
  novo documente explicitamente a mudança.
- Comentários existentes carregam intenção e histórico — preserve-os no refactor.
- Se precisar mudar o contrato de uma função usada em outros lugares, primeiro escreva
  o teste que descreve o novo contrato, depois ajuste os chamadores.

## Distinção importante: asserção x setup

A regra "não altere os testes na fase green" protege as **asserções** (o que o teste
afirma sobre o comportamento). Corrigir um **defeito de setup** do teste (ex.: um helper
que viola uma UNIQUE constraint ao ser chamado duas vezes) não é enfraquecer o teste —
é consertá-lo. Quando fizer isso, deixe explícito na resposta: diga o que mudou no setup
e confirme que nenhuma asserção foi tocada.

## Checklist por mudança

- [ ] Suíte verde antes de começar (`uv run pytest`)
- [ ] Testes novos escritos e falhando pelo motivo certo (red)
- [ ] Implementação feita até os testes passarem (green)
- [ ] Suíte inteira verde de novo, incluindo os testes antigos (sem regressão)
- [ ] Nenhum teste existente foi apagado ou enfraquecido
- [ ] Versão bumpada e lockfile atualizado quando aplicável

## Testes primeiro (sem exceção)

- **(a) Testes sempre antes da implementação.** Todo teste é criado antes de qualquer
  código de produção que ele exercite.
- **(b) RED obrigatório.** Os testes novos devem ser executados (`uv run pytest`) e
  falhar pelo motivo certo (import inexistente, asserção não satisfeita) antes de
  qualquer código de produção ser escrito.
- **(c) GREEN depois.** Só então as funções corretas são adicionadas, até os testes
  passarem.
- **(d) Nenhuma exceção à ordem.** Vale para funções pequenas, correções rápidas e
  código "trivial": a ordem teste, RED, implementação, GREEN nunca é invertida.

### Features com várias tasks

Quando uma feature é dividida em várias tasks, escreva PRIMEIRO toda a suíte de testes
da feature (RED completo) e rode `uv run pytest` como checkpoint, confirmando que os
testes novos falham pelo motivo certo. Só depois comece a implementar, task a task,
até a suíte ficar verde.
