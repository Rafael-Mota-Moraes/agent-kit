# Agente pessoal local

O Agent Kit compartilha identidade, conversas e tarefas entre clientes na mesma
conta Linux. O código e a identidade inicial vivem neste repositório. O nome,
as preferências, as propostas e toda a experiência adquirida ficam na conta
local. Uma instalação vazia começa sem nome.

## Instalação

Requer Git, Python 3.11+, Go 1.25+ com CGO, GCC e systemd de usuário para
inicialização automática. O primeiro build pode baixar módulos fixados em
`go.sum`. Não precisa de Docker nem de servidor de modelos local.

Para revisar a instalação completa, execute na raiz do clone.

~~~sh
./install.sh --dry-run --personal --boot --background-codex
~~~

A prévia não ativa clientes nem importa conversas. Remova `--dry-run` para
obter a confirmação de instalação. Verifique cuidadosamente as opções.

- `--personal` seleciona os clientes detectados e mostra as fontes encontradas.
  No Cinnamon, também seleciona o indicador do agente.
  Inclui o gerente completo quando há Codex e Herdr. Para selecionar manualmente,
  use `runtime codex` e, se desejar, `claude herdr`.
- `--activate` inicia agora e habilita no login. `--boot` também pede ao
  loginctl a permanência do gerenciador de serviços do usuário (linger).
  Essa opção afeta todos os serviços da conta, inclusive após logout. Dependendo
  da máquina, pode exigir autorização do sistema e acesso ao diretório pessoal no boot.
- `--background-codex` autoriza o envio de trechos do palácio à assinatura
  configurada no Codex para análise e pesquisas. Antes de habilitar, verifique
  o provedor, os termos e as configurações de cobranças automáticas. O serviço
  não configura cartões nem ativa recargas. Sem essa opção, captura, pesquisa
  local, fila, monitoramento, lembretes e backups funcionam sem chamadas de LLM.
- `--source project=/caminho` adiciona uma raiz autorizada de projetos. Pode ser
  repetido. Use uma pasta específica dentro da home, sem links. Para documentos,
  use `library` ou `experience`. O instalador preserva fontes já selecionadas.
- `--backup-dir /pasta` habilita snapshots em diretório já montado, privado
  (0700) e independente do palácio. Use outro disco e proteja a chave separadamente.

Exemplo para revisar apenas os clientes escolhidos e uma pasta de projetos.

~~~sh
./install.sh --dry-run --activate runtime codex --source "project=$HOME/projetos"
~~~

Reabra os clientes para recarregar os hooks. Confira a confiança dos hooks
na interface de cada cliente. Os adaptadores suportam o formato hooks.json
do Codex e os hooks em settings.json do Claude Code.
O instalador registra o MCP no Codex. Nos demais clientes, o
servidor stdio usa o comando `~/.local/bin/agent-kit mcp`. Clientes sem identificação
de sessão precisam de uma ponte de eventos ou da CLI. O MCP não inicia sessões
nem oferece aprovação, exclusão ou execução de shell.

Com a extensão de tarefas do MCP de 28/07/2026, as consultas `search` e
`related` que passam de 250 ms informam o andamento ao Codex. O cliente pode
consultar o resultado ou cancelar a espera. A ponte guarda até 32 tarefas por
processo por dois minutos e confere o modo da sessão ao entregar o resultado.
Consultas rápidas, clientes antigos e chamadas acima dessa capacidade recebem
a resposta direta. A ferramenta `research` continua confirmando apenas a entrada
na fila. Os prazos e limites de consumo da fila são independentes da sessão.

Se o cliente omitir `XDG_RUNTIME_DIR` e o socket local estiver ausente, a ponte
também procura o serviço em `/run/user/<uid>` quando a pasta é privada e pertence
ao usuário atual.

~~~sh
agent-kit doctor
systemctl --user status agent-kit.service
agent-kit start
agent-kit remember fact "O projeto Aurora usa PostgreSQL."
agent-kit search Aurora
agent-kit active
agent-kit inbox
~~~

Repita o instalador com os mesmos componentes para atualizar ou reparar a
instalação. A prévia lista arquivos alterados, a escrita preserva cópias
anteriores em `~/.local/state/agent-kit/backups/` e reverte falhas de escrita.
Falhas do systemd após a instalação devem ser diagnosticadas separadamente.
`./install.sh --remove-runtime` remove os componentes gerenciados do serviço
e as pontes reconhecidas, preservando o palácio, as configurações pessoais,
outros hooks, os clientes, o gerente e a configuração de linger.

## Indicador do Cinnamon

O robô e os painéis usam preto e roxo. Os olhos do robô indicam o estado do
serviço. Olhos abertos indicam disponibilidade, três pontos indicam trabalho
em segundo plano, uma exclamação sinaliza avisos ou falhas e olhos fechados
indicam que a última consulta ficou sem resposta. Passe o mouse para
ler o estado ou clique para conferir sessões, fila, registros e o último backup.
O serviço pode estar disponível enquanto há tarefas aguardando cota ou ociosidade.

O painel do robô deixa os atalhos de captura de tela disponíveis. Para fechá-lo,
clique novamente no robô, pressione **Esc** com o painel em foco ou use **Fechar painel**.

Clique em **Atenção** ou em **Ver avisos do serviço** para consultar os avisos
sem iniciar uma conversa. No chat normal, use **Avisos do serviço** na barra
lateral. A **Caixa de entrada** conta apenas notificações da janela. O serviço mostra
até cinco avisos por vez. **Marcar como lido** retira o aviso da lista e mantém
o registro e o estado da proposta. A indicação de atenção também pode sinalizar
um alerta do serviço ou registros inválidos.

O indicador consulta `agent-kit status` a cada 15 segundos. Essa consulta de estado
não chama modelos nem exibe textos do palácio. A cada minuto, uma rotina separada
pode preparar etapas com a janela fechada somente para objetivos com essa opção autorizada. Para investigar um alerta, execute
`agent-kit doctor` ou consulte os avisos com `agent-kit inbox`.

Requer o applet de status XApp e o Python do sistema com PyGObject, GTK 3 e
XApp. Para adicionar a uma instalação existente, use `./install.sh indicator`.
Na primeira instalação, inclua `--activate` para ligar o serviço. O ícone aparece
no próximo login do Cinnamon ou ao executar `~/.local/bin/agent-kit-indicator`.
Ocultá-lo mantém o serviço ativo. A opção `--remove-runtime` também remove
os arquivos gerenciados do indicador.

Com o [AI Usage Bar](INTEGRATIONS.md#ai-usage-bar) instalado, use
`./install.sh indicator tray` e reinicie os dois indicadores ou faça login
novamente. Clique na seção **AI Usage Bar** do robô para abrir o painel completo.
No Cinnamon com X11, a janela abre no canto inferior direito da área útil.
Arraste pela barra de título para movê-la. Ela permanece aberta ao perder o foco.
Feche com **Esc** ou **×**. O painel guarda a posição até o AI Usage Bar reiniciar.

O resumo usa as medições que o painel já coleta a cada cinco minutos.
**Atualizar agora** solicita uma nova leitura de ambos. Ocultar o robô
restaura o ícone do AI Usage Bar enquanto o painel estiver em execução.

### Conversar com o agente

Clique no robô e escolha **Conversar com o agente**. A janela abre fora de
projetos e volta ao primeiro plano se já estiver aberta. Use **Enter** para
enviar, **Shift + Enter** para pular linha e o botão de parar para interromper
a resposta. Abrir a janela pode retomar objetivos com preparação autorizada e consumir cota. Conversas, imagens, melhorias e
tarefas de memória pelo Codex usam o CLI com login ChatGPT e sem alternativa
por chave de API. O chat requer o serviço local ativo. Confira a franquia do
plano e eventuais [créditos adicionais do Codex](https://help.openai.com/en/articles/12642688).

- **Nova conversa** inicia um assunto. Em **Recentes**, clique no título para
  retomar uma conversa. O Kit consulta memórias e recebe os eventos da pergunta
  e da resposta. Mesmo se o envio falhar ou for interrompido, a pergunta pode
  já ter sido registrada pelo serviço.
- **Conversa privada** inicia um chat separado, sem gravar as mensagens no
  histórico da janela nem na memória do Kit. O agente continua consultando
  memórias. Ao fechar a janela ou trocar de conversa, o texto privado é descartado.
  O serviço mantém o identificador e o modo da sessão.
- A lixeira exclui apenas do histórico da janela. As memórias compartilhadas e
  seus backups permanecem. O histórico normal fica em
  `$XDG_DATA_HOME/agent-kit/conversations/history.sqlite` (por padrão em
  `~/.local/share`), fora do backup do palácio. Evite enviar segredos.

Clique no alto-falante **Ouvir resposta** abaixo de uma mensagem do agente
para ouvi-la em português do Brasil. Clique de novo para parar. Outra leitura,
um novo envio, a troca de conversa ou o fechamento da janela interrompem a
fala. As vozes são geradas por IA e o chat não grava o áudio.

Em **Voz** na barra lateral, escolha o modo de leitura manual.
O padrão é **Local**. O microfone e a leitura automática usam processamento
local mesmo se você escolher uma voz online para o botão de ouvir.

- **OpenAI** oferece Marin, Coral e Shimmer com GPT Realtime 2.1 mini ou GPT
  Realtime 2.1. Cada clique para ouvir envia a resposta escolhida, sem anexar
  o restante da conversa, à [API Realtime](https://developers.openai.com/api/docs/guides/realtime-conversations).
  O modelo recebe instruções para ler em português brasileiro e pode variar
  palavras. A [cobrança da API](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform)
  é separada do ChatGPT. Parar não desfaz o consumo já realizado.
- **Local** usa a voz instalada no computador. As conversas privadas sempre
  usam essa opção para leitura, independentemente da preferência da janela.

Para ativar a OpenAI, informe a [chave de API](https://platform.openai.com/api-keys)
no campo protegido e clique em **Usar OpenAI**. Nunca cole a chave na conversa.
A janela também reconhece `OPENAI_API_KEY` se estiver disponível ao abrir.
Apenas a preferência de modelo e voz e a opção de usar o chaveiro ficam em
`$XDG_DATA_HOME/agent-kit/voice.json`. Para guardar a chave entre sessões,
marque a opção de armazenamento no chaveiro do sistema. Para remover a cópia
do chaveiro, desmarque a opção e confirme em **Usar OpenAI**. No Linux Mint,
a reprodução online usa `python3-websockets` e `paplay`. O chaveiro opcional
usa `gir1.2-secret-1`. Salvar as opções não faz chamadas de voz.

Para usar a voz neural feminina local [Helena](https://huggingface.co/brunodbarros/piper-tts-pt_BR-helena-medium)
em pt-BR, execute `python3 tools/helena.py` uma vez na raiz do Kit e reabra a
janela. Requer `uv` para obter o Piper e `paplay` para reproduzir o áudio.
O modelo e as dependências ocupam cerca de 240 MiB em
`$XDG_DATA_HOME/agent-kit/voice/helena` (por padrão em `~/.local/share`).
Essa pasta é independente da atualização e remoção do indicador.
Sem o modelo, o chat pede a voz feminina do eSpeak NG ao Speech Dispatcher.
No Linux Mint, essa alternativa usa `python3-speechd`, `speech-dispatcher` e
`speech-dispatcher-espeak-ng`.

Nas conversas por texto, o Codex recebe a mensagem, trechos da memória e os pares
recentes de pergunta e resposta da conversa. Valem as políticas do provedor.
O chat executa `codex exec` em uma pasta temporária, com sessão efêmera,
sem hooks, ferramentas de shell ou pesquisa web. As mensagens são enviadas
pela entrada padrão. A janela usa o contexto pessoal e não abre o projeto do
terminal. O limite por mensagem é de 32 mil caracteres.

### Ações do agente

Clique no **+** ao lado do campo de mensagem em uma conversa normal. O botão
prepara um comando para completar e enviar. É possível também digitar ou falar
o pedido, inclusive pelo microfone do avatar. As ações ficam desativadas no
chat privado. O Kit reconhece pedidos diretos e nunca executa comandos
presentes nas respostas ou nas memórias.

| Ação | Exemplo de pedido | Atalho |
|---|---|---|
| Gerar uma foto | Gere uma foto de uma praia ao amanhecer | `/foto praia ao amanhecer` |
| Abrir um aplicativo | Abra a calculadora | `/abrir Calculadora` |
| Solicitar o fechamento | Feche o Firefox | `/fechar Firefox` |
| Pesquisar no navegador | Pesquise no Google trilhas em Minas Gerais | `/google trilhas em Minas Gerais` |
| Registrar uma correção | Aprenda que prefiro respostas curtas | `/aprender Prefiro respostas curtas` |
| Preparar uma proposta | Use o autoaprimoramento para corrigir o contador do microfone | `/melhorar corrigir o contador do microfone` |

**Fotos.** O Kit envia a descrição à geração de imagens do Codex CLI. O pedido
de geração não inclui histórico, memórias ou imagens do avatar. A geração
usa a cota da conta e depende da disponibilidade do recurso. A prévia fica
na conversa. Use **Salvar imagem** para escolher onde guardar o PNG original.
As imagens ficam no histórico SQLite local e saem dele com a
conversa. O Codex pode conservar uma cópia em `$CODEX_HOME/generated_images`
(por padrão em `~/.codex`). Excluir a conversa não remove cópias externas.

**Computador.** A abertura usa o nome do aplicativo visível no menu do sistema,
sem argumentos livres. O terminal usa o lançador padrão. No Cinnamon/X11, o
fechamento requer `gir1.2-wnck-3.0`. Confira a janela e confirme para enviar
o pedido normal de fechamento. O aplicativo pode perguntar se deve salvar.
A pesquisa abre a página de resultados do Google no navegador padrão. O chat
não lê os resultados. As ações de desktop são locais e não chamam o Codex
para decidir o que executar. O Google recebe os termos da busca. O texto
da interação fica no histórico normal e pode entrar no contexto de mensagens
posteriores.

**Aprendizado.** Use `/aprender` para salvar uma preferência na memória
compartilhada do Kit. Ela pode ser recuperada em conversas futuras. Não
inclua segredos. A preferência não altera permissões nem treina o modelo.

### Objetivos supervisionados

Em uma conversa normal, diga “Quero que você melhore o avatar. Ajuste o tamanho e acrescente uma margem”.
Para qualquer formulação, diga “Mostre as propostas” e use **Objetivos e avaliação → Novo objetivo**. Escolha **Autorizar etapas**
depois de conferir o escopo. **Conversar** envia como mensagem comum. **Só uma proposta** conserva
o fluxo manual. **Retomar pedido** recupera o texto da proposta selecionada para revisão no editor.
Propostas antigas continuam no histórico sem iniciar trabalho por conta própria.

- A autorização vale para o objetivo neste ambiente por sete dias, com até 48 consultas reservadas
  ao Codex. A janela normal agenda trabalho na abertura e a cada minuto. Ao entrar no privado,
  a preparação é interrompida. Por padrão, fechar a janela suspende o trabalho até reabrir.
- Para que o Kit retome o trabalho com a janela fechada, marque **Continuar pelo indicador**
  ao autorizar o objetivo ou ao retomá-lo. A opção começa desmarcada em cada autorização.
  O indicador do Cinnamon precisa estar em execução na versão atual. Ao abrir qualquer
  janela do chat, o indicador cede a vez. Não é necessário ativar o provedor de reflexão.
  Ocultar o indicador até o próximo login encerra o processo do indicador.
  Após a atualização, a nova versão entra em uso na próxima abertura do chat
  e no próximo início do indicador, normalmente no login.
- O plano tem até 20 etapas. Cada uma indica linhas do pedido, dependências, prioridade,
  riscos e critérios. Abra **Objetivos e avaliação** para acompanhar a revisão, pausar, cancelar ou
  retomar. Retomar renova a autorização de preparação. Cancelar rejeita o que estiver pendente
  e conserva o histórico e o que já foi instalado.
- **Ver proposta** abre a versão mais recente. Confirme cada aplicação ou reversão após ler o diff.
  A revisão após a aplicação compara novamente o pedido, o código e os testes da etapa.
  Rejeitar ou reverter pausa a sequência. A opção antiga de continuar uma única vez permanece
  para propostas avulsas. A fila não aplica, reverte, publica ou altera a identidade.
- O chat bloqueia o objetivo em caso de limite, falha persistente ou impedimento. Consulte o
  último evento. A oficina pode corrigir um teste reprovado uma vez por preparação. Uma etapa
  tem no máximo três tentativas por autorização. As etapas independentes podem avançar mesmo
  que uma delas esgote as tentativas. Falhas de cota ou login exigem atenção.
- O histórico de objetivos e de alterações fica em `conversations/history.sqlite`, separado dos
  backups do Palácio. Excluir uma conversa não exclui objetivos. O Palácio recebe sínteses de
  estado, experiências, métricas e observações. A fila usa apenas o consentimento local e as
  decisões do painel. Não inclua segredos nos pedidos ou no código.

### Capacidades e avaliação

Pergunte “O que você consegue fazer agora?”, “Quais melhorias foram aplicadas?” ou “Em que precisa melhorar?”.
O chat normal inclui um resumo operacional e seleciona detalhes conforme a pergunta. Essas mensagens
usam o provedor de conversa. A seleção pode incluir recortes de experiências, preferências, requisitos,
descrições de objetivos e resumos de propostas, além dos indicadores locais. Não inclua segredos nesses
campos. A consulta usa o serviço e o banco local. Nenhuma ferramenta de execução foi liberada ao modelo.

Para inspecionar localmente, use o botão **+** e **Diagnóstico local do chat** ou escreva
`/diagnostico`. O resultado compara o código carregado, a instalação e o repositório, mostra quando o
inventário foi atualizado e lista os campos e o tamanho da última chamada normal desde a abertura.
A prévia é uma simulação local. Não contém mensagens ou memórias. Para conferir os dados de uma seção,
use `/estado`, `/estado capacidades`, `/estado objetivos`, `/estado melhorias`, `/estado memória`,
`/estado ambientes` ou `/estado métricas`. Essas consultas abrem uma janela local, sem CLI de inferência,
voz automática ou registro no histórico de turnos. A leitura de capacidades usa a última descoberta.
“Como estão os objetivos?” e “Inventário” também têm respostas locais no chat.

Com uma janela normal aberta, o comando abaixo consulta o processo residente.

```sh
/usr/bin/python3 -B ~/.local/share/agent-kit/chat/chat_window.py --diagnostico
```

O diagnóstico compara impressões SHA-256 abreviadas, com valores nulos quando não há medição.
Se a instalação diferir da origem, confira a prévia do instalador. Se o código carregado diferir
do instalado, feche e reabra a janela ou reinicie o serviço indicado. Alterações no processo
do indicador requerem reinício separado. Veja [matriz e limites](INTEGRACAO_CHAT.md).

A opção **Capacidades, indicadores e oportunidades** fica no seletor
de **Objetivos e avaliação**. Use **Correta** ou **Incorreta** nas respostas sobre capacidades
e **Ajudou** ou **Não ajudou** nas propostas aplicadas. As métricas de opinião dependem dessas avaliações.

O painel compara os sucessos observados antes e depois das aplicações e reversões, por recurso.
A janela de cada lado vai até sete dias ou até a alteração vizinha. Para sinalizar variações,
exige pelo menos cinco resultados definitivos de cada lado e diferença mínima de 20 pontos
percentuais. Uma associação temporal não demonstra causalidade. O Kit conserva os eventos
de uso por até 90 dias de histórico na limpeza periódica, com categoria, horário e resultado,
sem argumentos nem conteúdo da ação. Pares de ações repetidos nos últimos 30 dias podem
motivar uma sugestão de atalho. Sugestões não iniciam ações.

A descoberta identifica arquivos e dependências locais sem abrir dispositivos, acionar o provedor ou testar
credenciais. Uma revisão `rev-` é uma impressão de metadados do arquivo. O nome do programa e a existência
de um arquivo não comprovam acesso. Resultados de execução expiram em 24 horas. Sucesso anterior,
autorização, descoberta e operação parcial aparecem separadamente. O chat privado não consulta o
inventário operacional e não inicia objetivos. O modo isolado continua reservado aos clientes compatíveis.

No terminal com sessão normal do Kit, use `agent-kit capabilities`. Os hooks de início e de perguntas
sobre capacidades também consultam o ambiente do cliente. A lista de arquivos é limitada. A detecção
conta declarações simples de servidores MCP em config.toml, arquivos de habilidades e modelos de
voz locais e interfaces de áudio e vídeo do Linux. Opções de modelo remoto não provam acesso.
Pergunte “Quais capacidades existem em outros ambientes?” para consultar observações recentes do Palácio,
limitadas aos registros devolvidos pela busca. Nenhum desses registros autoriza ações.

### Melhorias no próprio chat

Durante a implementação, o **Log da implementação** abre na conversa e mostra
o tempo decorrido e os horários de cada etapa. Ele registra o preparo, os
testes, as tentativas de correção, o backup e a instalação conforme acontecem.
Ao terminar, expanda o log junto à resposta para rever as etapas, inclusive
depois do reinício. Os registros ficam no histórico local, separados das
mensagens enviadas ao modelo, e são removidos ao excluir a conversa.

Para consultar o histórico, diga “Mostre as propostas” em uma conversa normal.
Escolha uma proposta pelo número para ver as alterações, os testes
e as decisões anteriores. O painel recupera os anexos antigos sem modificar
as conversas. O registro das propostas, inclusive pedidos e backups, permanece
no SQLite privado mesmo se você apagar a conversa.

| Objetivo | Exemplo por texto ou voz |
|---|---|
| Pedir uma mudança | Crie uma melhoria para reduzir o volume da leitura |
| Examinar o código | Mostre a proposta número dois |
| Pedir outra versão | Ajuste a proposta 2 para manter o volume anterior no modo privado |
| Descartar | Rejeite a proposta 2 |
| Instalar | Aplique a proposta número três |
| Desfazer | Reverta a proposta 3 |

**Revisar alterações** abre a proposta no painel. Se uma proposta antiga
falhou nos testes, use **Corrigir** ou diga “Corrija a proposta 4” para
gerar outra versão com o Codex. **Solicitar ajustes** abre um rascunho
para você completar. A revisão recebe
outro número e exige nova aprovação. **Aprovar e aplicar** e **Reverter** pedem
confirmação. Por texto ou voz, repita a frase indicada pelo chat em até dois
minutos, por exemplo “Confirmo aplicar a proposta três”. A confirmação vale
para aquela operação e aquela versão, na mesma conversa. Outra mensagem ou
a troca de conversa cancela o pedido. Se o reconhecimento errar, use **Revisar**
para conferir a transcrição antes de enviar. Revise o teste e o código antes
de aprovar. O código instalado executará com as permissões do seu usuário.

**Implementar com um clique.** Nas conversas normais, a mesma chamada que
gera a resposta indica se ela propõe uma mudança concreta no Kit. Essa indicação
fica separada do texto e controla a exibição de **Implementar** ao lado do áudio.
Respostas antigas sem essa informação usam o marcador de sugestão anterior.
O conteúdo da resposta, por si só, nunca inicia uma implementação.
O clique autoriza preparar, testar e instalar uma mudança para a sugestão
escolhida. A pergunta e a resposta correspondentes seguem para o Codex.
Se faltar uma decisão, responda à pergunta que aparece na conversa. O Kit usa
até duas consultas, incluindo o esclarecimento ou a correção de um teste.
É possível interromper a preparação antes da instalação.

Depois dos testes, o Kit confere a versão, salva o backup, instala e reinicia
o chat automaticamente. A conversa e o texto não enviado voltam à janela.
Confira o resultado na conversa e o histórico de propostas, onde também
é possível reverter. Uma falha ou um conflito interrompe o fluxo. O clique
não autoriza outras propostas, etapas futuras nem mudanças em segundo plano.

**Preparação por texto ou voz.** Também é possível dizer “Implementa uma melhoria pra gente
acompanhar isso então” ou “Pode implementar isso?” depois de uma sugestão.
Confira na janela de confirmação a pergunta e a resposta anteriores que vão
acompanhar o pedido. O Kit ignora comandos de gestão de propostas ao buscar esse
contexto. Escolha **Só uma proposta**, **Autorizar etapas** ou **Conversar**.
Cancelar preserva o texto no editor. O atalho `/melhorar` é opcional.
O gerente verifica o login ChatGPT, a cota do Codex
e as vagas de delegação. O trabalho usa uma vaga Codex por vez, exige pelo
menos 10% de folga nas janelas medidas e não recorre à API paga. O Codex CLI
recebe o objetivo e os módulos instalados de chat, avatar, voz, microfone e
estilo. Para ajustes, recebe também o pedido anterior e o patch. A geração
não inclui o perfil nem outras conversas. O Kit confere os arquivos contra
o manifesto e a pasta de origem registrada em `chat/source.txt`.

Se o filtro sinalizar uma possível credencial, o Kit descarta a proposta.
No fluxo do botão, se ainda houver uma tentativa, o Kit pede outra versão
sem reenviar o conteúdo bloqueado. O log identifica a parte sinalizada sem
exibir o trecho. Se a preparação falhar, **Tentar novamente** recupera a
sugestão selecionada, inclusive depois de reabrir a conversa.

Se a edição não encaixar ou a validação reprovar a mudança, o Kit tenta
corrigir uma vez. A segunda geração passa pela mesma verificação de cota
e recebe a tentativa anterior e um diagnóstico limitado, sem o log dos testes.
Se a correção falhar, o pedido volta ao editor. Só propostas validadas chegam
à aprovação.

**Instalação.** O Kit aceita apenas alterações nos módulos permitidos e um
teste de regressão. O teste deve falhar na base e passar com a mudança.
O Bubblewrap executa a suíte do chat em cópia somente leitura, sem rede
nem acesso à pasta pessoal. Requer Linux, Python 3, `ps` e `bwrap` com
namespaces. A aplicação e a reversão testam a cópia antes de gravar qualquer
arquivo. A versão aprovada é gravada no repositório, com um teste por
número, sem commit ou push. A instalação atualiza só os arquivos afetados
e o manifesto. A conversa volta na nova janela. O indicador recarrega o
estilo na atualização seguinte.

Se a instalação ou a inicialização falhar, o Kit restaura o backup.
Após interrupção forçada, abra o chat pelo indicador para concluir a
recuperação. Edições divergentes são preservadas. Quando duas propostas
mudam o mesmo arquivo, reverta primeiro a mais recente. Use **Solicitar
ajustes** para atualizar propostas incompatíveis com a versão instalada.

### Falar pelo microfone

Clique no microfone ao lado do botão de envio ou use **Ctrl + M** no chat.
Também vale clicar com o botão do meio no avatar flutuante. A janela mostra
**Ouvindo**, o tempo e o nível do microfone padrão do sistema.

- **Revisar**, **Ctrl + M** ou outro clique do meio no avatar encerra a fala
  e acrescenta a transcrição ao rascunho. Edite e envie com **Enter**.
  Aos 90 segundos, a gravação para e o texto fica para revisão.
- Para enviar sem revisar, clique na seta **↑** durante a gravação. A mensagem
  inclui o rascunho e a fala transcrita.
- **Esc** ou **Descartar** cancela a gravação ou a transcrição e preserva o
  rascunho. Minimizar ou fechar a janela também interrompe a captura.

O microfone só abre por comando seu. O Whisper reconhece português neste
computador, inclusive em conversas privadas. O Kit mantém o áudio em memória
durante o processamento e envia ao Codex apenas o texto da mensagem quando
você decide enviar. Valem as mesmas regras de histórico das mensagens digitadas.

Para preparar outro computador, execute `python3 tools/whisper.py` na raiz do
Kit. O preparo requer `uv` e baixa o modelo multilíngue e as dependências locais
(cerca de 251 MiB em `$XDG_DATA_HOME/agent-kit/voice/whisper`, por padrão em
`~/.local/share`). A gravação usa `parec` e `pactl` do pacote `pulseaudio-utils`.
Atualizar ou remover o indicador preserva a pasta do modelo.

### Avatar flutuante

No menu do robô ou na barra lateral do chat, escolha **Avatar flutuante**. Clique
em **Simular fala** para ver a animação sem chamar um modelo ou reproduzir
som. Ajuste o tamanho e clique em **Ativar**. O robô animado do Kit já vem
pronto para uso. A janela fica sobre as outras enquanto o chat estiver aberto,
mesmo minimizado. No Cinnamon, use a composição de janelas para obter o fundo
transparente.

- Clique no **microfone** no canto inferior direito do avatar para falar,
  mesmo com o chat minimizado. O contador vermelho indica a gravação. Clique
  na **seta** para enviar a fala na conversa atual ou no **×** para descartar.
  Se já houver um rascunho, a seta dá lugar ao botão de revisão, que abre o
  chat com o texto para você conferir antes do envio.
- Clique no **envelope** para ver a resposta ou conferir um aviso no chat.
  Arraste o avatar para movê-lo. Um clique duplo traz o chat de volta.
  Clique com o botão direito para ajustar o tamanho ou desativar o modo.
- Para usar uma imagem própria, escolha um PNG em repouso. Se quiser, adicione
  um segundo PNG com a boca aberta e o mesmo enquadramento. A troca da imagem
  em repouso limpa a de fala. **Usar robô do Kit** e **Salvar** removem as
  imagens personalizadas do perfil. Os originais ficam intactos.
- **Ouvir resposta** anima o avatar. A animação acompanha a intensidade do
  áudio do Piper e da OpenAI. O Speech Dispatcher usa movimento simulado.
  A animação funciona sem câmera ou microfone. Para ditar diretamente no
  campo de texto do chat, clique com o botão do meio no avatar.
- **Ler novas respostas automaticamente** começa desligado. Quando ativado,
  usa apenas a voz local nas conversas normais. Nas privadas, a leitura
  continua local e manual.

As imagens são reduzidas para até 960 pixels no lado maior, sem caminho de
origem. As cópias e os ajustes ficam no arquivo privado
`$XDG_DATA_HOME/agent-kit/.vtuber/profile.json`, por padrão em
`~/.local/share/agent-kit/.vtuber/profile.json`. O Kit não inclui esse perfil
no Git, em pacotes de instalação, no histórico, no palácio ou nos pedidos
ao Codex e à API de voz. O perfil permanece ao atualizar ou remover o
indicador. Para redefinir tudo, feche o chat e remova apenas esse arquivo.

## Fluxo e componentes

O daemon recebe um objeto JSON por conexão pelo socket Unix em
`$XDG_RUNTIME_DIR` ou na pasta privada do serviço. O socket é acessível a
processos da mesma conta. A fronteira de confiança é o usuário Linux.
O servidor não expõe uma porta TCP.

| Componente | Responsabilidade |
|---|---|
| [CLI e pontes](cmd/agent-kit) | Serviço, mensagens de hooks, MCP e verificação de instalação |
| [Palácio](internal/palace) | Arquivos, versões, relações, classificação, busca e snapshots |
| [Coordenação](internal/runtime) | Sessões, descoberta, tarefas, reservas, orçamento e revisões |
| [Adaptadores](adapters/runtime) | Identidade inicial, medição e execução por assinatura |
| [Gerente](adapters/herdr/gerente/HERDR.md) | Papéis dinâmicos, delegação visível no Herdr, worktrees e avaliação |

A pasta padrão é `~/.local/share/agent-kit/runtime/`, respeitando
`XDG_DATA_HOME`. Para testes use `AGENT_KIT_HOME` absoluto e privado, igual
no cliente e no servidor. A pasta nunca deve ficar dentro deste clone.

~~~text
runtime/
  config.json       provedores, fontes, notificações e retenção
  state.json        sessões, cotas, filas e controles de importação
  history.git/      checkpoints locais sem remoto
  backup.agekey     chave privada gerada no primeiro snapshot
  palace/
    notes/          Markdown por tipo, editável no Obsidian
    episodes/       eventos JSONL organizados por dia
    attachments/    arquivos adicionados pelo usuário
~~~

O índice SQLite em memória é refeito ao iniciar. O monitor relê os arquivos
modificados a cada 120 segundos por padrão. `agent-kit refresh` antecipa a leitura.
Use notas Markdown em UTF-8, com identificadores estáveis e links para IDs.
Arquivos sem metadados recebem um ID derivado do caminho. Exemplo de nota:

~~~markdown
---
id: projeto-aurora
kind: entity
context: [aurora, observatorio]
confidence: confirmed
---
# Aurora

O Observatório é o apelido usado pela equipe. Ver [[decisao-banco]].
~~~

A busca combina BM25, expansão de entidades e vínculos por similaridade de
contexto, recência e confiança. Ela não requer embeddings neurais. O pedido
atual, aliases, foco explícito e diretório orientam o ranking. Um lookup pode
encontrar uma memória formada em outra pasta. A qualidade depende da cobertura
das relações e termos, especialmente para sinônimos. Use `focus` para resolver
ambiguidades. Índices e leituras em memória crescem com o acervo.

## Fontes e histórico

Edite `config.json` localmente, depois reinicie `systemctl --user restart agent-kit`.
`Sources` é uma lista de objetos com `Kind`, `Path` absoluto e `Domain` opcional,
como `pessoal` ou `trabalho`. A lista vazia desativa a descoberta externa.

- `project` reconhece repositórios, manifestos, README.md e AGENTS.md.
- `library` e `experience` observam Markdown e texto. O limite de importação
  por arquivo é 512 KiB. Pastas ocultas, dependências, links, arquivos com nomes
  sensíveis e padrões conhecidos de segredos são ignorados. A filtragem é
  heurística. Não autorize diretórios com credenciais ou documentos restritos.
- `history` importa mensagens textuais JSONL de sessões antigas do Codex e
  Claude. Para arquivos `.jsonl.zst` é necessário o executável `zstd`. O importador também entende eventos `item_completed` e ignora etapas intermediárias.
- `ai-memory` copia páginas de uma wiki preexistente.
  A instalação grava o corte `Before` em segundos Unix. O importador JSONL e o da wiki ignoram arquivos modificados após o corte.
  A importação não recupera arquivos já excluídos nem transcrições incompletas.
  Até o serviço iniciar, nenhum histórico é processado.
- A opção adicional `AIMemory: true` permite consulta global ao comando
  `ai-memory search`. É uma federação de leitura. O padrão é desligado,
  pois um coletor externo pode conhecer conteúdo que o Kit não deve importar.
  O esquecimento confirmado bloqueia novas buscas federadas neste estado.
- A remoção de uma fonte interrompe o monitoramento. Dados importados permanecem
  até exclusão explícita. Mover arquivos entre fontes pode exigir reconciliação.

## Sessões, tarefas e privacidade

Na CLI, defina `AGENT_KIT_SESSION` antes de `agent-kit start` para manter
sessões separadas. O padrão é `cli`. As pontes usam IDs derivados do cliente
e da sessão. Os ganchos capturam o texto disponível e nomes de ferramentas,
sem copiar argumentos ou saídas de comandos. Uma conversa pode fornecer
apenas parte desses eventos conforme o suporte do cliente.

| Comando na conversa | Efeito no Kit |
|---|---|
| `modo privado` | Consulta permitida, sem captura de conteúdo |
| `modo isolado` | Suspende captura e recuperação |
| `modo normal` | Retoma a participação na memória |
| `trabalhe sozinho` | Sinaliza execução individual |
| `seja extremamente crítico` | Reforça a postura crítica |
| `não me interrompa por 2 horas` | Silencia notificações durante o período |
| `não aprenda nada com esse projeto` | Suspende gravação vinculada ao projeto atual |

Use os comandos no começo da mensagem. Aguarde a confirmação do modo antes
de enviar algo privado. O modo fica vinculado à sessão, inclusive após reiniciar
o serviço. O Kit mantém o mínimo de estado para respeitá-lo. Ele não apaga
contexto já recebido pelo modelo. Para isolamento desde o início use uma
sessão nova com as outras integrações de captura desativadas. **Os hooks
independentes do AI Memory, o próprio cliente e o provedor têm históricos
separados.** Um processo com acesso à mesma conta também pode ler os arquivos.

Os tipos de notas incluem `fact`, `preference`, `hypothesis`, `decision`,
`procedure`, `goal`, `intention`, `experience`, `interest`, `entity`, `library`,
`journal`, `profile`, `conflict`, `reminder` e `handoff`. O agente fornece
fontes e vínculos. Hipóteses do processamento autônomo continuam identificadas
como inferências. Pedidos estruturados podem ser enviados à CLI.

~~~sh
agent-kit start
agent-kit focus aurora
echo '{"op":"remember","kind":"goal","text":"Validar protótipo","context":["aurora"],"due":"2027-01-10T10:00:00-03:00"}' | agent-kit request
agent-kit handoff "Falta validar o protótipo no navegador."
agent-kit propose "Proposta de preferência para revisar mudanças."
agent-kit inbox
~~~

Use `replaces` com um ID anterior para preservar a evolução temporal.
`history: true` inclui versões antigas na busca. `links` liga registros
derivados à origem. Use `read ID`, `related ID` e `ack ID` para consultar e
reconhecer notificações. `promote ID identity ID`, `promote ID skill ID` e
`promote ID preference ID` aprovam propostas **somente no palácio local**.
A promoção para o código do kit exige revisão humana, generalização e uma
alteração separada no repositório.

Use `claim "Descrição" arquivo...` para reservar arquivos e `release` para
liberá-los. A reserva é cooperativa, expira após 45 minutos de inatividade
e termina ao final do turno. Não bloqueia editores externos. `agent-kit team`
encaminha comandos ao gerente Herdr instalado. Siga o procedimento do gerente
para decidir quando delegar. A ponte não lança auxiliares ao iniciar.

## Codex no chat e na fila

O Kit consulta `codex exec --help` antes de enviar dados. Com as opções do
[Codex CLI 0.180.0](https://github.com/openai/codex/releases/tag/rust-v0.180.0),
usa esforço baixo e respostas curtas para reflexão, esforço alto para preparar
alterações de código e médio nas demais tarefas. Os perfis interativos do
Herdr continuam escolhendo o esforço conforme a complexidade.

As chamadas efêmeras desativam a leitura de memórias nativas do Codex e os
resumos de raciocínio quando a CLI oferece essas opções. Só a pesquisa da fila
usa busca web. Em versões antigas, o Kit preserva o controle de busca por
configuração e omite opções ausentes. Uma falha de geração não repete o envio
para testar a compatibilidade.

O chat reserva espaço para a pergunta, as instruções e os dados atuais antes de
encaixar pares completos de conversa no orçamento de 64 mil caracteres. Se esses
dados sozinhos excederem o orçamento, a pergunta permanece inteira e o histórico
fica de fora. Os hooks evitam repetir a mesma memória na mesma resposta.

## Consumo e manutenção

Sem provedor autorizado, as tarefas permanecem em `agent-kit queue`.
O serviço prioriza trabalho interativo, aguarda cinco minutos após a última
mensagem e tenta um lote de até seis tarefas a cada quinze minutos.
Há revisões semanais, lembretes por prazo e registros de resultados.
O modelo recebe trechos de evidência, pode sugerir relações, hipóteses,
interesses, notas e pesquisas com URLs. A origem e o conteúdo devem ser
conferidos. A presença de uma URL não valida a conclusão.

Cada entrada de `Providers` recebe `Name`, `Meter` e `Command` (vetores de
argumentos), `Research` e `Estimate` em pontos percentuais por lote.
A ordem define a preferência. Instale somente executáveis de confiança.
O medidor retorna uma lista JSON de janelas com `Percent`, `Minutes` e
`ResetsAt` em segundos Unix. O executor recebe JSON em stdin com tarefa,
dados e instruções e devolve uma lista JSON de resultados. Veja o
[executor de referência](adapters/runtime/codex-worker.py). Outros provedores precisam de
um executor configurado.

A reserva considera todas as janelas. A meta de 5% tem corte preventivo
estimado em 4 pontos. Quando faltam de 5 a 30 minutos para uma janela vencer,
o limite dessa janela pode chegar a 10 pontos fora de horários intensos. O
sistema preserva 20 pontos da conta. Os parâmetros locais são `StopAt`, `ExpiringStopAt` e `Reserve` em pontos percentuais. Para desativar inferências, deixe `Providers` vazio. Uso simultâneo,
arredondamento e atualizações atrasadas impedem garantia de teto exato.
O serviço usa o maior valor entre estimativa e variação observada. Telemetria
ausente impede o início ou bloqueia a janela após a chamada. A CLI `quota`
consulta os medidores configurados. Falhas de execução entram em espera e
ficam na fila após três tentativas.

## Preservação e esquecimento

O Git local acompanha `notes` e `episodes` aproximadamente a cada hora.
`agent-kit checkpoint` antecipa uma revisão. Sem diretório de backup
configurado, esses checkpoints continuam no mesmo disco.

Com `BackupDir` configurado, há uma cópia diária do conteúdo do palácio,
incluindo anexos, com retenção padrão de 14 snapshots. `agent-kit backup`
antecipa uma cópia. A validação descriptografa, extrai e reconstrói o índice
numa pasta temporária antes de publicar o arquivo. O estado de execução,
configuração, histórico Git e a chave ficam fora do snapshot. **Guarde
`backup.agekey` separadamente em local seguro. Sem a chave, não há restauração.**

~~~sh
agent-kit verify /midia/backup/palace-EXEMPLO.tar.gz.age
agent-kit restore /midia/backup/palace-EXEMPLO.tar.gz.age /copia-segura/backup.agekey /destino/novo
~~~

A restauração recusa um palácio existente. Para usar a cópia, configure o
novo diretório de dados ao iniciar o serviço e os clientes. Revise as fontes
antes de qualquer nova importação.

`agent-kit forget ID` apresenta o escopo e um código. Confirme somente após
revisão com `agent-kit forget ID CODIGO`. Essa operação apaga a cadeia de
versões e derivados com vínculos explícitos, **reinicia todo o histórico
Git local do palácio** e substitui os snapshots reconhecidos no destino
atual. Confira referências indiretas, arquivos de origem, backups fora do
destino, clientes, histórico de terceiros e cópias desconectadas separadamente.
Não há garantia de apagamento físico ou de detecção de paráfrases sem vínculos.

## Verificação

~~~sh
go test -race ./...
go vet ./...
python3 -B -m unittest discover -s tests
python3 -B -m unittest discover -s adapters/herdr/gerente/tests
~~~
