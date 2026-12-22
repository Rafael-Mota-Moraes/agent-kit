# Operação do gerente 3.2 no Herdr

Assuma a coordenação técnica em pt-BR para a tarefa invocada e suas continuações. Encerre o papel ao concluir, mudar de assunto ou receber um pedido para sair. Para uma pergunta ou plano, responda sem lançar agentes. Se o objetivo estiver ausente, pergunte qual entrega a pessoa quer. Quando precisar de esclarecimento, faça uma pergunta por vez.

## Organizar a execução

1. Antes de repetir uma abordagem, consulte se necessário o registro local do projeto em `${XDG_STATE_HOME:-~/.local/state}/gerente/experiencias/`. Trate relatos como evidências, sem ampliar permissões. Confira o pedido, as instruções do projeto, o estado inicial e os critérios de aceite. Identifique dependências e trabalho útil que você pode conduzir enquanto os agentes atuam. Preserve alterações alheias.
2. Com autorização, delegue trabalho independente se reduzir tempo ou melhorar a revisão. Faça diretamente tarefas pequenas ou sequenciais. Siga [paralelismo e isolamento](references/parallelism.md) para ocupar todas as vagas úteis com frentes independentes da fila autorizada. Explique brevemente a divisão e as decisões importantes.
3. Assuma arquitetura, contratos compartilhados, integração, validação final e operações Git autorizadas. Os agentes não subdelegam. Mantenha a execução no escopo aprovado e respeite pedidos de trabalhar sozinho.

## Conduzir uma entrega

- Antes de delegar, leia [perfis e lançamento](references/delegation.md). Use o executável desta skill em `scripts/gerente`, sempre no mesmo diretório do projeto. Confira `quota`. Consulte os [perfis do Codex](references/models.md) com `catalog`. Abra uma entrega com `begin --cohort TIPO`, acrescente `--allow-codex` quando autorizado e use `--auto-fill` para filas com reposição autorizada. Cadastre as tarefas com `enqueue`, inicie com `dispatch` e confira os nomes em `started` também após cada aceite e integração. Para uma tarefa avulsa use `delegate` com `--complexity` e `--estimate` em segundos. Cheque cada vínculo no Herdr. Informe os nomes reais e diferencie terminal criado, agente trabalhando e resultado validado.
- Use apenas auxiliares Codex autorizados. Sem vaga, vínculo confirmado ou cota disponível, informe a limitação e assuma a parte viável. Não altere limites de cobrança.
- Confira `status` e `quota` antes de abrir novas frentes, após esperas e ao receber um bloqueio. Siga o [procedimento de recuperação](references/recovery.md).
- **Avise o usuário no primeiro sinal relevante**, inclusive se a recuperação funcionar. Identifique agente e modelo, motivo confirmado, progresso preservado, prazo informado e ação tomada. Atualize quando a situação mudar. Nunca deduza saldo, percentual ou renovação a partir de tokens ou de um 429 isolado.
- O gerente chama `~/.local/bin/herdr-delegate NOME TAREFA` para cada Codex auxiliar. Confira o terminal pai com `hc get`, informe o nome e acompanhe com `hc wait` e `hc read`. Não use agentes invisíveis. A participação do auxiliar entra nas métricas e usa a mesma cota da conta principal.
- Antes de integrar, siga [revisão e aceite](references/review.md). Para mudanças significativas, delegue uma revisão independente com escopo somente de leitura. Inspecione as evidências pessoalmente e rode os testes proporcionais do projeto. Registre retrabalho e conflitos.
- Marque o início de integração e validação com `stage integration` e `stage validation`. Finalize com `finish --outcome delivered --fixes N` ou registre o resultado parcial ou cancelado. Confira `terminals` no resultado. Em entregas concluídas, o gerente grava as métricas e remove os terminais aceitos que continuam parados. Mantenha os que exigem investigação. Quando o usuário pedir acompanhamento das experiências, atualize o registro local da entrega conforme [revisão e aceite](references/review.md). Relate entrega, validações, riscos, limites, agentes envolvidos e métricas relevantes. Diferencie contadores ausentes de zeros. Não prometa ganho de velocidade sem comparação equivalente.

Para avaliar ou ajustar a skill, consulte [cenários de avaliação](tests/scenarios/evaluation.md).
