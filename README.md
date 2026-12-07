# BookFlow

API backend para gerenciamento de agendamentos de consultas.

Este repositório é a **base inicial** do desafio técnico. Ele contém apenas a aplicação FastAPI mínima, a conexão com o PostgreSQL e um endpoint de health check. O enunciado completo está em [CHALLENGE.md](CHALLENGE.md).

## Pré-requisitos

- [Python 3.12](https://www.python.org/downloads/) ou superior
- [uv](https://docs.astral.sh/uv/getting-started/installation/) para gerenciar o ambiente e as dependências
- [Docker](https://docs.docker.com/get-started/get-docker/) com Docker Compose v2

> O `uv` é usado aqui por conveniência. O `pyproject.toml` é padrão, então `pip` e `venv` também funcionam (veja a seção "Sem uv").

## Instalação das dependências

```bash
uv sync
```

O comando cria o ambiente virtual em `.venv/` e instala as dependências da aplicação e de desenvolvimento, nas versões fixadas em `uv.lock`.

## Configuração das variáveis de ambiente

```bash
cp .env.example .env
```

| Variável | Uso |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Credenciais do container PostgreSQL (somente desenvolvimento local). |
| `POSTGRES_PORT` | Porta do host mapeada para o PostgreSQL. Padrão: `5432`. |
| `DATABASE_URL` | URL de conexão usada pela aplicação, no formato `postgresql+psycopg://usuario:senha@host:porta/banco`. |

Se a porta `5432` já estiver em uso, altere `POSTGRES_PORT` e a porta em `DATABASE_URL`.

O arquivo `.env` está no `.gitignore` e não deve ser versionado.

## Executar a API e o PostgreSQL em containers

Com o `.env` preparado, rode na raiz do repositório.

```bash
docker compose up --build -d
curl -i http://localhost:8000/health
```

A API espera o PostgreSQL ficar saudável. O health check retorna HTTP `200` quando a conexão está disponível. Se a porta `8000` estiver em uso, ajuste `API_PORT` no `.env` e use a nova porta para acessar a API. Dentro do Compose, a API conecta ao serviço `db` na porta `5432`.

## Executar a API no host

Suba apenas o PostgreSQL.

```bash
docker compose up -d --wait db
```

Os dados ficam persistidos no volume `pgdata`.

## Execução da API

```bash
uv run uvicorn app.main:app --reload
```

A API fica disponível em http://localhost:8000.

## Documentação Swagger

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- Esquema OpenAPI: http://localhost:8000/openapi.json

## Verificação do health check

```bash
curl -i http://localhost:8000/health
```

Com o banco disponível, a resposta é:

```json
{"status": "ok", "database": "connected"}
```

Com o banco indisponível, a resposta é:

```json
{"status": "error", "database": "unavailable"}
```

## Execução dos testes

```bash
uv run pytest
```

Os testes estão em `tests/test_health.py`:

- `test_health_returns_ok_when_database_is_available` usa o **banco real**, então o PostgreSQL do `compose.yaml` precisa estar em execução e o `.env` configurado. Sem o banco, esse teste falha (de propósito, não é ignorado).
- `test_health_returns_503_without_internal_details_when_database_is_down` substitui a função de ping por uma que simula falha (`monkeypatch`) e não depende do banco.

## Encerramento do ambiente

```bash
# Parar a API: Ctrl+C no terminal do uvicorn

docker compose down       # remove os containers e mantém os dados
docker compose down -v    # remove os containers e o volume com os dados
```

## Sem uv

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e . pytest httpx2
uvicorn app.main:app --reload
pytest
```

Nesse modo as versões não seguem o `uv.lock`.

## Estrutura atual

```text
app/
  config.py     # leitura das variáveis de ambiente
  database.py   # engine SQLAlchemy e verificação de conectividade
  main.py       # aplicação FastAPI e endpoint /health
tests/
  test_health.py
Dockerfile      # imagem da API
compose.yaml    # API e PostgreSQL para desenvolvimento local
```
