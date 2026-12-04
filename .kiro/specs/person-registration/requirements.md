# Requirements Document

## Introduction

Esta feature adiciona o cadastro de pessoas ao aplicativo financeiro. Cada pessoa possui nome, tipo (Membro ou Devedor), salário bruto, descontos do salário (valor total único em R$), indicação de dizimista, indicação de ofertante com percentual de oferta e salário líquido calculado. A tabela `person` já existe e é usada em gastos como dono (`expense.person_id`) e devedor (`expense.debtor_id`); ela será estendida por migration, preservando os dados e a compatibilidade do `PersonRepository`.

Todo valor monetário é armazenado como inteiro em centavos. Dízimo, oferta e salário líquido são calculados de forma exata, sem arredondamento e sem float, e nunca são gravados.

Fora de escopo: relatórios de salário, lista detalhada de descontos (INSS, IR separados) e exclusão de pessoas.

## Glossary

- **Sistema**: Aplicativo financeiro desktop (PySide6) composto pelos pacotes core, db, ui e desktop.
- **Banco**: Banco de dados SQLite do Sistema.
- **Pessoa**: Registro da tabela `person` com nome, tipo, salário bruto, descontos, flags de dizimista e ofertante, percentual de oferta e situação ativa/inativa.
- **Tipo_Pessoa**: Classificação da Pessoa: Membro ou Devedor.
- **Membro**: Pessoa cujo salário será somado em relatórios futuros e que pode ser dona de um gasto.
- **Devedor**: Pessoa cujo salário não é somado e que é listada como devedor ao lançar gasto de categoria com `requires_debtor` (categoria "Devem").
- **Salario_Bruto**: Valor do salário antes de qualquer desconto, em centavos.
- **Descontos_Salario**: Valor total único dos descontos do salário (INSS, IR e similares), em centavos.
- **Dizimista**: Pessoa marcada como contribuinte de dízimo.
- **Ofertante**: Pessoa marcada como contribuinte de oferta.
- **Percentual_Oferta**: Número inteiro de 0 a 100 aplicado sobre o salário bruto menos o dízimo.
- **Dizimo**: Valor calculado: 0 se a Pessoa não é Dizimista; senão Salario_Bruto / 10.
- **Oferta**: Valor calculado: 0 se a Pessoa não é Ofertante; senão (Salario_Bruto − Dizimo) × Percentual_Oferta / 100.
- **Salario_Liquido**: Valor calculado: Salario_Bruto − Dizimo − Oferta − Descontos_Salario.
- **Calculadora_Pagamento**: Módulo `core/services/person_pay.py` que calcula Dizimo, Oferta e Salario_Liquido usando Decimal em centavos.
- **Formatador_Exato**: Função `exact_centavos_to_reais_str(Decimal)` que formata valores em reais sem arredondar.
- **Validador_Pessoa**: Componente que valida os dados de uma Pessoa, seguindo o padrão de `card_validation`.
- **Repositorio_Pessoa**: `PersonRepository`, responsável pela persistência de Pessoa.
- **Migration_005**: Migration Alembic com revision "005" e `down_revision` "004".
- **Dialogo_Pessoas**: Diálogo que lista Pessoas e permite cadastrar, editar, desativar e reativar.
- **Formulario_Pessoa**: Diálogo de cadastro e edição de uma Pessoa.
- **Barra_Inferior**: Barra de botões inferior da tela principal (`MainWindow._build_button_bar`).
- **Pessoa_Ativa**: Pessoa com `active` igual a 1.
- **Pessoa_Inativa**: Pessoa com `active` igual a 0.

## Requirements

### Requirement 1: Estender o modelo de dados de Pessoa

**User Story:** Como desenvolvedor, quero estender a tabela `person` sem perder dados, para que os gastos existentes continuem válidos.

#### Acceptance Criteria

1. THE Migration_005 SHALL adicionar à tabela `person` as colunas tipo (texto), salário bruto (inteiro), descontos (inteiro), dizimista (booleano 0/1), ofertante (booleano 0/1), percentual de oferta (inteiro) e active (booleano 0/1).
2. THE Migration_005 SHALL definir valores padrão de servidor: tipo 'member', salário bruto 0, descontos 0, dizimista 0, ofertante 0, percentual de oferta 0 e active 1.
3. THE Migration_005 SHALL restringir a coluna tipo aos valores 'member' e 'debtor' por CHECK.
4. IF um INSERT ou UPDATE na tabela `person` define tipo com valor diferente de 'member' ou 'debtor', THEN THE Banco SHALL rejeitar a operação com erro de violação de CHECK e SHALL manter inalterados os dados existentes da tabela `person`.
5. WHEN a Migration_005 é aplicada sobre um banco com Pessoas existentes, THE Migration_005 SHALL manter cada Pessoa existente com o mesmo id e o mesmo nome, como Membro ativo (tipo 'member', active 1) com salário bruto 0, descontos 0, dizimista 0, ofertante 0 e percentual de oferta 0.
6. WHEN a Migration_005 é aplicada sobre um banco com Pessoas existentes, THE Migration_005 SHALL manter todos os gastos existentes associados à mesma Pessoa, sem alterar a contagem de registros de `person` nem de gastos.
7. WHEN a Migration_005 é revertida, THE Migration_005 SHALL restaurar o esquema da revision "004", removendo as colunas adicionadas, e SHALL preservar o id e o nome de cada Pessoa e todos os gastos existentes.
8. IF a aplicação ou a reversão da Migration_005 falha, THEN THE Migration_005 SHALL desfazer todas as alterações parciais, deixar o esquema na revision anterior e sinalizar o erro com status de falha.
9. THE Sistema SHALL representar Pessoa pela classe `core.domain.Person`.
10. THE Repositorio_Pessoa SHALL manter `add(name)`, `get`, `list_all` e `list_with_ids` com a assinatura e o comportamento atuais.
11. THE Repositorio_Pessoa SHALL gravar apenas Salario_Bruto, Descontos_Salario e Percentual_Oferta como inteiros, além de tipo e flags, e nenhum valor de Dizimo, Oferta ou Salario_Liquido.

### Requirement 2: Calcular dízimo, oferta e salário líquido

**User Story:** Como usuário, quero ver dízimo, oferta e salário líquido corretos, para que eu saiba quanto de fato recebo.

#### Acceptance Criteria

1. WHILE a Pessoa não é Dizimista, THE Calculadora_Pagamento SHALL calcular Dizimo igual a 0.
2. WHILE a Pessoa é Dizimista, THE Calculadora_Pagamento SHALL calcular Dizimo igual a Salario_Bruto / 10, em Decimal, sem arredondamento.
3. WHILE a Pessoa não é Ofertante, THE Calculadora_Pagamento SHALL calcular Oferta igual a 0.
4. WHILE a Pessoa é Ofertante, THE Calculadora_Pagamento SHALL calcular Oferta igual a (Salario_Bruto − Dizimo) × Percentual_Oferta / 100, em Decimal, sem arredondamento.
5. THE Calculadora_Pagamento SHALL calcular Salario_Liquido igual a Salario_Bruto − Dizimo − Oferta − Descontos_Salario, em Decimal, sem arredondamento.
6. WHEN o Salario_Bruto é R$ 1.234,56 e a Pessoa é Dizimista, THE Calculadora_Pagamento SHALL calcular Dizimo igual a R$ 123,456 exatos.
7. WHEN o Salario_Bruto é R$ 5.000,00, a Pessoa é Dizimista, a Pessoa é Ofertante, o Percentual_Oferta é 10 e os Descontos_Salario são R$ 500,00, THE Calculadora_Pagamento SHALL calcular Dizimo igual a R$ 500,00, Oferta igual a R$ 450,00 e Salario_Liquido igual a R$ 3.550,00.
8. THE Calculadora_Pagamento SHALL representar todos os valores monetários usando Decimal e nenhum float, em qualquer etapa do cálculo.
9. IF o Salario_Bruto é menor que 0, o Percentual_Oferta está fora do intervalo de 0 a 100 ou os Descontos_Salario são menores que 0, THEN THE Calculadora_Pagamento SHALL rejeitar a entrada com um erro que indica o campo inválido e o valor recebido, e SHALL NOT retornar valores calculados.
10. FOR ALL entradas válidas, THE Calculadora_Pagamento SHALL produzir Salario_Liquido igual a Salario_Bruto − Dizimo − Oferta − Descontos_Salario (propriedade invariante).
11. FOR ALL entradas válidas, THE Calculadora_Pagamento SHALL produzir o mesmo resultado ao ser chamada duas vezes com as mesmas entradas (idempotência).

### Requirement 3: Formatar valores exatos em reais

**User Story:** Como usuário, quero ver os valores calculados sem arredondamento, para que nenhuma fração de centavo seja escondida.

#### Acceptance Criteria

1. WHEN um valor em centavos (Decimal) é fornecido, THE Formatador_Exato SHALL retornar o valor em reais com o prefixo "R$ ", exibindo a menor quantidade de casas decimais que representa o valor exatamente, com no mínimo 2 e no máximo 8 casas decimais.
2. THE Formatador_Exato SHALL usar ponto como separador de milhar e vírgula como separador decimal.
3. WHEN o valor é Decimal("12345.6") centavos, THE Formatador_Exato SHALL retornar "R$ 123,456".
4. WHEN o valor é Decimal("10000") centavos, THE Formatador_Exato SHALL retornar "R$ 100,00".
5. WHEN o valor é Decimal("7777.77") centavos, THE Formatador_Exato SHALL retornar "R$ 77,7777".
6. WHEN o valor é Decimal("123456789") centavos, THE Formatador_Exato SHALL retornar "R$ 1.234.567,89".
7. WHEN o valor é Decimal("0") centavos, THE Formatador_Exato SHALL retornar "R$ 0,00".
8. IF o valor fornecido é negativo, THEN THE Formatador_Exato SHALL retornar o texto com o sinal "-" imediatamente após "R$ " (exemplo: Decimal("-10000") retorna "R$ -100,00").
9. IF o valor fornecido não é um Decimal finito (NaN, Infinity ou tipo diferente de Decimal), THEN THE Formatador_Exato SHALL lançar um erro de valor que inclui o valor recebido na mensagem, sem retornar texto formatado.
10. THE Sistema SHALL manter o comportamento atual de `centavos_to_reais_str`, de modo que, para as mesmas entradas, as saídas e os testes existentes permaneçam inalterados.
11. FOR ALL valores Decimal finitos cujo equivalente em reais tenha no máximo 6 casas decimais, THE Formatador_Exato SHALL produzir um texto que, ao ser convertido de volta para Decimal (removendo "R$ ", pontos de milhar e trocando a vírgula por ponto), é igual ao valor original em reais (round-trip).

### Requirement 4: Validar dados da Pessoa

**User Story:** Como usuário, quero que dados inválidos sejam recusados com mensagem clara, para que eu corrija o cadastro.

#### Acceptance Criteria

1. IF o nome, após remoção de espaços no início e no fim, tem 0 caracteres, THEN THE Validador_Pessoa SHALL rejeitar o cadastro com mensagem no padrão "recebido '<valor recebido>'; esperado <descrição do formato esperado>", mantendo os dados já salvos inalterados.
2. IF o nome, após remoção de espaços no início e no fim, tem mais de 100 caracteres, THEN THE Validador_Pessoa SHALL rejeitar o cadastro com mensagem que inclui o tamanho recebido e o limite máximo de 100 caracteres, mantendo os dados já salvos inalterados.
3. IF o nome informado, após remoção de espaços no início e no fim, coincide com o de outra Pessoa sem diferenciar maiúsculas de minúsculas, THEN THE Validador_Pessoa SHALL rejeitar o cadastro com mensagem que inclui o nome recebido, mantendo os dados já salvos inalterados.
4. IF o Salario_Bruto é menor que 0 ou os Descontos_Salario são menores que 0, THEN THE Validador_Pessoa SHALL rejeitar o cadastro com mensagem que inclui o campo inválido e o valor recebido, mantendo os dados já salvos inalterados.
5. IF o Percentual_Oferta é menor que 0 ou maior que 100, THEN THE Validador_Pessoa SHALL rejeitar o cadastro com mensagem que inclui o valor recebido e o intervalo esperado de 0 a 100, mantendo os dados já salvos inalterados.
6. IF os Descontos_Salario são maiores que o Salario_Bruto, THEN THE Validador_Pessoa SHALL rejeitar o cadastro com mensagem que inclui os dois valores, mantendo os dados já salvos inalterados.
7. IF o Salario_Liquido calculado é menor que 0, THEN THE Validador_Pessoa SHALL rejeitar o cadastro com mensagem que inclui o valor calculado, mantendo os dados já salvos inalterados.
8. IF um valor monetário informado é inválido (não numérico, vazio ou em formato não aceito por `reais_str_to_centavos`), THEN THE Validador_Pessoa SHALL rejeitar o cadastro propagando a mensagem de erro produzida por `reais_str_to_centavos`, que inclui o valor recebido, mantendo os dados já salvos inalterados.
9. WHEN uma Pessoa existente é editada sem alterar o nome, ou alterando apenas maiúsculas e minúsculas do próprio nome, THE Validador_Pessoa SHALL aceitar o nome como único, desconsiderando o registro da própria Pessoa na verificação de duplicidade.
10. WHERE o tipo é Devedor e a Pessoa é marcada como Dizimista ou Ofertante, THE Validador_Pessoa SHALL aceitar o cadastro e armazenar os valores de Salario_Bruto, Descontos_Salario e Percentual_Oferta exatamente como informados.

### Requirement 5: Formulário de cadastro e edição

**User Story:** Como usuário, quero um formulário para cadastrar e editar pessoas, para que eu mantenha os dados salariais atualizados.

#### Acceptance Criteria

1. WHEN o usuário abre o Formulario_Pessoa para cadastrar uma nova Pessoa, THE Formulario_Pessoa SHALL exibir os campos nome (texto de 1 a 100 caracteres), tipo (seleção entre Membro e Devedor), salário bruto, descontos do salário, checkbox "Dizimista", checkbox "Ofertante" e salário líquido somente leitura, com as checkboxes desmarcadas, o salário bruto e os descontos em R$ 0,00 e o campo nome vazio.
2. WHEN o usuário marca a checkbox "Dizimista", THE Formulario_Pessoa SHALL exibir ao lado dela o texto "Dízimo: R$ X" com o Dizimo formatado pelo Formatador_Exato.
3. WHILE a checkbox "Dizimista" está desmarcada, THE Formulario_Pessoa SHALL ocultar o texto de dízimo.
4. WHEN o usuário marca a checkbox "Ofertante", THE Formulario_Pessoa SHALL exibir o campo de percentual da oferta e o texto "Oferta: R$ Y" com a Oferta formatada pelo Formatador_Exato.
5. WHILE a checkbox "Ofertante" está desmarcada, THE Formulario_Pessoa SHALL ocultar o campo de percentual e o texto de oferta.
6. WHEN o usuário altera salário bruto, descontos, Dizimista, Ofertante ou percentual, THE Formulario_Pessoa SHALL atualizar dízimo, oferta e salário líquido na tela em até 200 ms após a alteração.
7. IF o usuário informa um percentual da oferta que não seja um número inteiro entre 0 e 100 (inclusive), THEN THE Formulario_Pessoa SHALL rejeitar o valor, exibir uma mensagem de erro em pt-BR indicando que o percentual deve ser um inteiro de 0 a 100 e manter o último valor válido nos cálculos de oferta.
8. WHEN o usuário abre o Formulario_Pessoa para editar uma Pessoa, THE Formulario_Pessoa SHALL preencher nome, tipo, salário bruto, descontos, Dizimista, Ofertante e percentual da oferta com os valores gravados e exibir dízimo, oferta e salário líquido calculados a partir deles.
9. IF a validação falha ao confirmar, THEN THE Formulario_Pessoa SHALL exibir a mensagem de erro em pt-BR indicando o campo inválido, manter o diálogo aberto, preservar todos os valores digitados e não gravar a Pessoa.
10. WHEN a validação é bem-sucedida ao confirmar, THE Formulario_Pessoa SHALL gravar a Pessoa e fechar o diálogo.
11. IF a gravação da Pessoa falha ao confirmar, THEN THE Formulario_Pessoa SHALL exibir uma mensagem de erro em pt-BR indicando falha ao salvar, manter o diálogo aberto e preservar todos os valores digitados.

### Requirement 6: Diálogo de lista, desativação e reativação

**User Story:** Como usuário, quero listar, editar e desativar pessoas, para que eu gerencie quem aparece nos lançamentos sem perder histórico.

#### Acceptance Criteria

1. THE Barra_Inferior SHALL exibir o botão "Pessoas" imediatamente após o botão "Cartões", sem nenhum outro botão entre os dois.
2. WHEN o usuário aciona o botão "Pessoas", THE Sistema SHALL abrir o Dialogo_Pessoas em até 1 segundo.
3. WHEN o Dialogo_Pessoas é aberto, THE Dialogo_Pessoas SHALL listar todas as Pessoas ativas e inativas, uma por linha, com nome, tipo, situação ("Ativa" ou "Inativa") e salário líquido formatado pelo Formatador_Exato.
4. IF não existir nenhuma Pessoa cadastrada, THEN THE Dialogo_Pessoas SHALL exibir a lista vazia junto com uma mensagem em pt-BR indicando que não há pessoas cadastradas, mantendo a ação cadastrar disponível.
5. THE Dialogo_Pessoas SHALL oferecer as ações cadastrar, editar, desativar e reativar, sendo que desativar SHALL estar habilitada somente para Pessoa_Ativa e reativar SHALL estar habilitada somente para Pessoa_Inativa.
6. WHEN o usuário aciona desativar sobre uma Pessoa_Ativa, THE Dialogo_Pessoas SHALL exibir uma confirmação em pt-BR contendo o nome da Pessoa, com as opções confirmar e cancelar, antes de desativar.
7. WHEN o usuário cancela a confirmação de desativação, THE Dialogo_Pessoas SHALL manter a Pessoa como Pessoa_Ativa e não alterar a lista.
8. WHEN o usuário confirma a desativação, THE Dialogo_Pessoas SHALL marcar a Pessoa como Pessoa_Inativa, preservar todos os lançamentos e dados da Pessoa e atualizar a lista com a situação "Inativa" para essa Pessoa.
9. WHEN o usuário aciona reativar sobre uma Pessoa_Inativa, THE Dialogo_Pessoas SHALL marcar a Pessoa como Pessoa_Ativa, sem pedir confirmação, e atualizar a lista com a situação "Ativa" para essa Pessoa.
10. IF a desativação ou a reativação falha, THEN THE Dialogo_Pessoas SHALL manter a situação anterior da Pessoa, registrar o erro em log JSON e exibir uma mensagem de erro em pt-BR indicando a falha.
11. THE Sistema SHALL oferecer somente desativação e reativação, sem nenhuma ação de exclusão de Pessoa no Dialogo_Pessoas.
12. IF a abertura do Dialogo_Pessoas falha, THEN THE Sistema SHALL registrar o erro em log JSON e exibir a mensagem de erro na barra de status, sem fechar a janela principal.
13. THE Sistema SHALL manter o teste existente `test_main_window_cards` válido, com "Cartões" imediatamente à direita de "Lançar gasto".

### Requirement 7: Efeito das pessoas nos lançamentos de gastos

**User Story:** Como usuário, quero que o lançamento de gastos mostre apenas as pessoas adequadas, para que eu não escolha pessoas inativas ou do tipo errado.

#### Acceptance Criteria

1. WHEN o formulário de lançamento de gastos é aberto ou a lista de Pessoas é atualizada, THE combo de dono do gasto SHALL listar exclusivamente as Pessoas do tipo Membro que não são Pessoa_Inativa, e SHALL exibir zero opções quando nenhuma Pessoa atender a esse critério.
2. WHEN a categoria selecionada tem `requires_debtor`, THE combo de devedor SHALL listar exclusivamente as Pessoas do tipo Devedor que não são Pessoa_Inativa, e SHALL exibir zero opções quando nenhuma Pessoa atender a esse critério.
3. WHILE uma Pessoa é Pessoa_Inativa, THE Sistema SHALL omitir essa Pessoa dos combos de dono e de devedor em todos os formulários de lançamento de gastos.
4. WHILE um gasto ou parcela existente referencia uma Pessoa_Inativa, THE Sistema SHALL exibir o nome completo dessa Pessoa, sem truncamento, como dono ou devedor desse gasto ou parcela em todas as telas que o listam.
5. WHEN uma Pessoa é desativada, THE Sistema SHALL manter inalterados todos os campos (valor, data, categoria, dono, devedor, número de parcelas e status de cada parcela) dos gastos e parcelas que a referenciam, e SHALL manter a quantidade total de gastos e parcelas igual à anterior à desativação.
6. IF a categoria selecionada deixa de ter `requires_debtor` após um devedor ter sido escolhido, THEN THE combo de devedor SHALL ser ocultado ou desabilitado, e THE Sistema SHALL descartar o devedor previamente selecionado antes do envio do formulário.
7. IF o usuário tenta salvar um gasto novo ou editado cujo dono ou devedor selecionado é Pessoa_Inativa ou de tipo diferente do exigido pelo combo, THEN THE Sistema SHALL rejeitar o salvamento, exibir uma mensagem de erro indicando o campo inválido e preservar os valores já preenchidos no formulário.

### Requirement 8: Versionamento

**User Story:** Como mantenedor, quero versões atualizadas, para que a mudança seja rastreável.

#### Acceptance Criteria

1. THE Sistema SHALL declarar a versão 0.4.0 em core, 0.7.0 em db, 0.9.0 em ui e 0.4.0 em desktop (bump MINOR com PATCH zerado, a partir de 0.3.1, 0.6.1, 0.8.1 e 0.3.2), incluindo a variável `__version__` em `apps/desktop/src/desktop/__init__.py`.
2. WHEN as versões são alteradas, THE Sistema SHALL ter o `uv.lock` atualizado por `uv sync` e incluído no mesmo commit.

### Requirement 9: Processo de desenvolvimento (não funcional)

**User Story:** Como mantenedor, quero TDD estrito, para que as funções existentes fiquem protegidas contra regressão.

#### Acceptance Criteria

1. THE Sistema SHALL ter toda a suíte de testes da feature escrita antes de qualquer código de produção.
2. WHEN a suíte nova é executada antes da implementação, THE suíte SHALL falhar pelo motivo esperado (import inexistente ou asserção não satisfeita), confirmado por `uv run pytest`.
3. WHEN a implementação termina, THE suíte completa SHALL passar, incluindo todos os testes anteriores, sem teste existente apagado, comentado ou enfraquecido.
4. THE Sistema SHALL executar todo comando Python por meio de `uv run`.
5. THE primeira task do plano de implementação SHALL ser a suíte completa de testes (RED) seguida de checkpoint.
