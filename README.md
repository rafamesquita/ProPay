# BookFlow

API backend para gerenciamento de agendamentos de consultas.

Esta etapa do desafio entrega a criação, a edição, a listagem e a exclusão de agendamentos em FastAPI e PostgreSQL. O enunciado completo está em [CHALLENGE.md](CHALLENGE.md).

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

O Compose espera o PostgreSQL ficar saudável, aplica a migration inicial e inicia a API. O health check retorna HTTP `200` quando a conexão está disponível. Se a porta `8000` estiver em uso, ajuste `API_PORT` no `.env` e use a nova porta para acessar a API. Dentro do Compose, a API conecta ao serviço `db` na porta `5432`.

## Executar a API no host

Suba apenas o PostgreSQL.

```bash
docker compose up -d --wait db
uv run --locked python -m app.migrate
```

Os dados ficam persistidos no volume `pgdata`.

## Execução da API

```bash
uv run uvicorn app.main:app --reload
```

A API fica disponível em http://localhost:8000.

## Autenticação da API

Gere o token na raiz do repositório com `python scripts/generate_api_token.py`. No PowerShell, acrescente `| Set-Clipboard` para copiar o token diretamente. O script salva apenas o hash em `.secrets/api/bookflow_token.sha256`. Gere outro token para revogar o anterior. Guarde o valor original fora do Git.

No Swagger, clique em **Authorize** e informe o token. Um cliente HTTP deve enviá-lo em `Authorization: Bearer <token>`. As rotas de agendamento retornam `401` para credencial ausente ou inválida e `503` se o hash ainda não estiver configurado. `GET /health` é público.

## Executar a agenda Angular

Com o `.env` preparado, gere um token conforme a seção **Autenticação da API** e suba o perfil do frontend:

```bash
docker compose --profile frontend up --build -d
```

Abra [localhost:4200](http://localhost:4200) e informe o token. Na agenda, você pode criar, listar, editar e excluir consultas, buscar por nome ou CPF e filtrar por data. Consultas já iniciadas ficam com a edição desabilitada. A API aplica os filtros e pagina os resultados. A quantidade de itens por página se ajusta à altura da janela. O filtro por data usa o fuso horário do navegador. O token fica em memória e é descartado ao bloquear ou recarregar a agenda.

O Nginx encaminha `/api/` à FastAPI. Se a porta `4200` já estiver em uso, defina `FRONTEND_PORT` no `.env`.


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

## Criar um agendamento

Use `POST /appointments` no Swagger. Envie nome, CPF e e-mail do cliente, nome e CPF do profissional e um intervalo futuro com fuso horário. A API retorna `201` na criação, `422` para dados inválidos e `409` para horários sobrepostos do mesmo profissional.

## Editar um agendamento

Use `PUT /appointments/{appointment_id}` com os dados completos da consulta. A API devolve `200` ao salvar uma edição válida. Envie `expected_updated_at` com a versão que você leu para detectar alterações concorrentes. Uma versão antiga retorna `412`. Uma sobreposição ou um agendamento já iniciado retorna `409` e preserva a consulta gravada.

## Listar agendamentos

Use `GET /appointments` para receber a lista de consultas em ordem crescente de início. Quando duas consultas têm o mesmo início, o identificador desempata a ordem. A resposta inclui `items`, `page`, `page_size`, `total` e `total_pages`. Use `page` a partir de 1 e `page_size` entre 1 e 100 (padrão 20). Uma página sem resultados devolve `200` com `items` vazio.

Use `q` para buscar por nome ou CPF do cliente ou profissional. O filtro `date` aceita uma data no formato `AAAA-MM-DD` e interpreta o início da consulta no fuso IANA de `timezone`, por padrão `America/Sao_Paulo`. A API combina os filtros antes de contar e paginar. A migration `002` habilita a busca por nome sem distinguir acentos.

## Excluir um agendamento

Use `DELETE /appointments/{appointment_id}`. Uma exclusão bem-sucedida retorna `204` sem corpo e libera o horário. Um identificador válido sem agendamento retorna `404`.

## Consultar o histórico de agendamentos

Use `GET /appointments/history` com o token Bearer. O filtro opcional `appointment_id` retorna os eventos de uma consulta, mesmo após sua exclusão. Use `page` a partir de 1 e `page_size` de 1 a 100 (padrão 5). Os eventos mais recentes vêm primeiro.

Cada evento registra a operação, a data em UTC, os dados do agendamento no momento do evento e os campos alterados. Na edição, o histórico registra os valores anterior e novo de nomes e horários. Para CPF e e-mail, a lista de mudanças indica apenas o campo alterado. Uma edição sem mudanças mantém a versão e o histórico. A alteração e o evento são gravados na mesma transação.

A migration adiciona o histórico sem gerar eventos retroativos. Uma consulta que já existia pode ter histórico vazio.

## Limites da API

O FastAPI limita o tráfego por IP da conexão e por processo. Os padrões são 20 requisições por segundo por IP com rajada de 40, e 80 por segundo no total com rajada de 120. Ajuste `BOOKFLOW_IP_RATE`, `BOOKFLOW_IP_BURST`, `BOOKFLOW_GLOBAL_RATE` e `BOOKFLOW_GLOBAL_BURST` no `.env`. A API devolve `429` com `Retry-After` ao exceder a cota, e `413` para corpos de POST ou PUT acima de 16 KiB. Esses limites protegem o processo da API. Ataques volumétricos exigem mitigação na borda.

## Execução dos testes

```bash
uv run --locked pytest -m "not integration"
```

Para testar persistência e concorrência, inicie o PostgreSQL descartável.

```bash
docker compose --profile test up -d --wait db-test
```

Configure `TEST_DATABASE_URL` como `postgresql+psycopg://bookflow_test:bookflow_test@127.0.0.1:55432/bookflow_test` e execute `uv run --locked pytest`. A suíte cria um banco isolado, aplica as migrations e remove o banco ao terminar.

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
  domain/          # modelos e regras de agendamento
  application/     # caso de uso e contrato do repositório
  infrastructure/  # PostgreSQL e configuração
  http/            # rotas e validação dos pedidos
  main.py          # composição da API
migrations/        # esquema PostgreSQL
tests/             # testes unitários e de integração
Dockerfile      # imagem da API
compose.yaml    # API e PostgreSQL para desenvolvimento local
```

## MCP local para manutenção

O [servidor MCP](bookflow_mcp.py) roda via `stdio` como ferramenta opcional de desenvolvimento, separado da API e do Docker. Na raiz, inicie com `uv run --locked --group mcp python -m bookflow_mcp`. O processo espera mensagens do cliente MCP, então no terminal ele fica aguardando em vez de exibir um menu.

Configure um cliente MCP local para iniciar este comando. Em clientes com formato `mcpServers`, use a estrutura abaixo, substituindo o caminho pelo diretório absoluto do projeto.

```json
{
  "mcpServers": {
    "bookflow": {
      "command": "uv",
      "args": ["--directory", "<caminho absoluto do BookFlow>", "run", "--locked", "--group", "mcp", "python", "-m", "bookflow_mcp"]
    }
  }
}
```

| Ferramenta | Entrada e retorno |
| --- | --- |
| `project_context` | `document` aceita `agents` (padrão), `readme` ou `challenge`. Devolve o caminho e o conteúdo do documento selecionado. |
| `check_environment` | Verifica o health da API, a página Angular e a conexão TCP com a porta do banco de testes. Devolve apenas estados e portas. |
| `run_backend_tests` | `suite` aceita `unit` (padrão), `integration` ou `all`. Executa um comando fixo e devolve o resultado e as contagens, sem repassar a saída bruta dos testes. |

As portas padrão são 8000, 4200 e 55432. Se tiver alterado o Compose, passe `BOOKFLOW_MCP_API_PORT`, `BOOKFLOW_MCP_FRONTEND_PORT` ou `BOOKFLOW_MCP_TEST_DB_PORT` no ambiente do cliente MCP. As verificações usam apenas loopback. Para `integration` ou `all`, inicie previamente o serviço descartável `db-test`. A execução dos testes usa a configuração do banco descartável. O processo do pytest recebe um ambiente restrito, sem o token da API nem a URL do banco principal.

Para verificar a integração pelo transporte real, rode `uv run --locked --group mcp pytest tests/mcp_stdio.py`.
