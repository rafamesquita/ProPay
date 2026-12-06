# Desafio técnico — BookFlow

## 1. Contexto

O BookFlow é uma API backend para gerenciamento de agendamentos de consultas. Clientes são associados a agendamentos com profissionais, sempre com horário de início e de término.

Este repositório contém uma aplicação inicial: FastAPI, conexão com PostgreSQL e um endpoint de health check. Seu trabalho é evoluí-la para um sistema de agendamentos funcional.

## 2. Objetivo

Implemente o gerenciamento de agendamentos descrito abaixo, entregando software funcional, sustentável, testável, organizado e preparado para evoluir.

Na apresentação técnica você deverá explicar e justificar as decisões que tomou. Não há uma arquitetura "correta" esperada. Avaliamos a adequação das escolhas ao problema, e uma solução simples e bem fundamentada vale mais do que uma solução complexa.

### Fora do escopo

Não é necessário implementar autenticação, autorização, pagamentos, notificações, frontend ou cadastros de clientes e profissionais.

## 3. Modelo de negócio

Cada agendamento possui, no mínimo:

| Dado | Descrição |
|---|---|
| Identificador | Identificador único do agendamento |
| Cliente | Nome, CPF e email do cliente |
| Profissional | Nome e CPF do profissional |
| Início | Data e horário de início, com fuso horário |
| Término | Data e horário de término, com fuso horário |
| Criação e atualização | Datas e horários de criação e da última atualização |

Não há cadastro de clientes nem de profissionais: os dados de ambos são informados em cada agendamento. O CPF identifica a pessoa, ou seja, agendamentos com o mesmo CPF de profissional pertencem ao mesmo profissional.

## 4. Funcionalidades obrigatórias

### A. Criação de agendamento — `POST /appointments`

Cria um agendamento para um cliente e um profissional em um intervalo de tempo.

### B. Edição de agendamento — `PUT /appointments/{id}`

Altera um agendamento existente, seguindo as mesmas regras de negócio da criação.

### C. Listagem de agendamentos — `GET /appointments`

Retorna os agendamentos cadastrados, em **ordem determinística**: pelo horário de início e, em caso de empate, pelo identificador.

Filtros e paginação são opcionais.

## 5. Regras de negócio

**RN01 — Validação temporal.** O horário de início não pode estar no passado, na criação nem na edição.

**RN02 — Validação de intervalo.** O horário de término deve ser estritamente posterior ao de início. Intervalos de duração zero são inválidos.

**RN03 — Prevenção de duplicidade.** Não pode haver mais de um agendamento equivalente para o mesmo profissional e o mesmo intervalo. Reenviar a mesma solicitação não pode gerar registros duplicados: a segunda solicitação conflitante deve ser rejeitada. Chaves de idempotência não são exigidas. Mecanismos adicionais são bem-vindos.

**RN04 — Prevenção de sobreposição.** Um profissional não pode ter dois agendamentos com intervalos sobrepostos, seja a sobreposição total ou parcial.

**RN05 — Horários consecutivos.** Agendamentos consecutivos são permitidos. Exemplo: um agendamento das 14h às 15h não impede outro das 15h às 16h.

**RN06 — Concorrência.** A integridade dos dados deve ser preservada mesmo com várias solicitações simultâneas. Se duas solicitações concorrentes tentarem reservar horários incompatíveis para o mesmo profissional, apenas uma pode ser efetivada. A solução não pode depender exclusivamente de verificações feitas antes da persistência.

**RN07 — Edição consistente.** A edição respeita as regras de duplicidade e sobreposição, sem considerar o próprio agendamento como conflito. Se uma edição for rejeitada, os dados originais do agendamento devem permanecer inalterados.

**RN08 — Independência entre profissionais.** Profissionais diferentes podem ter agendamentos no mesmo intervalo. Nesta versão não há restrição de sobreposição por cliente.

**RN09 — Fuso horário.** Horários enviados sem informação de fuso horário são inválidos. A solução deve usar uma representação consistente para armazenar, comparar e retornar datas. Horários equivalentes em fusos diferentes (por exemplo, `2030-01-10T14:00:00Z` e `2030-01-10T11:00:00-03:00`) representam o mesmo instante e devem ser tratados como tal.

**RN10 — Dados das pessoas.** O nome é obrigatório e o CPF deve ser válido, incluindo os dígitos verificadores, tanto para o cliente quanto para o profissional. O email do cliente deve ter formato válido.

## 6. Requisitos não funcionais

Sua solução deve demonstrar:

- organização e legibilidade do código;
- separação adequada de responsabilidades e baixo acoplamento;
- abstrações justificáveis;
- tratamento de erros consistente;
- persistência confiável dos dados;
- facilidade de manutenção, de evolução e de teste;
- ambiente reproduzível;
- segurança básica das configurações (por exemplo, nenhuma credencial real versionada);
- gerenciamento reproduzível do esquema do banco de dados.

Não exigimos nenhuma arquitetura específica nem uma quantidade mínima de design patterns.

## 7. Testes automatizados

Implemente testes **unitários** e de **integração** que cubram:

- comportamentos esperados;
- regras de negócio;
- entradas inválidas;
- cenários de conflito;
- prevenção de duplicidade;
- concorrência;
- persistência;
- edição bem-sucedida;
- edição rejeitada sem perda dos dados originais.

Documente como executar os testes. Não há porcentagem mínima de cobertura: avaliamos a relevância, a confiabilidade e a capacidade dos testes de detectar regressões. Testes que usam banco real devem rodar em um ambiente isolado de desenvolvimento ou teste.

## 8. Containerização

Entregue a aplicação e o banco de dados executáveis em containers, incluindo:

- `Dockerfile` da aplicação;
- `compose.yaml` atualizado;
- configuração por variáveis de ambiente;
- instruções de inicialização;
- procedimento de criação ou atualização do esquema do banco.

A aplicação deve funcionar a partir de uma cópia limpa do repositório, seguindo apenas as instruções fornecidas.

## 9. Documentação técnica

Atualize o README e inclua documentação suficiente para que outra pessoa desenvolvedora compreenda e execute o projeto, cobrindo:

- arquitetura adotada e organização do código;
- responsabilidades dos componentes;
- decisões técnicas relevantes e suas justificativas;
- design patterns utilizados, quando houver;
- estratégia de testes;
- estratégia de tratamento de concorrência;
- limitações conhecidas;
- possíveis evoluções.

O formato é livre: Markdown, ADRs, diagramas ou o que considerar adequado.

## 10. Uso de inteligência artificial

O uso de ferramentas de inteligência artificial e de agentes de desenvolvimento é **permitido e incentivado** nesta avaliação.

Você pode usar agentes para planejamento, implementação, testes, documentação, revisão e outras atividades. Não exigimos código escrito manualmente, e a quantidade de código produzida manualmente não será avaliada.

A responsabilidade pela qualidade, segurança, funcionamento e consistência da solução é sua. Na apresentação técnica, você deverá demonstrar conhecimento sobre o código, as decisões arquiteturais e os mecanismos usados para validar a implementação.

Não é necessário contratar nenhuma ferramenta paga.

## 11. Desafio complementar (bônus) — repositório preparado para agentes

Opcionalmente, prepare o repositório para que agentes de IA consigam compreender, manter e evoluir o software de forma consistente com os padrões do projeto. Isso pode incluir, por exemplo:

- arquivos de instruções persistentes (`AGENTS.md` ou equivalentes);
- documentação arquitetural voltada a agentes;
- skills especializadas e reutilizáveis;
- workflows de desenvolvimento;
- instruções para implementar funcionalidades e para criar e executar testes;
- processos de revisão de código;
- restrições e guardrails;
- critérios de conclusão de tarefas;
- situações que exigem intervenção humana;
- verificações automatizadas de qualidade;
- estratégias para gerenciamento eficiente de contexto.

Ferramentas, formatos e abordagens ficam a seu critério. Não avaliamos a quantidade de arquivos, skills ou agentes: avaliamos se as orientações são efetivas e se ajudam a manter os padrões do projeto.

**Na apresentação técnica, vamos conectar uma IA ao seu repositório para implementar uma nova funcionalidade, informada apenas nesse momento. Essa etapa acontece com todas as pessoas candidatas e é um ponto muito relevante da avaliação: um repositório bem preparado faz diferença no resultado.**

## 12. Entrega

Entregue:

- repositório Git com o código-fonte e o **histórico de commits**;
- documentação atualizada e instruções de execução;
- testes automatizados;
- configuração do ambiente containerizado;
- registro resumido das decisões técnicas;
- descrição de como você usou IA, quando aplicável;
- configuração para agentes, se optar pelo desafio complementar.

Não é necessário exportar conversas com agentes nem compartilhar informações privadas.

### Prazo

O prazo de entrega é de **três dias** a partir do recebimento do desafio.

Se não conseguir concluir tudo, registre as funcionalidades incompletas, as decisões pendentes e as limitações. Uma entrega honesta e bem documentada é preferível a uma entrega aparentemente completa sem fundamentação.

Dúvidas sobre o enunciado podem ser enviadas à pessoa responsável pelo processo seletivo. Se precisar assumir algo para seguir em frente, registre a premissa na documentação.
