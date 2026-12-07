---
name: bookflow-code-review
description: Revise a API do BookFlow antes de um commit ou quando pedirem code review. Priorize o contrato FastAPI, as regras RN01–RN10, a persistência e a concorrência no PostgreSQL.
---

# Revisão pré-commit do BookFlow

1. Leia o `AGENTS.md` na raiz e use o mapa para localizar regras, chamadas e testes relacionados. Para uma revisão pré-commit, rode `git status --short`, `git diff --cached` e `git diff --cached --check`. Se houver conteúdo no índice, revise exatamente esse conteúdo. Avise se mudanças fora do índice puderem afetar o resultado dos testes. Se o índice estiver vazio, revise as mudanças locais e os arquivos novos e identifique o resultado como revisão preliminar.
2. Comece pela API e pelo PostgreSQL. Use o `CHALLENGE.md` para localizar as regras RN01–RN10 afetadas.
   - Contrato HTTP. Compare rotas, schemas, códigos de resposta, autenticação e respostas de erro. Confira filtros e paginação quando o diff tocar listagens.
   - Gravações. Confira a validação de horários e intervalos, a restrição de sobreposição por profissional e o rollback da edição rejeitada. Em edição concorrente, confira o bloqueio de linha e a comparação de `expected_updated_at`. Confirme que a escrita e seu evento de histórico são atômicos. Em migrations, confira o caminho de atualização com dados existentes.
   - Dados e configuração. Verifique a proteção de credenciais e dados pessoais, o isolamento do banco de teste e a atualização dos exemplos quando o contrato mudar.
   - Angular. Consulte o front quando um contrato ou fluxo da API mudar e houver uma chamada afetada, ou quando a revisão do front for solicitada.
3. Confira os padrões de código do AGENTS.md no escopo alterado. Se houver uma mensagem proposta, confira o tipo, o escopo e o assunto do commit. A mensagem deve refletir o diff preparado.
4. Rode as verificações pertinentes descritas no `AGENTS.md`. Escolha testes sem banco para as regras e os casos de contrato que dispensam persistência. Quando a mudança afetar persistência, concorrência ou migrations, rode a integração com o PostgreSQL descartável. Se houver mudanças fora do índice, informe que os testes rodaram sobre a cópia de trabalho. Registre verificações pendentes.
5. Liste os achados por gravidade, com arquivo e linha, cenário que aciona o problema, impacto e correção sugerida. Se a revisão estiver limpa, diga que não encontrou problemas no escopo revisado e informe os testes executados. Durante a revisão, preserve o índice e os arquivos. Ações de commit e push pertencem à solicitação original.
