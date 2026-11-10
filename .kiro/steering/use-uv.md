# Use sempre o UV para rodar Python

Neste projeto, todo comando Python DEVE passar pelo `uv`. Nunca invoque
`python`, `pip`, `pytest` ou outros executáveis diretamente.

## Comandos

- Rodar testes: `uv run pytest`
- Rodar scripts/módulos: `uv run python <script.py>` ou `uv run python -m <modulo>`
- Rodar ferramentas (ruff, black, mypy): `uv run <ferramenta>`
- Instalar/sincronizar dependências: `uv sync`
- Adicionar dependência: `uv add <pacote>` (use `--dev` para dev)
- Remover dependência: `uv remove <pacote>`

## Proibido

- `python ...`, `python3 ...`, `py ...`
- `pip install ...`, `pip freeze ...`
- `pytest ...` sem o prefixo `uv run`
- Ativar manualmente a venv para rodar comandos

## Por quê

O `uv` garante o ambiente e as versões travadas no `uv.lock`, evitando
divergência entre máquinas e agentes. Após mudar dependências ou a versão
do projeto, rode `uv sync` e inclua o `uv.lock` no mesmo commit.
