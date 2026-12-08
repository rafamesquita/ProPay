# BookFlow

O BookFlow gerencia agendamentos de consultas com FastAPI, PostgreSQL 18 e uma interface Angular opcional. O [enunciado original](CHALLENGE.md) descreve as regras RN01–RN10.

## O que está sendo entregue

| Entrega | O que pode ser avaliado |
| --- | --- |
| API de agendamento | Criação, edição, listagem paginada e exclusão com liberação do horário. A listagem aceita busca por nome ou CPF e filtro por data. |
| Regras de negócio | Validação de CPF, e-mail e horários com fuso. O PostgreSQL rejeita duplicidades e sobreposições para o mesmo profissional, inclusive sob concorrência. |
| Agenda web | Criação, edição, exclusão com confirmação e filtros que consultam a API. A agenda exibe os horários no fuso do navegador. A aba Histórico inclui consultas excluídas. |
| Proteção da API | Token Bearer para as rotas de agendamento, hash fora do Git e limites de tráfego no FastAPI e no Nginx. |
| Ambiente e verificação | Docker Compose, migrations SQL versionadas e testes automatizados com PostgreSQL isolado no GitHub Actions. |
| Contexto para manutenção | O [AGENTS.md](AGENTS.md), o MCP local e a skill de code review orientam futuras mudanças. |

## Demonstração da agenda

A interface Angular usa a API para criar uma consulta, alterar seu horário, buscar pelo nome do cliente e consultar o histórico das alterações. A demonstração usa dados fictícios.

![Demonstração do BookFlow com criação, edição, busca e histórico de uma consulta](docs/assets/bookflow-demo.gif)

## Executar a partir de uma cópia limpa

Use Docker com Docker Compose v2 e Python 3.12 ou superior no host. O Python no host gera o token. O backend e o PostgreSQL rodam em containers. O perfil do frontend também compila o Angular dentro do Docker.

No PowerShell, na raiz do projeto, copie a configuração e gere o token diretamente para a área de transferência.

```powershell
Copy-Item .env.example .env
python scripts/generate_api_token.py | Set-Clipboard
```

No Bash, copie a configuração e guarde em um gerenciador de senhas o valor exibido pelo script.

```bash
cp .env.example .env
python3 scripts/generate_api_token.py
```

O script salva apenas o hash em `.secrets/api/bookflow_token.sha256`. O valor original é necessário para testar as rotas. Executar o script novamente invalida o token anterior.

Suba a API e o banco com um dos comandos abaixo.

```sh
docker compose up --build -d
```

Para subir também a agenda Angular, inclua o perfil `frontend`.

```sh
docker compose --profile frontend up --build -d
docker compose --profile frontend ps -a
```

| Endereço padrão | Como usar |
| --- | --- |
| [Swagger do FastAPI](http://localhost:8000/docs) | Clique em **Authorize** e cole apenas o valor do token. O Swagger acrescenta o prefixo `Bearer`. |
| [Health check](http://localhost:8000/health) | Abra sem token. Espere HTTP `200` com `{"status":"ok","database":"connected"}`. |
| [Agenda Angular](http://localhost:4200) | Abra se tiver subido o perfil `frontend`. Cole o token no campo de acesso. O token fica na memória da página até recarregar ou clicar em **Bloquear agenda**. |

O serviço `migrate` termina com código `0` depois de aplicar o esquema. Em caso de falha, consulte `docker compose logs db migrate api`. Se uma porta estiver ocupada, configure `API_PORT`, `FRONTEND_PORT` ou `POSTGRES_PORT` no `.env` e ajuste os endereços usados nos testes. Se executar a API fora do Docker, ajuste também a porta de `DATABASE_URL`.

Para parar os serviços preservando o banco local, execute `docker compose --profile frontend --profile test down`. Para aplicar migrations explicitamente, execute `docker compose run --rm --build migrate`.

## Teste manual pelo Swagger

Use o exemplo abaixo em `POST /appointments`. Todos os dados são sintéticos. Se já usou esse horário, escolha outra data futura. Guarde o `id` retornado.

```json
{
  "client": {"name": "João de Demonstração", "cpf": "529.982.247-25", "email": "cliente@example.com"},
  "professional": {"name": "Profissional de Demonstração", "cpf": "111.444.777-35"},
  "starts_at": "2099-01-10T14:00:00Z",
  "ends_at": "2099-01-10T15:00:00Z"
}
```

| Passo | Ação | Resultado esperado |
| --- | --- | --- |
| 1 | Deixe o Swagger sem autorização e chame `GET /appointments`. Em seguida, autorize com o token. | Sem token, `401`. |
| 2 | Envie o JSON acima em `POST /appointments`. | `201` com `id`, `created_at` e `updated_at`. O CPF volta com 11 dígitos, e as datas voltam em UTC. |
| 3 | Repita o mesmo POST. Depois tente um horário que comece às `14:30Z` e termine às `15:30Z` para o mesmo profissional. | `409` nos dois casos. |
| 4 | Crie outro agendamento com o mesmo profissional começando às `15:00Z` e terminando às `16:00Z`. Guarde o segundo ID. | `201`. Horários consecutivos são aceitos. |
| 5 | Faça `PUT /appointments/{id}` no primeiro agendamento. Use o JSON completo e mude o nome para `João de Demonstração Atualizado`. Depois tente editar o primeiro para terminar às `15:30Z`. | A primeira edição retorna `200`. A segunda retorna `409`, e uma nova listagem preserva o nome salvo e o horário anterior. |
| 6 | Liste com `GET /appointments`, usando `q=Joao` e `date=2099-01-10`. | `200` com os agendamentos correspondentes. Use `q=529.982.247-25` para testar a busca por CPF. |
| 7 | Exclua o primeiro agendamento com `DELETE /appointments/{id}`, consulte `GET /appointments/history?appointment_id=<id>` e repita o POST original. | A exclusão retorna `204` sem corpo. O histórico ainda mostra os eventos do ID excluído. O novo POST retorna `201` com um novo ID. Você pode excluir os registros de demonstração restantes pelo Swagger. |

Com dois agendamentos ativos, use `page_size=1` e compare `page=1` com `page=2`. Cada resposta traz um item diferente em `items`, com `total` e `total_pages` iguais a `2`, se o teste for feito em um banco vazio antes da criação.

Valide também um CPF com dígito verificador incorreto, um e-mail inválido ou uma data sem fuso. A API responde `422`. No frontend, procure o nome ou CPF usado no teste, filtre pela data e experimente os fluxos de edição e exclusão ao lado de cada item. A agenda consulta a API após uma breve pausa na digitação.

## Referência da API

| Rota | Respostas principais |
| --- | --- |
| `GET /health` | `200` com PostgreSQL acessível ou `503` se indisponível |
| `POST /appointments` | `201` criado, `409` conflito, `422` entrada inválida |
| `GET /appointments` | `200` com uma página ordenada por início e ID, ou `422` para filtros ou paginação inválidos |
| `PUT /appointments/{id}` | `200` atualizado, `404` ID inexistente, `409` conflito, `412` edição desatualizada, `422` entrada inválida |
| `DELETE /appointments/{id}` | `204` excluído sem corpo, `404` ID inexistente ou `422` ID inválido |
| `GET /appointments/history` | `200` com uma página do histórico, ou `422` para ID ou paginação inválidos |

As rotas de agendamento recebem `Authorization: Bearer <token>`. Um token ausente ou inválido retorna `401`. Sem um hash válido configurado, as rotas retornam `503`. Ambas as respostas de autenticação usam um objeto com `detail`.

O Swagger descreve os erros de negócio e de validação com o esquema `ErrorResponse`. O campo `fields` contém os campos envolvidos, como `client.cpf`, ou uma lista vazia se o erro não estiver ligado a um campo específico. POST e PUT documentam `409` (`APPOINTMENT_CONFLICT`) por sobreposição de horários e `413` para corpos acima de 16 KiB. As rotas de agendamento também documentam `429` para o limite de requisições e `500` para falhas de banco. Esses erros usam o mesmo esquema.

Exemplo de resposta `422` para CPF inválido.

```json
{"code": "VALIDATION_ERROR", "message": "Verifique os campos informados.", "fields": ["client.cpf"]}
```

POST e PUT recebem o mesmo formato de JSON. O PUT pode reagendar uma consulta cujo horário original já passou, desde que o início informado seja agora ou no futuro e o novo intervalo respeite as regras de conflito.

Para evitar sobrescrever outra edição, envie no PUT o parâmetro `expected_updated_at` com o valor de `updated_at` recebido ao consultar o agendamento. A agenda faz isso automaticamente. A API compara a versão após obter o bloqueio da linha. Em caso de `412`, a agenda mantém os dados do formulário e permite reabrir a edição com a versão atual. O parâmetro é opcional para clientes existentes.

Os parâmetros de `GET /appointments` são opcionais e podem ser combinados.

| Parâmetro | Comportamento |
| --- | --- |
| `q` | Busca parcial em nome ou CPF do cliente ou profissional. Nome ignora acentos e maiúsculas. O CPF aceita pontos e hífen na busca. |
| `date` | Data de início no formato `AAAA-MM-DD`. |
| `timezone` | Fuso IANA usado com `date`. O padrão é `America/Sao_Paulo`. A agenda envia o fuso do navegador. |
| `page` | Número da página, a partir de 1. O padrão é 1. |
| `page_size` | Agendamentos por página, de 1 a 100. O padrão é 20. |

Combine os parâmetros em uma chamada como `GET /appointments?q=Joao&date=2099-01-10&page=2&page_size=20`. A contagem considera os filtros aplicados. Uma página além da última retorna `200`, com `items` vazio e os mesmos totais. Quando a consulta inteira não tem resultados, `total_pages` vale 0.

```json
{
  "items": [],
  "page": 2,
  "page_size": 20,
  "total": 0,
  "total_pages": 0
}
```

A agenda volta à primeira página ao mudar a busca ou a data e usa **Anterior** e **Próxima** para navegar. O frontend calcula quantas linhas cabem na altura disponível e envia esse valor como `page_size` a cada consulta.

### Histórico de alterações

Chame `GET /appointments/history` para consultar eventos de todos os agendamentos. Use `GET /appointments/history?appointment_id=<uuid>` para restringir a consulta a um agendamento. A agenda aplica esse filtro ao abrir o histórico pela linha do agendamento. Os eventos `created`, `updated` e `deleted` são ordenados do mais recente para o mais antigo e trazem o campo `occurred_at` em UTC. A interface apresenta a hora no fuso do navegador.

Assim como na listagem de agendamentos, `page` começa em 1 e `page_size` aceita de 1 a 100, com padrão de 5. A resposta traz `items`, `page`, `page_size`, `total` e `total_pages`. Uma consulta sem eventos retorna `200`, com `items` vazio e `total_pages` igual a 0. A aba **Histórico** lista os eventos de todos os agendamentos e usa os mesmos controles **Anterior** e **Próxima** da aba **Agendamentos**. Ambas calculam o tamanho da página pela altura disponível. A janela de histórico de um agendamento continua carregando cinco eventos por vez conforme a rolagem.

Uma edição lista os campos alterados em `changes`. Nomes e horários incluem os valores `before` e `after`. Alterações de CPF ou e-mail indicam só o campo. Repetir um PUT idêntico preserva o `updated_at` e não cria evento. As operações e o histórico são gravados na mesma transação, então uma edição rejeitada não gera registro.

Depois de excluir um agendamento, o histórico continua disponível pela API usando seu ID. Cada evento inclui `appointment` no mesmo formato da listagem, com o estado salvo na criação, na edição ou imediatamente antes da exclusão. O token compartilhado não identifica o autor da alteração.

## Testes automatizados

Com Python 3.12+ e uv, execute na raiz. A suíte sem integração roda sem Docker, PostgreSQL ou token real.

```sh
uv sync --locked
uv run --locked pytest -m "not integration"
```

Para rodar a suíte completa, copie a configuração de ambiente conforme a seção de execução e inicie só o banco de testes.

```sh
docker compose --profile test up -d --wait db-test
```

Configure a URL e rode a suíte no PowerShell.

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://bookflow_test:bookflow_test@127.0.0.1:55432/bookflow_test"
uv run --locked pytest
```

No Bash, passe a URL na mesma chamada.

```bash
TEST_DATABASE_URL=postgresql+psycopg://bookflow_test:bookflow_test@127.0.0.1:55432/bookflow_test uv run --locked pytest
```

Se quiser rodar só a integração, acrescente `-m integration`. Se mudar `TEST_POSTGRES_PORT`, use a mesma porta na URL. A fixture exige uma URL para `bookflow_test`, cria um banco com nome aleatório, aplica as migrations e remove esse banco temporário ao final. O serviço `db-test` usa armazenamento temporário. Para pará-lo, rode `docker compose --profile test stop db-test`.

| Área | Arquivo e cenários |
| --- | --- |
| Domínio | [Testes de agendamento sem banco](tests/test_appointment_domain.py) cobrem limites do intervalo, versão e proteção de CPF e e-mail na lista de mudanças. |
| Validação | [Testes de entrada](tests/test_appointment_validation.py) cobrem datas passadas, intervalos inválidos, fuso obrigatório e dados de cliente e profissional. |
| PostgreSQL | [Testes de agendamento](tests/test_appointments.py) cobrem persistência, ordenação, filtros, conflitos, adjacência, exclusão e rollback. Os cenários concorrentes verificam que só uma reserva incompatível é gravada e que edições concorrentes preservam a sequência do histórico. A suíte também verifica a restrição ao gravar diretamente no PostgreSQL, a equivalência de fusos e a paginação filtrada. |
| Token | [Testes de autenticação](tests/test_auth.py) cobrem token ausente ou inválido, configuração ausente e invalidação do token ao trocar o hash. |
| Limites | [Testes do limitador](tests/test_rate_limit.py) cobrem `429`, reposição da cota, limite global e independência entre origens. |
| Health | [Testes de saúde](tests/test_health.py) cobrem banco acessível e resposta pública de erro sem detalhes internos. |

O [workflow de CI](.github/workflows/ci.yaml) roda o backend e o MCP com PostgreSQL descartável. Também executa os testes de horário do Angular, valida o Compose e verifica a página e as rotas da API via Nginx.

Para compilar somente o frontend fora do Docker, use Node.js 22.12+ da série 22. Em `frontend/`, rode `npm ci`, `npm test` e `npm run build`. Os testes de frontend verificam horários locais que não existem ou ocorrem duas vezes durante mudanças no fuso. Para desenvolver com atualização automática, rode `npm start` com a API na porta 8000. Para rodar essa API fora do container, inicie `docker compose up -d --wait db`, aplique `uv run python -m app.migrate` e execute `uv run uvicorn app.main:app --reload --no-proxy-headers --no-access-log --limit-concurrency 128`.

## Arquitetura e decisões

A API aplica Domain-Driven Design (DDD) ao contexto de agendamentos. O domínio expressa as regras usando os conceitos do desafio. A camada de aplicação chama o repositório por um contrato Python e coordena a transação. O FastAPI traduz HTTP para esses casos de uso, e o SQLAlchemy Core implementa o acesso ao PostgreSQL.

| Componente | Responsabilidade |
| --- | --- |
| [HTTP de agendamentos](app/modules/appointments/http/) | Rotas, schemas, validação do formato de entrada e tradução dos erros de agendamento para HTTP. |
| [HTTP compartilhado](app/http/) | Autenticação, limites, health check e tratamento de erros da aplicação. |
| [Domínio de agendamentos](app/modules/appointments/domain/appointments.py) | Entidade e dados de agendamento, regras de horário e edição, Value Objects de CPF e período e comparação de alterações. Independe de FastAPI e SQLAlchemy. |
| [Aplicação](app/modules/appointments/application/appointments.py) | Casos de uso de criação, edição, exclusão, listagem e histórico. Coordena a unidade de trabalho pelo contrato do repositório. |
| [Repositório PostgreSQL](app/modules/appointments/infrastructure/appointments.py) | Implementação do contrato com SQL parametrizado, trava de linha, filtros, paginação e tradução de conflitos do banco. |
| [Composição](app/main.py) e [dependências](app/modules/appointments/dependencies.py) | Montam a API FastAPI e injetam o repositório PostgreSQL nos casos de uso. |
| [Migrations](migrations/) | `001` cria os agendamentos e a restrição de sobreposição com `btree_gist`. `002` habilita `unaccent` para a busca. `003` cria a tabela e o índice do histórico. O papel que aplica as migrations precisa poder criar as extensões. |
| [Frontend](frontend/src/) e [Nginx](frontend/nginx.conf) | Os [componentes Angular](frontend/src/components/) cuidam da tela e usam o [serviço HTTP](frontend/src/services/appointments-api.service.ts). Nginx encaminha `/api/` e limita o tráfego no proxy. |

**Padrões de projeto.** `Cpf` valida os dígitos verificadores e guarda a forma canônica. `AppointmentPeriod` exige fuso, converte para UTC e rejeita duração zero ou negativa. O caso de uso valida o início contra o relógio recebido. O Repository concentra o SQL, e a unidade de trabalho delimita a gravação do agendamento e do histórico na mesma conexão e transação. No Angular, a tela usa Injeção de Dependência para receber o serviço HTTP. A busca observa os filtros com RxJS e usa `switchMap` para cancelar a consulta anterior ao aplicar uma busca nova.

**Atualização do banco.** Aplique as migrations em ordem com o serviço `migrate`. Ao atualizar uma instalação anterior ao histórico, a migration `003` preserva os agendamentos já gravados. O histórico começa com os eventos registrados após a migration.

**Concorrência.** O PostgreSQL usa uma constraint de exclusão por CPF do profissional e faixa `[início, fim)`. O início pertence ao intervalo, e o término fica de fora. Isso permite horários consecutivos e bloqueia sobreposições mesmo com transações simultâneas. Se a constraint for violada durante uma edição, a transação é revertida e a API retorna `409`. Se o banco detectar um deadlock, a escrita é repetida uma vez em nova transação.

**Datas e busca.** Os horários são gravados em `timestamptz` e retornam em UTC. A API converte a data do filtro em um intervalo entre meias-noites no fuso solicitado antes de consultar. A busca de nomes usa `unaccent` no PostgreSQL, e o filtro de CPF usa os dígitos normalizados.

**Logs de acesso.** O proxy registra o caminho da API sem os parâmetros da busca. O Uvicorn roda com seu log de acesso desativado na configuração do Docker.

**Limites de tráfego.** No Compose, o Nginx aplica os limites por IP e global na entrada do frontend. A API aplica somente sua cota global às conexões que chegam do endereço reservado ao Nginx na rede `frontend_proxy`. Conexões diretas continuam sujeitas às cotas por IP e global da API. A identificação usa o IP da conexão TCP, com cabeçalhos de encaminhamento desativados. Se a sub-rede padrão conflitar com outra rede local, ajuste `BOOKFLOW_PROXY_SUBNET` e `BOOKFLOW_TRUSTED_PROXY_IP` juntos.

**Limites.** O FastAPI permite 20 requisições por segundo por IP de conexão, com rajada de 40, e 80 por segundo no total por processo, com rajada de 120. Ajuste `BOOKFLOW_IP_RATE`, `BOOKFLOW_IP_BURST`, `BOOKFLOW_GLOBAL_RATE` e `BOOKFLOW_GLOBAL_BURST` no `.env`. O Nginx limita `/api/` a 12 por segundo por IP, com rajada de 24, e 60 por segundo no total, com rajada de 90. O Nginx e a API aceitam até 16 KiB no corpo de POST e PUT. Um corpo maior recebe `413`; ao alcançar a cota de requisições, o cliente recebe `429` com `Retry-After`.

## Limitações e possíveis evoluções

- Inserções ou exclusões entre chamadas podem deslocar itens entre páginas numeradas. Para volumes maiores ou listas com muitas alterações, paginação por cursor é uma evolução possível.
- A exclusão é definitiva e preserva os eventos de histórico. Um fluxo de cancelamento poderia manter o agendamento com um estado próprio.
- O token dá acesso às operações de agendamento. Uma entrega com vários operadores pode usar credenciais individuais e permissões. Fora de localhost, use HTTPS. Os limites de tráfego são por instância e uma implantação pública deve tratar ataques volumétricos na borda.

## Uso de IA

A IA ajudou a revisar o plano, implementar backend e frontend, escrever testes e documentar as decisões. O MCP foi testado com um cliente local via `stdio`, que descobriu as ferramentas, leu o guia e executou os testes. A ferramenta de testes também foi validada com a suíte completa em PostgreSQL descartável. O [AGENTS.md](AGENTS.md) descreve os pontos de entrada, as invariantes, os padrões de código e a convenção de commits.

### Revisão de código antes do commit

O `AGENTS.md` orienta o agente a usar a skill [`bookflow-code-review`](.agents/skills/bookflow-code-review/SKILL.md) antes de um commit. Ela revisa o conteúdo preparado no Git com foco no contrato HTTP, nas regras RN01–RN10 e na integridade dos dados no PostgreSQL, incluindo concorrência, rollback e migrations. O agente roda os testes pertinentes e registra os achados por gravidade, com arquivo e linha.

Para pedir uma revisão manualmente, invoque `$bookflow-code-review` ou peça ao agente para seguir o arquivo da skill.

### MCP local para manutenção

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
| `project_context` | `document` aceita `agents` (padrão), `readme`, `challenge` ou `review` (skill de revisão). Devolve o caminho e o conteúdo do documento selecionado. |
| `check_environment` | Verifica o health da API, a página Angular e a conexão TCP com a porta do banco de testes. Devolve apenas estados e portas. |
| `run_backend_tests` | `suite` aceita `unit` (padrão), `integration` ou `all`. Executa um comando fixo e devolve o resultado e as contagens, sem repassar a saída bruta dos testes. |

As portas padrão são 8000, 4200 e 55432. Se tiver alterado o Compose, passe `BOOKFLOW_MCP_API_PORT`, `BOOKFLOW_MCP_FRONTEND_PORT` ou `BOOKFLOW_MCP_TEST_DB_PORT` no ambiente do cliente MCP. As verificações usam apenas loopback. Para `integration` ou `all`, inicie previamente o serviço descartável `db-test`. O processo do pytest recebe a configuração do banco descartável em um ambiente restrito, sem o token da API nem a URL do banco principal.

Para verificar a integração pelo transporte real, rode `uv run --locked --group mcp pytest tests/mcp_stdio.py`.
