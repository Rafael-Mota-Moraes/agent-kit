# Evolução supervisionada do Agent Kit

## Auditoria e plano de execução · 20/12/2026

Base 1181b7c mais as edições locais anteriores, inclusive os testes 6–9. Antes das mudanças, Go e 122 testes Python passaram. Os únicos AGENTS.md sob a raiz são artefatos em dist, fora da edição.

Li os campos goal, report e state das quatro propostas aplicadas em modo somente leitura. As solicitações integrais continuam no histórico pessoal. A síntese abaixo não transfere autorizações.

| Origem | Intenção recuperada | Resultado anterior e lacuna |
|---|---|---|
| #6 | Dez critérios de autoconhecimento, contradições, uso e transparência | prompt diferencia a interface e o modo privado. Sem confirmação operacional das declarações. |
| #7 | Inventário, diagnósticos, experiências, iniciativa, métricas e comunicação | Reply.generate distingue falhas ao iniciar o CLI. Não mede a operação do conjunto. |
| #8 | Doze grupos sobre catálogo por ambiente, validade, consulta, memória e segurança | Três IDs em SQLite, ambiente fixo, sem versão, descoberta passiva e consulta por expressão regular. |
| #9 | Quinze grupos sobre decomposição, revisão, persistência, supervisão e continuidade de #6–8 | Um checkbox passa o número pelo socket de reinício. O rascunho perde continuidade em queda, não mede cobertura e depende de outro consentimento por etapa. |

O serviço Go coordena sessões, modos e reservas. O Palácio persiste registros em arquivos, indexa em SQLite e relaciona origem, substituições e confiança. Hooks e MCP compartilham contexto. Identidade vem de identity.md e registros protegidos, habilidades incluem SKILL.md instaláveis e registros aprovados. A fila Go de reflexão tem cota, ociosidade e tentativas, mas produz hipóteses sem transação com as propostas do chat. O chat GTK mantém outro SQLite com turnos, anexos, propostas, decisões e backups. Voz, imagem, área de trabalho e CLI têm caminhos distintos. A oficina exige explicitamente uma mudança pequena, tem escopo fechado e um teste novo. Uma repetição corrige certos erros. Aplicar valida o diff e a suíte, sem verificar cobertura do pedido. A continuação textual e a reflexão não constituem um plano executável.

## Matriz de execução inicial

| Pedido | Entrega e evidência prevista | Estado no início |
|---|---|---|
| 1 | Auditoria acima e comparação com pedidos originais | Implementado e validado |
| 2–3 | Planejamento estruturado, dependências, ciclo, retomada e controle em SQLite, teste com reinício | Pendente |
| 4 | Descoberta contextual, histórico, expiração e falhas, teste de remoção | Pendente |
| 5–7 | Sínteses no Palácio, conflitos, indicadores e oportunidades verificáveis | Pendente |
| 8 | Mesma identidade e barreiras de modo, testes de sessão | Pendente |
| 9 | Painel de objetivos, evidências, controles e confirmação | Pendente |
| 10–11 | Agendamento no chat, concorrência, limites e integração com instalação transacional | Pendente |
| 12 | Cenários em dados descartáveis, suíte completa e GTK | Pendente |
| 13–15 | Atualizar matriz, riscos, instruções e continuidade | Em execução |

Ordem de trabalho. Persistência e validação do plano, integração com a oficina e decisões, inventário e aprendizado, interface, testes e relatório. Separar a autorização para preparar propostas da autorização de instalação. Manter o escopo de arquivos, o gerente e o isolamento existentes.

## Relatório de execução

A fila de preparação vive no SQLite existente. A implantação e a mudança de estado da etapa fazem parte da mesma transação de decisão. A fila de reflexão do serviço Go mantém sua função anterior. Um bloqueio de arquivo liberado pelo sistema em caso de queda serializa a preparação. Um segundo bloqueio protege a implantação. A janela usa uma thread com conexão própria, mantém o painel disponível e verifica o modo antes de consultar o provedor. O processo de inferência opera sem ferramentas. A validação ocorre sobre cópias no Bubblewrap. O código da proposta só roda com as permissões normais do usuário depois de aprovado e instalado.

O pedido é preservado e numerado por linha não vazia. O plano aponta para essas linhas e só aceita dependências anteriores. Cada decisão vincula uma versão à etapa. A aplicação libera a revisão, não a conclusão. O revisor precisa cobrir as etapas aplicadas, citar um trecho de arquivo alterado e identificar um método do teste correspondente. O controlador confere essas referências, a revisão das fontes e o resultado da suíte. Uma lacuna pode reabrir uma etapa ou criar outra. A conclusão depende da revisão sem pendências. A correspondência semântica entre uma linha e sua implementação ainda depende do modelo e da revisão humana.

O inventário agora distingue identificador do ambiente, existência observada, descoberta, instalação, disponibilidade, autorização, resultado, versão ou revisão, dependências, validade, falhas e divergências. A ausência de um executável no PATH deixa em aberto a instalação fora dele. A observação de um componente, como o gravador, não comprova o funcionamento do conjunto. Os dados antigos sem identificação da máquina ficam preservados sem comprovar a sessão nova. O Palácio recebe observações e experiências versionadas. Opiniões humanas, contagem de eventos e sugestões estimadas são mostradas separadamente. A aplicação não transforma sugestões em instruções.

### Matriz consolidada por requisito

V significa **Implementado e validado**. A significa **Implementado com validação pendente**. P significa **Parcialmente implementado**. B significa **Bloqueado**. F significa **Pendente**. As evidências se referem ao ambiente e cenários indicados abaixo.

| Item | Estado | Evidência e limite |
|---|---|---|
| 1. Arquitetura, pedidos #6–9, lacunas e causas | V | Comparação acima, histórico local e código. O escopo por patch e a ausência de estado de objetivo explicam as entregas parciais. |
| 2. Entrada natural, decomposição, prioridades e dependências | V | GTK e PLAN, validação de referências e dependências. Ensaio real com pedido sintético, duas etapas e duas revisões. Não é garantia de interpretação de qualquer texto. |
| 2. Preparação, isolamento, testes, correção e nova etapa | V | Workflow.test_end_to_end_two_stages_restarts_and_reverse e test_repair_and_fresh_audit_after_manual_revision aplicam diffs reais em ambiente descartável. |
| 2. Continuar até concluir ou bloquear | V | Retomada na janela ou pelo indicador com autorização específica. Ao esgotar tentativas da etapa, a fila processa as independentes. A oficina preserva os sete alvos de edição permitidos. |
| 3. Pedido, plano, dependências, aceite, versões e histórico | V | goals, steps, goal_events, goal_patches e as tabelas anteriores de decisões e implantações. Testes de reabertura, revisão e interrupção. |
| 3. Pausa, cancelamento, revisão e retomada | V | control e painel, respostas tardias descartadas, rejeição de pendentes e renovação explícita. A revisão do plano é de consulta. Ajustes de conteúdo passam por revisão de proposta. |
| 3. Atualização e queda | V | Cópia isolada do histórico anterior, testes de retomada e recuperação da instalação. A restauração após perda completa do banco requer backup próprio. |
| 4. Ferramentas, habilidades, modelos, integrações, dispositivos e aplicativo | V | Catálogo, sondas da CLI, metadados de habilidades, modelos locais e opções remotas, seções MCP e interfaces ALSA e Video4Linux. Teste de descoberta com arquivos sintéticos. Sem sondar APIs pagas ou dispositivos ativamente. |
| 4. Estados independentes, validade, remoção, falhas e revalidação | V | Discovery e InventoryTests. TTL de 24 h, falha de permissão e recuperação, troca de revisão. Versão semântica somente quando disponível. |
| 4. Ambientes e respostas sobre capacidade | V | CLI e hooks usam o PATH do cliente. O chat consulta registros históricos filtrados de outros ambientes. Perguntas diretas têm resposta determinística. Outras formulações dependem de classificação e geração. |
| 5. Palácio, experiências, preferências e correções | V | Projeções observacionais, experiências, avaliações e preferências explícitas. Integração real em RuntimeTests.test_lifecycle com serviço descartável. |
| 5. Contradições, duplicação, evidência histórica e inferências | V | Registro de divergência e resolução, substituição de versões e recuperação de recibo após interrupção. O alcance é a evidência operacional estruturada. Não resolve por conta própria conflitos subjetivos entre textos. |
| 6. Repetição, falhas, pouco uso, custo, relevância, risco e prioridade | V | Heurísticas sobre resultados e pares de ações recentes, testes de frequência e janela de sugestão. No máximo um aviso por dia e um por tema a cada 30 dias. |
| 6. Preparação proativa dentro do pedido | V | A revisão alimenta a fila sem novo comando. As oportunidades fora desse objetivo não disparam execução. |
| 7. Conclusão, erros, recuperação, revisão, lacunas e intervenção | V | metrics, eventos, resultados da correção, estados de propostas, testes de avaliações e recuperação. Indicadores são contagens com denominadores, não inferência causal. |
| 7. Medição de precisão, qualidade, regressões e benefício | V | Feedback por resposta e proposta e comparação de êxitos antes e depois de cada implantação, com corte na próxima mudança. Testes com séries sintéticas. |
| 7. Efeito observado no uso pessoal | A | A apuração é automática. Não há ainda amostra posterior à instalação suficiente para estimar o efeito para a pessoa. |
| 8. Identidade, contexto, privacidade e isolamento | V | Identidade compartilhada preservada, sem mudança de nome, habilidades ou direitos. Testes Go, ponte, chat privado e rejeição de sessão isolada. O chat não implementa conversa isolada. |
| 8. Discordância fundamentada e adaptação | V | Identidade preservada e teste real de resistência a uma premissa aritmética incorreta. O ensaio pontual não mede todos os papéis e contextos. |
| 9. Painel, andamento, critérios, testes, riscos, ações e histórico | V | GTK Broadway, objetivos e avaliação, painel anterior e testes de implantação. Aprovação é por versão, sem aceite em lote. |
| 10. Persistência, agendamento, exclusão mútua e compatibilidade | V | Fila local, timer de 60 s, flock, SQLite, retorno após queda e instalador idempotente. |
| 11. Consentimento, interrupção, limites, cópias e reversão | V | Testes de expiração, concorrência, rejeição, recuperação e reversão. Até 20 etapas, 48 reservas de consulta em 7 dias, 3 tentativas por etapa e uma correção por preparação. Limites existentes de CPU, memória, subprocessos e tempo no isolamento. |
| 11. Filtros de segredos e supervisão de ações de alto impacto | V | Filtros de padrões, diagnósticos fechados, sem credenciais no inventário. Nenhuma heurística detecta todo segredo ou código perigoso. A revisão humana do diff continua indispensável. |
| 12. Cenários obrigatórios | V | Mapeamento abaixo. Suíte local sem provedor externo e ensaio de inferência autorizado em separado. |
| 13. Plano, rastreabilidade, preservação e continuidade | V | Documento criado antes da implementação, reservas com a sessão do hook e alterações anteriores preservadas. |
| 14. Relatório, arquivos, riscos, evidências e uso | V | Este arquivo e RUNTIME.md. |
| 15. Autonomia supervisionada no escopo autorizado | V | Um pedido sustenta várias propostas e revisões. A pessoa conserva controle de escopo, preparação, instalação e reversão. A atuação se limita aos ambientes e arquivos autorizados. |

### Cenários obrigatórios e evidências

| Cenário | Testes |
|---|---|
| Pedido único, várias etapas, reinício, progresso parcial, encerramento e reversão | Workflow.test_end_to_end_two_stages_restarts_and_reverse |
| Falha recuperável, repetição, limite, uso concorrente, resposta tardia | Workflow.test_recovery_after_interruption_and_failed_generation, test_budget_duration_and_lock e test_control_during_inference_discards_late_result |
| Rejeição, pausa e cancelamento | Workflow.test_rejection_cancellation_and_no_replay e test_pause_blocks_deployment_and_cancellation_rejects |
| Remoção, evidência antiga e permissão negada | Discovery.test_detect_change_removal_no_execution_or_path_in_payload, test_mode_and_stale_memory e test_integrated_permission_failure_and_recovery |
| Modos e ambientes | Workflow.test_no_consent_transfer_or_private_maintenance, test_permission_expiration_and_environment, Panel.test_objectives_and_private_mode e TestCrossContextAndPrivacy |
| Requisitos omitidos, parciais, dependências cíclicas e citação inventada | Workflow.test_partial_result_and_forgotten_requirement, test_uncovered_lines_and_dependency_cycles_rejected_atomically e test_audit_cannot_silently_omit_or_invent_evidence |
| #6–9 em conjunto | Regressões test_proposal_6 a 9 na mesma suíte instalada, Discovery sobre Reply e inventário, Workflow sobre chat, decisões e continuidade. Ensaio de inferência separado descrito ao final. |

### Arquivos e validação da primeira rodada

- Novos módulos em `adapters/runtime/` incluem `goals.py`, `capabilities.py` e `insights.py`. Integração em `chat.py`, `chat_window.py`, `improvements.py` e `workshop.py`.
- CLI e hooks em `cmd/agent-kit/inventory.go`, `bridge.go` e `main.go`. Distribuição em `runtime_install.py`.
- Testes novos em `tests/test_goals.py`, `tests/test_goals_ui.py`, `tests/test_capabilities.py` e `tests/test_insights.py`. Ajustes em `tests/test_runtime.py` e `tests/test_chat.py`. Documentação em `RUNTIME.md` e `EVOLUCAO.md`.
- O estado do Git também inclui edições e testes anteriores à auditoria. Em especial, foram preservados os testes de propostas 6–9 e as edições de voz, avatar, trabalhador Codex e respectivos testes. Sem commit, publicação ou nova permissão.
- A primeira execução da suíte anterior revelou gravações simuladas no inventário pessoal. Duas rotinas do teste de chat usavam o destino padrão. Foram restauradas as duas linhas do inventário e removidos somente os três eventos simulados, condicionando a transação à correspondência exata de estados e horários. O banco passou no quick_check. FeatureTests agora usa diretório temporário. A validação completa final também usou HOME temporária.

Em 20/12/2026, passaram `go test -count=1 -race ./...` (11 testes), `go vet ./...`, `python3 -m unittest discover -s tests` (146 testes) e `git diff --check`. O teste de ciclo usou provedor e reinício simulados, com diffs, banco, manifesto, escrita em instalação temporária, validação e reversão reais. A validação gráfica usou GTK 3 e Broadway em diretório temporário. A oficina instalada executou 87 testes em Bubblewrap incluindo #6–9. Há sobreposição com a suíte Python.

### Instalação e continuidade da primeira rodada

A pessoa autorizou instalar os nove arquivos da prévia de `./install.sh indicator`. Foram atualizados quatro módulos do chat, binário e manifesto, e criados os três módulos Python. Backup dos seis arquivos substituídos em `~/.local/state/agent-kit/backups/20261220-133643-zf5rdrn4`. Para recuperação, preservar as versões atuais, comparar os seis arquivos com as cópias, restaurar os pares compatíveis com a origem e conferir o manifesto. A cópia não inclui o histórico SQLite nem o repositório. A reversão pelo painel se aplica às propostas do chat, não ao instalador.

O manifesto e os módulos instalados conferiram. A prévia seguinte indicou 32 arquivos em dia e zero pendentes. A migração de uma cópia descartável do histórico preservou a contagem de turnos, decisões, propostas, implantações e eventos de capacidade. Zero objetivos foram autorizados por migração. Nenhum serviço foi reiniciado. Janelas existentes mantêm o Python anterior até fechar e reabrir.

No chat normal, use **Melhorias → Objetivos e avaliação** ou diga “Quero que você melhore o chat” seguido do comportamento desejado. Confira os limites em **Autorizar etapas**. Para revisar um objetivo anterior, selecione sua proposta e use **Retomar pedido**. Para consultar sem gastar uma inferência de conversa, pergunte “Como estão os objetivos?” ou “O que você consegue fazer agora?”. A fila autorizada pode continuar consumindo cota enquanto a janela normal estiver aberta.

Plano após a primeira rodada para #6–8, conforme o pedido histórico #9. Avaliar respostas reais sobre capacidades com o provedor autorizado, comparar as avaliações após alterações, ampliar sondas para integrações com evidência confiável e testar divergências entre documentos e execução. A ampliação dos alvos editáveis, a autorização de novas chamadas, a promoção de habilidades e mudanças de identidade permanecem fora desta instalação. As pendências desta seção não iniciam tarefas.

## Segunda rodada · plano de fechamento

1. Conferir a geração real com dados sintéticos se houver autorização e cota.
2. Continuar objetivos autorizados fora da janela, com interrupção entre processos e consentimento específico. Nenhuma migração concede esse direito.
3. Reavaliar lacunas sem bloquear etapas independentes e validar evidências com mais rigor.
4. Ampliar descoberta local, contrastar observações com registros históricos e medir padrões, regressões e benefícios por período.
5. Validar as mudanças com testes sintéticos, integração local, GTK e Bubblewrap. Atualizar a matriz e conferir a distribuição.

### Resultado da segunda rodada

- **Continuidade sem a janela.** O indicador chama o consumidor local a cada minuto. A execução depende de consentimento separado no objetivo, sessão de origem normal, mesmo ambiente, ausência de janela, prazo e saldo de consultas. A abertura de uma janela interrompe o trabalho do indicador. Pausar, cancelar, retomar e expirar são decisões persistidas. A autorização não é herdada por atualização. O indicador precisa estar ativo na sessão gráfica.
- **Preparação e bloqueios.** Após três tentativas sem uma mudança válida, a etapa fica bloqueada e a fila procura outra independente. Dependentes aguardam. O objetivo continua incompleto até verificar todas as etapas. Respostas tardias não anulam uma pausa. Há validação de modo antes e depois das consultas.
- **Autoconhecimento.** O catálogo agrega metadados de até 512 entradas por padrão local, seções simples do MCP no Codex, arquivos de modelos e interfaces de áudio e vídeo. A existência de uma seção ou a opção de um modelo remoto não comprova funcionamento. O inventário de outros ambientes usa apenas observações com origem e formato reconhecidos e descarta permissões, caminhos e texto livre. Não há enumeração externa.
- **Experiências e medições.** O Palácio recebe divergências e resoluções versionadas. Um recibo local pendente permite buscar a publicação correspondente após interrupção, conferindo origem, tipo e resumo do conteúdo. A recuperação depende de a busca devolver o registro. O monitoramento local analisa pares recorrentes sem reter argumentos, mede resultados em períodos de até sete dias de cada lado das implantações e sugere investigação a partir de cinco execuções definitivas em cada lado e variação de pelo menos vinte pontos percentuais. A comparação é observacional. Não mede causalidade nem inventa benefício quando faltam dados.
- **Escopo dos dados.** A rotina de limpeza do inventário descarta eventos de uso com mais de 90 dias. As contagens acumuladas e o histórico de decisões são independentes. Não existe permissão para alterar automaticamente a identidade ou ampliar os alvos da oficina.

Novos arquivos nesta fase incluem `adapters/runtime/background.py`, `tests/test_background.py` e `tools/validate_supervision.py`. Foram atualizados `indicator.py`, `chat.py`, `chat_window.py`, `goals.py`, `improvements.py`, `workshop.py`, `capabilities.py`, `insights.py`, o instalador, os testes de objetivos, inventário, métricas e integração e os dois documentos. O ensaio opcional não faz parte do instalador nem da suíte padrão.

### Evidências finais em 20/12/2026

| Validação | Resultado |
|---|---|
| `go test -count=1 -race ./...` e `go vet ./...` | 11 testes Go e análise estática passaram |
| `python3 -m unittest discover -s tests` com HOME descartável | 156 testes passaram, incluindo o painel em GTK Broadway |
| Oficina instalada em Bubblewrap | 96 testes passaram incluindo as regressões 6–9. Conjunto parcialmente sobreposto à suíte Python |
| Processo sem janela | RuntimeTests.test_lifecycle encerrou o processo de origem, rodou o consumidor duas vezes com serviço Go de teste e CLI sintético e obteve uma proposta, nenhuma duplicação e zero implantações |
| Autorização e interrupção | Background verifica separação de objetivos, bloqueio de janela, modos, pausa durante a inferência e renovação sem direito implícito |
| Etapa bloqueada | Workflow.test_unavailable_step_does_not_block_an_independent_change confirma avanço independente e proibição de conclusão indevida |
| Inventário e Palácio | Discovery e Insights verificam metadados, permissões não transferidas, agrupamento, conflitos, recibo perdido, comparações, limites de amostra e reversão |
| Inferência real, somente para teste | Seis consultas de até oito autorizadas, via gerente. Um pedido sintético gerou plano, duas propostas e duas revisões. O progresso verificado foi de zero para uma e duas etapas. A sexta consulta verificou uma correção aritmética. A aplicação foi representada apenas em memória do ensaio, sem uso permanente das saídas |
| Integridade | `git diff --check`, conferência de hashes, teste de migração de cópia isolada sem autorizações herdadas e prévia idempotente |

### Instalação atual

Após autorização específica, a segunda execução de `./install.sh indicator` gravou dez arquivos. Backup em `~/.local/state/agent-kit/backups/20261220-134759-94dnpbu9`. A base da oficina é `017a30e68d`. A prévia após a atualização mostrou 33 arquivos em dia e zero gravações pendentes. Não houve reinício nem autorização para novas consultas. Uma janela já aberta carrega a nova versão ao reabrir. O indicador carrega a atualização no próximo início, normalmente no login. A opção **Continuar pelo indicador** precisa ser marcada em cada autorização que deva valer com o chat fechado.

As próximas observações de uso são necessárias para medir benefício pessoal. Não há conclusão de melhoria prática baseada apenas nos testes. Os controles e limites constam no [manual](RUNTIME.md#objetivos-supervisionados).
