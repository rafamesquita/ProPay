# Trabalhando no BookFlow

## Por onde começar

1. Leia [CHALLENGE.md](CHALLENGE.md) para entender RN01–RN10 e [README.md](README.md) para conhecer o contrato entregue e os comandos do ambiente. Preserve o enunciado original.
2. Consulte `git status --short` e preserve alterações existentes. Identifique a rota, a regra e o teste mais próximos antes de editar.
3. Siga o fluxo interface HTTP → casos de uso → domínio e contrato do repositório. Conecte a implementação PostgreSQL em `app/modules/appointments/dependencies.py`. Mantenha FastAPI e SQLAlchemy fora do domínio e da camada de aplicação.

## Mapa do código

| Mudança | Comece por |
| --- | --- |
| Contrato HTTP | [app/modules/appointments/http/routes.py](app/modules/appointments/http/routes.py), [app/modules/appointments/http/schemas.py](app/modules/appointments/http/schemas.py) e [tests/test_appointment_validation.py](tests/test_appointment_validation.py) |
| Regras de agendamento e edição | [app/modules/appointments/domain/appointments.py](app/modules/appointments/domain/appointments.py) e [tests/test_appointment_domain.py](tests/test_appointment_domain.py) |
| Casos de uso, persistência, concorrência e histórico | [app/modules/appointments/application/appointments.py](app/modules/appointments/application/appointments.py), [app/modules/appointments/infrastructure/appointments.py](app/modules/appointments/infrastructure/appointments.py), [migrations/](migrations/) e [tests/test_appointments.py](tests/test_appointments.py) |
| Token, limites, erros e saúde | [app/http/](app/http/), [app/main.py](app/main.py) e os testes correspondentes |
| Contrato HTTP consumido pela agenda | [Serviço Angular](frontend/src/services/appointments-api.service.ts) |
| Formulários, histórico e navegação | [Componentes Angular](frontend/src/components/) e [horários locais](frontend/src/local-time.ts) |
| Ambiente e validação automática | [compose.yaml](compose.yaml), [frontend/nginx.conf](frontend/nginx.conf), [migrations/](migrations/) e [CI](.github/workflows/ci.yaml) |

## Como implementar uma funcionalidade nova

1. **Defina o comportamento.** Localize uma operação semelhante no mapa acima e confirme a rota, os parâmetros, a resposta, os erros e as RN afetadas. Se a tarefa deixar em aberto uma decisão de produto que muda o contrato ou os dados persistidos, peça essa decisão antes de editar.
2. **Coloque cada regra na camada responsável.** No módulo afetado, use `http/` para o contrato e o formato de entrada, `domain/` para as regras e `application/` para o caso de uso e a transação. Reutilize os Value Objects do módulo. Ligue os adaptadores concretos na composição de dependências.
3. **Adapte a persistência quando necessário.** Se o caso de uso precisar de uma operação nova, atualize o contrato do repositório e a implementação em `infrastructure/` dentro do módulo. Use SQL parametrizado. Se o esquema mudar, crie uma migration numerada e valide tanto a instalação limpa quanto a atualização de um banco descartável com dados da versão anterior.
4. **Acompanhe o contrato até o consumidor.** Preserve o comportamento existente nos caminhos fora do escopo. Se a Agenda Angular consumir o contrato alterado, atualize as chamadas em `appointments-api.service.ts` e confira o fluxo na interface. Mantenha filtros, ordenação e paginação na API.
5. **Valide pelas camadas tocadas.** Teste regras no domínio sem banco e valide entradas, status e respostas pela interface HTTP. Use PostgreSQL descartável para conferir consultas, persistência, rollback e concorrência quando a mudança afetar esses comportamentos.

Como referência, a listagem passa pela rota HTTP, pelo serviço de agendamentos e pelo repositório PostgreSQL. O schema HTTP define a resposta. A filtragem, a ordenação, a contagem e a paginação ficam no SQL.

## Como introduzir um módulo

- Implemente extensões da agenda em `app/modules/appointments/`. Quando uma capacidade tiver responsabilidades e regras próprias ou a tarefa pedir um módulo, defina quais dados e operações ele controla e adicione as camadas necessárias.
- Use casos de uso ou contratos explícitos para integrar módulos. Cada módulo aplica suas regras e controla a gravação dos próprios dados. Registre as rotas no `app/main.py` e mantenha autenticação, limites e conexão com o banco nas camadas compartilhadas da API.
- Verifique os contratos e as regras já existentes no fluxo completo. Cubra a integração entre módulos quando ela fizer parte do comportamento solicitado.

## Padrões de código

- **Python.** Use `snake_case` para funções e variáveis, `PascalCase` para classes e anotações de tipo nos contratos entre camadas. Prefira funções pequenas e nomes do domínio usados no enunciado. Reutilize entidades, Value Objects e schemas antes de criar novas representações.
- **API e PostgreSQL.** Use schemas Pydantic na interface HTTP, SQL parametrizado no repositório e o contrato da aplicação para delimitar transações. Mantenha os códigos e os corpos de resposta alinhados ao OpenAPI.
- **Angular.** Centralize chamadas em `AppointmentsApiService` e tipifique o contrato HTTP. O componente cuida do estado e da apresentação. As regras de negócio, os filtros e a paginação ficam na API.
- **Testes.** Nomeie cenários pelo comportamento esperado. Para concorrência, sincronize requisições ou transações com uma barreira. Use dados fictícios e PostgreSQL descartável nos testes que acessam o banco.

## Padrão de commits

Use Conventional Commits em inglês, no formato `tipo(escopo): ação no imperativo`. Omita o escopo quando o assunto já for claro, como em `ci: validate BookFlow on GitHub Actions`. Exemplos do projeto:

- `feat(api): record appointment history`
- `feat(frontend): display appointment history`
- `test(api): cover appointment concurrency and persistence edge cases`
- `docs(agent): document BookFlow architecture and workflow`

Use `feat` para funcionalidades, `fix` para correções, `refactor` para reorganização sem alteração de comportamento, `test` para cobertura, `docs` para documentação e orientações a agentes, `ci` para automação e `chore` para manutenção. Mantenha um objetivo por commit. Inclua os testes e a migration que sustentam aquele objetivo quando aplicável. Revise o conteúdo preparado no índice antes de commitar.

## Invariantes a preservar

- Use os Value Objects `Cpf` e `AppointmentPeriod` para a forma canônica do CPF e para períodos com fuso e duração positiva. A API devolve instantes em UTC. O filtro de data usa a data de início no fuso solicitado.
- A constraint de exclusão do PostgreSQL impede sobreposição para o mesmo profissional, inclusive com requisições concorrentes. A faixa `[início, fim)` permite horários consecutivos.
- Na edição, preserve o bloqueio de linha antes de verificar `expected_updated_at`. Uma falha ou edição obsoleta deve deixar os dados originais intactos. Grave a alteração e o evento de histórico na mesma transação.
- Conte e filtre no PostgreSQL antes de paginar. Na agenda, ordene por início e ID. No histórico, ordene por data do evento e ID, do mais recente para o mais antigo.
- Rotas de agendamento exigem token. O `/health` fica público. Use dados sintéticos e proteja o token, o hash, o `.env`, CPFs e e-mails em logs, testes e commits.
- Alterações de esquema entram em uma migration numerada nova. Mantenha o Compose padrão apto a rodar somente a API e o banco, com o Angular no perfil `frontend`.

## Validação e entrega

Antes de um commit solicitado ou em uma revisão da API, use a skill [bookflow-code-review](.agents/skills/bookflow-code-review/SKILL.md).

- Backend sem banco — `uv run --locked pytest -m "not integration"`.
- Persistência e concorrência — suba o serviço descartável `db-test`, configure `TEST_DATABASE_URL` conforme o README e rode `uv run --locked pytest`. A suíte cria um banco isolado por execução.
- Frontend — em `frontend/`, rode `npm ci`, `npm test` e `npm run build`.
- Contrato ou operação — atualize exemplos do README quando o comportamento mudar. Ao mudar respostas HTTP, mantenha os modelos e status do OpenAPI em `app/modules/appointments/http/routes.py` e `app/modules/appointments/http/schemas.py` alinhados aos corpos reais da API.
- Antes de concluir, confira o caminho alterado pelo ponto de entrada normal, revise o diff e registre os testes executados e as verificações pendentes. Antes de um push autorizado, confira o endereço e a branch com `git remote -v` e `git status --short --branch`. Use o destino indicado na solicitação.

## MCP local

Em um cliente com o [MCP do BookFlow](README.md#mcp-local-para-manutenção), use `project_context` para consultar o contexto, `check_environment` para verificar os serviços locais e `run_backend_tests` para executar as suítes predefinidas. O README explica como conectar o cliente e configurar o banco descartável para integração.
