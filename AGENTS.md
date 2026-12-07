# Trabalhando no BookFlow

## Por onde começar

1. Leia [CHALLENGE.md](CHALLENGE.md) para entender RN01–RN10 e [README.md](README.md) para conhecer o contrato entregue e os comandos do ambiente. Preserve o enunciado original.
2. Consulte `git status --short` e preserve alterações existentes. Identifique a rota, a regra e o teste mais próximos antes de editar.
3. Siga o fluxo interface HTTP → casos de uso → domínio e contrato do repositório. Conecte a implementação PostgreSQL em `app/dependencies.py`. Mantenha FastAPI e SQLAlchemy fora do domínio e da camada de aplicação.

## Mapa do código

| Mudança | Comece por |
| --- | --- |
| Contrato HTTP | [app/http/routes.py](app/http/routes.py), [app/http/schemas.py](app/http/schemas.py) e [tests/test_appointment_validation.py](tests/test_appointment_validation.py) |
| Regras de agendamento e edição | [app/domain/appointments.py](app/domain/appointments.py) e [tests/test_appointment_domain.py](tests/test_appointment_domain.py) |
| Casos de uso, persistência, concorrência e histórico | [app/application/appointments.py](app/application/appointments.py), [app/infrastructure/appointments.py](app/infrastructure/appointments.py), [migrations/](migrations/) e [tests/test_appointments.py](tests/test_appointments.py) |
| Token, limites, erros e saúde | [app/http/](app/http/), [app/main.py](app/main.py) e os testes correspondentes |
| Contrato HTTP consumido pela agenda | [Serviço Angular](frontend/src/appointments-api.service.ts) |
| Formulários, horários locais e navegação | [frontend/src/main.ts](frontend/src/main.ts), [frontend/src/agenda.html](frontend/src/agenda.html) e [frontend/src/local-time.ts](frontend/src/local-time.ts) |
| Ambiente e validação automática | [compose.yaml](compose.yaml), [frontend/nginx.conf](frontend/nginx.conf), [migrations/](migrations/) e [CI](.github/workflows/ci.yaml) |

## Como implementar uma funcionalidade nova

1. **Defina o comportamento.** Localize uma operação semelhante no mapa acima e confirme a rota, os parâmetros, a resposta, os erros e as RN afetadas. Se a tarefa deixar em aberto uma decisão de produto que muda o contrato ou os dados persistidos, peça essa decisão antes de editar.
2. **Coloque cada regra na camada responsável.** Use `app/http/` para o contrato e o formato de entrada. Modele regras de negócio em `app/domain/`, reutilizando os Value Objects. Coordene o caso de uso e a transação em `app/application/`. Ligue adaptadores concretos em `app/dependencies.py`.
3. **Adapte a persistência quando necessário.** Se o caso de uso precisar de uma operação nova, atualize o contrato do repositório e sua implementação em `app/infrastructure/`. Use SQL parametrizado. Se o esquema mudar, crie uma migration numerada e valide tanto a instalação limpa quanto a atualização de um banco descartável com dados da versão anterior.
4. **Acompanhe o contrato até o consumidor.** Preserve o comportamento existente nos caminhos fora do escopo. Se a Agenda Angular consumir o contrato alterado, atualize as chamadas em `appointments-api.service.ts` e confira o fluxo na interface. Mantenha filtros, ordenação e paginação na API.
5. **Valide pelas camadas tocadas.** Teste regras no domínio sem banco e valide entradas, status e respostas pela interface HTTP. Use PostgreSQL descartável para conferir consultas, persistência, rollback e concorrência quando a mudança afetar esses comportamentos.

Como referência, a listagem passa pela rota HTTP, pelo serviço de agendamentos e pelo repositório PostgreSQL. O schema HTTP define a resposta. A filtragem, a ordenação, a contagem e a paginação ficam no SQL.

## Invariantes a preservar

- Use os Value Objects `Cpf` e `AppointmentPeriod` para a forma canônica do CPF e para períodos com fuso e duração positiva. A API devolve instantes em UTC. O filtro de data usa a data de início no fuso solicitado.
- A constraint de exclusão do PostgreSQL impede sobreposição para o mesmo profissional, inclusive com requisições concorrentes. A faixa `[início, fim)` permite horários consecutivos.
- Na edição, preserve o bloqueio de linha antes de verificar `expected_updated_at`. Uma falha ou edição obsoleta deve deixar os dados originais intactos. Grave a alteração e o evento de histórico na mesma transação.
- Conte e filtre no PostgreSQL antes de paginar. Use início e ID para desempatar a lista de agendamentos.
- Rotas de agendamento exigem token. O `/health` fica público. Use dados sintéticos e proteja o token, o hash, o `.env`, CPFs e e-mails em logs, testes e commits.
- Alterações de esquema entram em uma migration numerada nova. Mantenha o Compose padrão apto a rodar somente a API e o banco, com o Angular no perfil `frontend`.

## Validação e entrega

Antes de um commit solicitado ou em uma revisão da API, use a skill [bookflow-code-review](.agents/skills/bookflow-code-review/SKILL.md).

- Backend sem banco — `uv run --locked pytest -m "not integration"`.
- Persistência e concorrência — suba o serviço descartável `db-test`, configure `TEST_DATABASE_URL` conforme o README e rode `uv run --locked pytest`. A suíte cria um banco isolado por execução.
- Frontend — em `frontend/`, rode `npm ci`, `npm test` e `npm run build`.
- Contrato ou operação — atualize exemplos do README quando o comportamento mudar. Ao mudar respostas HTTP, mantenha os modelos e status do OpenAPI em `app/http/routes.py` e `app/http/schemas.py` alinhados aos corpos reais da API.
- Antes de concluir, confira o caminho alterado pelo ponto de entrada normal, revise o diff e registre os testes executados e as verificações pendentes. Antes de um push autorizado, confira o endereço e a branch com `git remote -v` e `git status --short --branch`. Use o destino indicado na solicitação.

## MCP local

Em um cliente com o [MCP do BookFlow](README.md#mcp-local-para-manutenção), use `project_context` para consultar o contexto, `check_environment` para verificar os serviços locais e `run_backend_tests` para executar as suítes predefinidas. O README explica como conectar o cliente e configurar o banco descartável para integração.
