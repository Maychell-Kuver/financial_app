# Desempenho da suíte de testes

Medições de `uv run pytest` na máquina de desenvolvimento (Windows, PowerShell 5.1).

> Os números das seções abaixo foram medidos na época da migração 005 (868 testes) e ficam como
> histórico. Medição mais recente (migrações até a 012, ui 0.46.0): **2317 testes em ~31s**
> (padrão, perfil `dev` + xdist). Antes: 1207 testes em ~20s em 04/12/2026, com as migrações até a 009.

## Baseline (antes da otimização)

`uv run pytest --durations=0 -q` → **856 passed em ~130s** (132,2s e 128,7s em duas execuções).

### Tempo por fase e pasta

| Pasta   | setup  | call   | testes |
|---------|-------:|-------:|-------:|
| core    |  0,0s  |  3,2s  | 113    |
| db      | 17,7s  | 18,4s  | 181    |
| desktop |  0,7s  |  1,7s  |  31    |
| ui      | 32,0s  | 52,0s  | 526    |

O setup (~50s) vem quase todo da fixture `migrated_engine`, que rodava as 5 migrações então existentes (hoje são 9)
Alembic (modo batch) a cada teste: ~0,11s por teste que usa banco.

### Arquivos mais caros

| Fase  | Arquivo                                        | Tempo | Testes |
|-------|------------------------------------------------|------:|-------:|
| call  | ui/test_card_management_vm_properties.py       | 26,1s | 9      |
| call  | db/test_migration_005.py                       |  9,4s | 16     |
| call  | ui/test_person_management.py                   |  6,5s | 21     |
| setup | ui/test_card_management_vm.py                  |  5,4s | 47     |
| call  | ui/test_person_form_dialog.py                  |  5,0s | 18     |
| call  | ui/test_references_people.py                   |  4,8s | 9      |
| setup | db/test_repositories.py                        |  4,2s | 38     |
| call  | db/test_migration_004.py                       |  3,0s | 15     |
| call  | db/test_migration_003.py                       |  2,9s | 12     |

Testes individuais mais lentos: `test_property_10_migration_preserves_people_and_expenses`
(8,5s) e os property tests de `test_card_management_vm_properties` (1,1s a 4,5s cada).

## Otimizações aplicadas

1. **Banco template por sessão** (`tests/conftest.py`): `run_migrations` roda uma vez
   em `migrated_template`; cada teste recebe uma cópia do arquivo (`db_url`). As fixtures
   duplicadas em `tests/db`, `tests/ui` e `tests/desktop` foram unificadas. Contrato em
   `tests/test_db_fixtures.py` (head, foreign keys, isolamento do template).
2. **Template nos property tests das migrações 003/004**: o banco semeado em 002/003 é
   montado uma vez por módulo e copiado por exemplo (padrão já usado na 005).
   2,4s → 1,0s cada.
3. **Orçamento Hypothesis dev/ci** (`tests/pbt.py`): property tests com SQLite ou Qt
   usam `pbt_settings(100, ...)`, que limita a 20 exemplos no perfil `dev` (padrão) e
   mantém 100 com `HYPOTHESIS_PROFILE=ci`. Property tests puros não mudaram.
4. **pytest-xdist** com `-n auto --dist loadfile` em `addopts`.

Nenhuma asserção foi removida ou alterada.

## Resultado (868 testes)

| Configuração                    | Tempo  |
|---------------------------------|-------:|
| Baseline, serial                | ~130s  |
| + template (serial)             |   87s  |
| + 003/004 + perfil dev (serial) |   42s  |
| Perfil ci, serial               |   86s  |
| **Padrão: dev + xdist (6 cores)** | **~16s** |
| Perfil ci + xdist               |   41s  |
