# Revisão, integração e aceite

Examine o resultado real. Arquivos novos e não rastreados também fazem parte da revisão. Para uma alteração significativa, atribua a revisão a uma sessão independente. Passe o requisito e os riscos, sem antecipar a resposta esperada. O revisor recebe os caminhos de escrita do trabalho de origem, pode ler os arquivos e tem acesso a consultas de diff. Confira também a cobertura de casos negativos e limites de escopo.

```sh
"$G" delegate auditor reviewer 'Verifique regressões de foco e comportamento ao fechar a janela' --review cobertura --accept 'Liste falhas reproduzíveis por gravidade e lacunas de teste'
```

Com uma única vaga, registre primeiro o resultado da implementação após sua própria conferência. Lance o revisor antes da integração. A aprovação do relatório indica que o relatório é útil, mesmo se ele apontar defeitos. Trate os defeitos antes de entregar. Quando o limite impedir uma nova sessão ou o projeto exigir trabalho individual, faça a revisão diretamente e informe a limitação.

Use `close NOME accepted`, `rejected` ou `cancelled` para registrar o parecer depois da parada confirmada. O comando libera a vaga e mantém o terminal disponível para conferência até o encerramento da entrega. Não reative para editar um agente que já liberou os arquivos. Use `close NOME rejected --resolved` ou `close NOME cancelled --resolved` somente se a falha foi tratada, os arquivos estão conferidos e não há investigação pendente.

## Limpeza dos terminais

Em `finish --outcome delivered`, o gerente grava primeiro os resultados e as métricas. Depois remove os terminais dos agentes aceitos ou explicitamente resolvidos desta entrega. Confere o pai, endereço, nome, etiqueta, pasta, criação e ausência de filhos. Um programa ainda aberto precisa estar em `idle` ou `done` no mesmo processo e turno registrados no aceite. Nesse caso o gerente usa `hc kill`. Só usa `hc rm` após confirmar o término e a identidade. A limpeza descarta a tela do terminal. Guarde as conclusões necessárias antes de finalizar.

Entregas parciais ou canceladas mantêm seus terminais. O gerente preserva vínculos duvidosos, worktrees pendentes, terminais marcados para retenção, agentes retomados e incidentes de custo ou orçamento. Para conservar toda a entrega, use `finish --outcome delivered --keep-terminals`. Confira `terminals` nas métricas. Apenas `removed` indica remoção confirmada. Em caso de erro inspecione o terminal antes de agir. Não faça limpeza global por nome ou estado.

## Importação de uma alteração isolada

```sh
"$G" patch implementacao
"$G" close implementacao accepted
"$G" integrate implementacao "$digest"
```

Leia o patch completo e use no argumento `digest` o SHA-256 exibido. Só importe se o conteúdo foi revisado. O comando testa a aplicação antes de alterar o destino e não cria commit. Verifique o resultado no diretório principal, execute os testes do projeto e faça as operações Git autorizadas. Só depois feche os terminais temporários dessa cópia e execute `"$G" cleanup implementacao`. A limpeza exige worktree limpo ou o mesmo patch já integrado, sem novos arquivos ignorados. Se houver divergência, mantenha o worktree e informe seu caminho. Evite remoção forçada.

## Encerramento e medição

Escolha em `begin --cohort TIPO` um grupo estável de tarefas comparáveis. Use também para entregas individuais. Se houver uma estimativa prévia para toda a entrega, informe `--solo-seconds N`. Ao mudar de etapa, execute `stage integration`, `stage validation` ou `stage work`. Os tempos são cumulativos e já integram a duração total. Registre com `--fixes N` quantas correções do trabalho recebido o gerente realizou. Deixe ausente uma medida desconhecida.

Em `metrics`, o campo `benchmarks` compara a mediana de cada estratégia com a individual após cinco entregas medidas e concluídas de cada lado no mesmo grupo. As estratégias são `solo`, `codex`, `opencode` e `mixed`. Um ganho estimado contra `solo_seconds` é apenas uma hipótese. Não duplique tarefas para formar amostra. Confira também retrabalho, tempo de integração e testes.

Execute `"$G" finish --outcome delivered`, `partial` ou `cancelled` após encerrar todos os trabalhos. Consulte `"$G" metrics` para comparar resultados. O tempo da entrega é de parede. A duração por agente inclui espera até o aceite ou término. A taxa de aceite considera tentativas, inclusive repetições. Bloqueios contam tentativas observadas bloqueadas. Tokens do Codex são a diferença dos últimos contadores disponíveis na conversa principal. O Codex auxiliar registra perfil, tempo e resultado. As leituras de cota no início e fim incluem o uso simultâneo da conta. No OpenCode o identificador exclusivo do perfil relaciona a sessão aos totais de entrada, saída, raciocínio e cache. Valores ausentes aparecem como `null`. Os contadores são diagnósticos locais e podem atrasar. Compare tarefas de complexidade semelhante, considerando retrabalho, falhas e tempo total.

## Aprendizado por entrega

Registre localmente a versão ou base revisada, o modelo e o acesso usados, o escopo,
o tempo até o aceite, os bloqueios, as correções feitas pelo gerente e as hipóteses
descartadas. Se a árvore mudou durante uma revisão, confira se o achado ainda se
aplica. Ao revisar uma mudança de estado, siga a execução até o fim do ciclo e teste
a ação seguinte com as novas permissões. Não inclua comandos, conversas, chaves ou
dados pessoais no histórico de experiências.

Em `metrics.by_agent`, `first_edit_seconds` mede do lançamento até a primeira
ferramenta de escrita concluída com sucesso. O início tem precisão de segundos.
Uma edição registrada não comprova que o arquivo ficou correto. O campo
`response_seconds` mede até a última resposta final do agente, inclusive
eventuais pedidos de ajuste, enquanto `seconds` inclui a espera até o aceite
ou o término. Para revisores, compare o tempo até o parecer e os achados
reproduzidos. `reads` e `searches`
contam leituras e buscas concluídas. `repeated_reads` conta repetições com o mesmo
caminho, deslocamento e tamanho, inclusive após uma edição. Confira se houve motivo
para reler antes de intervir. `tool_errors` inclui tentativas de comando recusadas.
`cache_read` e `cache_write` já estão incluídos em `tokens`. Os agregados não
registram os trechos lidos. Campo ausente ou nulo indica falta de medição ou,
para a primeira edição, ausência de escrita confirmada.
