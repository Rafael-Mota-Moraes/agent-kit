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
  use `runtime codex opencode` e, se desejar, `claude herdr`.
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
./install.sh --dry-run --activate runtime codex opencode --source "project=$HOME/projetos"
~~~

Reabra os clientes para recarregar os hooks. Confira a confiança dos hooks
na interface de cada cliente. Os adaptadores suportam o formato hooks.json
do Codex, o plugin do OpenCode 2 e os hooks em settings.json do Claude Code.
O instalador registra o MCP no Codex e OpenCode 2. Nos demais clientes, o
servidor stdio usa o comando `~/.local/bin/agent-kit mcp`. Clientes sem identificação
de sessão precisam de uma ponte de eventos ou da CLI. O MCP não inicia sessões
nem oferece aprovação, exclusão ou execução de shell.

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

O indicador consulta `agent-kit status` a cada 15 segundos. A consulta periódica
não chama modelos nem exibe textos do palácio. Para investigar um alerta, execute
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
a resposta. Abrir a janela não gasta cota. As respostas de IA usam o Codex CLI
instalado e autenticado na conta Linux e requerem o serviço local ativo.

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

Em **Voz · Marin** na barra lateral, escolha o modo de leitura.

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
| Preparar uma proposta | Melhore seu código para corrigir o contador do microfone | `/melhorar corrigir o contador do microfone` |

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

### Melhorias no próprio chat

Abra **Melhorias** na barra lateral de uma conversa normal ou diga “abra o
painel de melhorias”. Escolha uma proposta pelo número para ver as alterações, os testes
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

**Solicitar ajustes** abre um rascunho para você completar. A revisão recebe
outro número e exige nova aprovação. **Aprovar e aplicar** e **Reverter** pedem
confirmação. Por texto ou voz, repita a frase indicada pelo chat em até dois
minutos, por exemplo “Confirmo aplicar a proposta três”. A confirmação vale
para aquela operação e aquela versão, na mesma conversa. Outra mensagem ou
a troca de conversa cancela o pedido. Se o reconhecimento errar, use **Revisar**
para conferir a transcrição antes de enviar. Revise o teste e o código antes
de aprovar. O código instalado executará com as permissões do seu usuário.

**Preparação.** Use `/melhorar` para pedir a identificação de uma falha ou
acrescente um objetivo. O gerente verifica o login ChatGPT, a cota do Codex
e as vagas de delegação. O trabalho usa uma vaga Codex por vez, exige pelo
menos 10% de folga nas janelas medidas e não recorre à API paga. O Codex CLI
recebe o objetivo e os módulos instalados de chat, avatar, voz, microfone e
estilo. Para ajustes, recebe também o pedido anterior e o patch. A geração
não inclui o perfil nem outras conversas. O Kit confere os arquivos contra
o manifesto e a pasta de origem registrada em `chat/source.txt`.

**Instalação.** O Kit aceita apenas alterações nos módulos permitidos e um
teste de regressão. O teste deve falhar na base e passar com a mudança.
O Bubblewrap executa a suíte do chat em cópia somente leitura, sem rede
nem acesso à pasta pessoal. Requer Linux, Python 3, `ps` e `bwrap` com
namespaces. A versão aprovada é gravada no repositório, com um teste por
número, sem commit ou push. A instalação atualiza só os arquivos afetados
e o manifesto. A conversa volta na nova janela. O indicador recarrega o
estilo na atualização seguinte.

Se um teste, a instalação ou a inicialização falhar, o Kit restaura o backup.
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
  funciona com a voz já configurada nas conversas normais e pode gerar custos
  na API da OpenAI. Nas privadas, a leitura continua local e manual.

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
| [Adaptadores](adapters/runtime) | Identidade inicial, OpenCode 2, medição e execução por assinatura |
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
  Claude. Para arquivos `.jsonl.zst` é necessário o executável `zstd`. O importador também entende eventos `item_completed` e ignora etapas intermediárias. `opencode` lê mensagens e partes de texto do SQLite do OpenCode 2
  em modo somente leitura. `ai-memory` copia páginas de uma wiki preexistente.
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
[executor de referência](adapters/runtime/codex-worker.py). Para usar também o OpenCode Go adicione uma entrada a `Providers` com
`Name` igual a `go`, `Meter` igual a `["/caminho/bridge/meter.py","go"]`,
`Command` igual a `["/caminho/bridge/opencode-worker.py","opencode-go/hy4-flash"]`,
`Estimate` igual a 1 e `Research` falso. Use os caminhos absolutos instalados em
`~/.local/share/agent-kit/bridge/` e um modelo elegível do gerente. A ponte
exige o registro local de confirmação do gerente para cobrança extra e recarga
desabilitadas, verifica o perfil sem ferramentas e recusa pesquisas. O OpenCode
pode arquivar as sessões no próprio histórico. Outros provedores precisam de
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
