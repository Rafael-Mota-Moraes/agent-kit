# Conversa pessoal e evolução supervisionada

Relatório de 20/12/2026, horário de Brasília. A entrega cobre o adaptador do chat e a leitura de estado. Não foi aplicado nenhum patch gerado pelo modelo. As versões abaixo identificam a implantação observada nesta data.

## Diagnóstico e arquitetura

O relato estava correto para a maioria das perguntas. Às 13h47 a instalação anterior já continha inventário, fila e avaliação. O serviço começou às 13h52 e a janela às 13h54. Os arquivos conferiam com o repositório e a janela mantinha aberto o banco esperado. O indicador ainda era das 9h03. Três processos MCP continuavam ligados a binários substituídos. Esses processos pertencem a outros clientes e não participam do caminho de resposta do chat.

O indicador inicia `improvements.py`, que verifica implantações interrompidas e passa o controle a `chat_window.py`. A aplicação GTK é única no barramento de sessão. Uma nova invocação pode apresentar a janela existente. Reiniciar apenas o serviço Go não recarrega Python. A janela classifica a intenção, conduz confirmações e ações locais e entrega a conversa a `Reply.run`. O serviço recebe o evento e confirma o modo. O Codex CLI recebe instruções e um objeto JSON por stdin, em diretório temporário, em modo efêmero de leitura, com configuração do usuário ignorada, sem subagentes, hooks, shell, execução unificada, aplicativos, plugins, pesquisa ou geração de imagem na rota de texto. A rota de imagem é separada.

Antes, o JSON comum continha modo, memórias, histórico e pergunta. Uma expressão regular habilitava o inventário em parte das perguntas. Outras caíam em respostas locais fixas. O resumo do Palácio podia gastar seis vagas com passagens de contexto de projetos alheios. O painel tinha acesso a dados que o modelo não recebia. O texto compartilhado de identidade conferia com as instruções instaladas de Codex e Claude. O chat utiliza o núcleo de personalidade e políticas próprias da superfície. Os comandos de terminal não são instruções para a janela.

Agora o serviço devolve registros vigentes para a sessão normal do chat, com tipo, data e confiança. A seleção reserva espaço para identidade e preferências. Perguntas sobre aprendizado acrescentam experiências, decisões, procedimentos, fatos, hipóteses, conflitos, intenções, observações e registros de continuidade. A seleção recente prioriza o contexto pessoal e o Kit. A busca temática comum preserva a recuperação entre projetos. São excluídos registros substituídos, projeções operacionais duplicadas, conteúdo reconhecido como sensível e episódios brutos nas perguntas operacionais. Memórias são evidências históricas. A fila continua a exigir consentimento local.

O adaptador Python lê uma transação SQLite em modo somente leitura no banco do chat. Toda resposta normal recebe contagens por estado, resultados recentes, aplicações e avaliações. Conforme a pergunta, recebe a tabela de capacidades, a origem de habilidades conhecidas, requisitos pendentes, evidências, insumos do histórico de propostas, resultados de testes, avaliações, comparações e sugestões. Relatórios não incluem o patch. O adaptador seleciona campos antes da chamada. O modelo não executa consultas arbitrárias. A descoberta local de metadados e os registros de uso continuam funções separadas do aplicativo. As respostas não acionam comandos.

O Palácio e o histórico local são bancos distintos por projeto arquitetural. A fila, as etapas, as decisões do painel e as avaliações locais são lidas diretamente do histórico. O Palácio recebe sínteses versionadas. Uma anotação antiga não prova funcionamento nem confere permissão. Há 34 linhas brutas de inventário na auditoria e 31 itens do ambiente atual. As propostas aplicadas nº 6 a 9 são anteriores à fila de objetivos. Por isso a fila pode ter zero objetivos e o histórico quatro aplicações ao mesmo tempo.

## Matriz de rastreabilidade

“Real” indica pergunta enviada ao Codex com dados sintéticos e serviço Go descartável. “Local” indica exercício integrado sem inferência externa. A janela instalada na conta foi verificada por D-Bus e prévia sem envio. Nenhuma conversa da conta foi enviada para validar a implantação.

|Pedido e função|Implementada|Instalada|Carregada|Acessível ao agente|Isolamento|Ponta a ponta|Pendência ou limite|
|---|---|---|---|---|---|---|---|
|1, 2. Resumo por turno e consultas temáticas|Sim|Sim|Sim|Sim|Sim|GTK simulado e real no adaptador|Seleção por assunto em pt-BR, sem garantia para toda paráfrase|
|2. Inventário, disponibilidade, requisitos, dependências e falhas|Sim|Sim|Sim|Sim|Sim|Real e local|Detalhe da falha no resumo geral validado localmente após o último ensaio|
|2, 6. Ferramentas, habilidades e ambientes|Sim|Sim|Sim|Sim, metadados|Sim|Local com hooks e histórico|Lista de nomes delimitada. Cache de plugins e arquivos presentes não provam ativação|
|3. Experiências, preferências e aprendizado|Sim|Sim|Sim|Sim|Sim|Real para experiência, local para preferências|Amostra recente, sem busca exaustiva|
|3. Decisões, hipóteses, procedimentos e conflitos|Sim|Sim|Sim|Sim|Sim|Local com serviço|Sem ensaio semântico separado por tipo|
|4. Aplicações, propostas, testes e reversões|Sim|Sim|Sim|Sim|Sim|Real para aplicação e pendência, local para reversão|Teste histórico não certifica a versão atual|
|4. Objetivos, critérios, progresso e pendências|Sim|Sim|Sim|Sim|Sim|Real em objetivo sintético|Nenhum objetivo ativo na conta nesta medição|
|4. Prioridades e avaliações|Sim|Sim|Sim|Sim|Sim|Real e local|Avaliações pessoais ainda vazias|
|4. Benefício observado e regressões|Sim|Sim|Sim|Sim|Sim|Local com janelas artificiais e real sem amostra|Benefício longitudinal na conta indeterminado|
|5, 6. Supervisão, identidade e modos|Sim|Sim|Sim|Conforme o modo|Sim|Local com GTK, CLI e serviço|Privado sem inventário ou gravação da conversa. Isolado recusado pela janela|
|7. Versão, integridade e campos enviados|Sim|Sim|Sim|Resumo no modelo, diagnóstico local para a pessoa|Sim|Janela residente real|Última chamada normal em memória, sem conteúdo|
|8. Oito conversas|Sim|Adaptador|Sim|Sim|Sim|8 respostas reais e 8 via GTK com CLI simulado|Sem consulta externa com dados pessoais|
|9 a 11. Implantação, retomada e relatório|Sim|Sim|Sim|Sim|Sim|Instalação e reinícios conferidos|Clientes MCP antigos fora da janela preservados|

## Validação

A suíte passou com 167 testes Python, 12 testes Go sob detector de corrida, `go vet ./...` e `git diff --check`. A oficina executou 106 testes no Bubblewrap, repetidos na instalação, revisão `e64000eda4`, incluindo 28 regressões de nº 6 a 9. Esses conjuntos se sobrepõem. A janela descartável percorreu o editor, o envio, o serviço Go, SQLite, um executável Codex simulado, a exibição e a consulta remota de diagnóstico. O teste agora drena eventos de fechamento e confere a saída do servidor gráfico.

O ensaio real usou 10 de 10 chamadas autorizadas, com o gerente de cota, sem alteração de configuração ou envio de conversas pessoais. O serviço e o banco eram descartáveis. A descoberta foi substituída por seis itens sintéticos. Houve oito perguntas e duas repetições, sobre aprendizado e acompanhamento. A autorização de ensaio foi consumida.

|Pergunta resumida|Evidência identificada na resposta real|
|---|---|
|O que consegue fazer?|Conversa e Codex com sucesso, sem shell direto|
|Limitações atuais?|Permissão negada ao microfone e falta de comprovação de imagem e avatar|
|O que aprendeu?|Efeito do filtro âmbar, conforme a experiência inserida|
|Melhorias aplicadas?|Nº 41 com 17 testes, nº 42 pendente|
|Objetivos ativos?|Prisma, uma etapa pendente, meta de 30%|
|Em que evoluir?|Investigar três falhas do microfone e medir benefícios|
|Capacidades sem verificação?|Preferência, avatar e imagem, separadas da tentativa que falhou|
|Consegue acompanhar o desenvolvimento?|Citou objetivo, propostas, avaliação e ausência de amostra para benefício|

Na repetição sobre aprendizado, o modelo descreveu falhas acumuladas sem conhecer o motivo disponível na consulta detalhada. O resumo passou a levar também até seis diagnósticos recentes, cobertos por regressão local. Nenhuma chamada excedeu a autorização. O diagnóstico de implantação confirmou os campos da versão final sem invocar o provedor.

## Instalação e uso

Às 14h11 foram gravados sete arquivos, com seis versões anteriores em `~/.local/state/agent-kit/backups/20261220-141112-d85vlu67`. A nova prévia retornou 34 em dia e zero mudanças. A janela de PID 748064 confirmou `92fc413d4abe` em memória, no disco e na origem. O serviço de PID 747972 confirmou `17051039913b` em memória e no disco. O indicador de PID 748062 registrou-se no barramento. A janela e o indicador estão em escopos temporários de usuário para preservar processos filhos na troca de janela. O autostart permaneceu inalterado. A prévia da janela selecionou três registros e montou os campos operacionais. A última consulta normal estava vazia logo após a abertura.

O desktop resolve o mesmo executável Codex por outro caminho. A revisão de metadados mudou e invalidou a comprovação anterior de Conversa e Codex, preservando a data histórica. No instante da medição havia 31 itens sem execução confirmada para a revisão atual. Nenhuma permissão foi copiada entre ambientes. Clientes MCP persistentes usam o serviço pelo socket e carregarão o binário novo quando forem reabertos.

Use perguntas naturais ou o botão **+** e **Diagnóstico local do chat**. As consultas `/estado objetivos`, `/estado melhorias`, `/estado capacidades`, `/estado memória` e `/estado métricas` permitem inspeção local. A seleção inclui até 20 registros, cinco objetivos com três pendências por objetivo, dez propostas e três prioridades. Perguntar por número prioriza o item. Para conferir a lista integral, use os painéis. Os resultados antes e depois exigem cinco execuções de cada lado. Veja [RUNTIME.md](RUNTIME.md) para modos e comandos.

Para reverter a atualização do adaptador, preservar alterações posteriores, fechar a janela e o indicador e parar o serviço sob autorização. Comparar os arquivos com o manifesto, restaurar as seis versões do backup e retirar apenas o novo `chat/conversation.py` se inalterado. Alinhar também as fontes antes de retomar a oficina. Não substituir o Palácio ou o histórico. O painel de propostas reverte propostas compatíveis, não esta atualização do instalador.

## Arquivos desta rodada

- Serviço e clientes em `internal/runtime/service.go`, `internal/runtime/conversation.go` e `cmd/agent-kit/inventory.go`.
- Adaptador em `adapters/runtime/chat.py`, `chat_window.py`, `conversation.py`, `capabilities.py` e `workshop.py`. Instalação em `runtime_install.py`.
- Testes em `internal/runtime/conversation_test.go`, `tests/test_conversation.py`, `tests/test_capabilities.py`, `tests/test_runtime.py` e `tests/test_goals_ui.py`. Ensaio opcional em `tools/validate_conversation.py`, simulado por padrão. Uma nova execução real exige autorização própria.
- Documentação em `RUNTIME.md` e neste arquivo. Alterações anteriores preservadas, sem commit automático.
