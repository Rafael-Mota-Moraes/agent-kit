# Memória e coordenação local

O Agent Kit compartilha registros, preferências e tarefas entre clientes na mesma
conta Linux. Os dados ficam no diretório pessoal. O serviço permite consultar
sessões, reservar arquivos e retomar o trabalho em outro cliente.

## Instalação

Requer Git, Python 3.11+, Go 1.26+ com CGO, GCC e systemd de usuário para
inicialização automática. O primeiro build pode baixar módulos fixados em
`go.sum`. Não precisa de Docker nem de servidor de modelos local.

Para revisar a instalação completa, execute na raiz do clone.

~~~sh
./install.sh --dry-run --discover --boot --background-codex
~~~

A prévia não ativa clientes nem importa conversas. Remova `--dry-run` para
obter a confirmação de instalação. Verifique cuidadosamente as opções.

- `--discover` seleciona os clientes detectados e mostra as fontes encontradas.
  No Cinnamon, também seleciona o indicador do serviço.
  Inclui o gerente completo quando há Codex e Herdr. Para selecionar manualmente,
  use `runtime codex` e, se desejar, `claude herdr`.
- `--activate` inicia agora e habilita no login. `--boot` também pede ao
  loginctl a permanência do gerenciador de serviços do usuário (linger).
  Essa opção afeta todos os serviços da conta, inclusive após logout. Dependendo
  da máquina, pode exigir autorização do sistema e acesso ao diretório pessoal no boot.
- `--background-codex` autoriza o envio dos assuntos enfileirados por `research`
  à assinatura configurada no Codex. Antes de habilitar, verifique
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
O instalador registra o MCP no Codex (`config.toml`) e no Claude Code
(`~/.claude.json`). Feche o Claude Code durante a instalação, pois ele
também grava esse arquivo e a mudança concorrente cancela a escrita. Nos demais clientes, o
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

### Atualizar uma instalação anterior

Use `./install.sh --dry-run runtime` para revisar a migração. Repita com
`./install.sh --activate runtime` para instalar e reiniciar o serviço.
Inclua `herdr` se tiver o gerente completo. Os blocos de instruções gerenciados
nos clientes já integrados também são atualizados. A opção antiga `--personal`
continua como alias de `--discover`.

O instalador remove módulos antigos de conversa, voz e autoaprimoramento
somente se o manifesto confirmar que continuam intactos. Preserva históricos,
modelos locais, preferências, arquivos modificados e o palácio. As reflexões e
revisões automáticas pendentes ficam arquivadas em `ArchivedJobs` no arquivo
`state.json`, fora da fila de execução. Os registros antigos permanecem disponíveis
para consulta. Reabra os clientes e o indicador para carregar a nova versão.

## Indicador do Cinnamon

O robô e os painéis usam preto e roxo. Os olhos do robô indicam o estado do
serviço. Olhos abertos indicam disponibilidade, três pontos indicam trabalho
em segundo plano, uma exclamação sinaliza avisos ou falhas e olhos fechados
indicam que a última consulta ficou sem resposta. Passe o mouse para
ler o estado ou clique para conferir sessões, fila, registros e o último backup.
O serviço pode estar disponível enquanto há tarefas aguardando cota ou ociosidade.

O painel do robô deixa os atalhos de captura de tela disponíveis. Para fechá-lo,
clique novamente no robô, pressione **Esc** com o painel em foco ou use **Fechar painel**.

Clique em **Atenção** ou em **Ver avisos do serviço** para consultar até
cinco avisos por vez. **Marcar como lido** retira o aviso da lista e mantém
o registro. A indicação de atenção também pode sinalizar um alerta do serviço
ou registros inválidos.

O indicador consulta `agent-kit status` a cada 15 segundos. Essa consulta de estado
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

## Fluxo e componentes

O daemon recebe um objeto JSON por conexão pelo socket Unix em
`$XDG_RUNTIME_DIR` ou na pasta privada do serviço. O socket é acessível a
processos da mesma conta. A fronteira de confiança é o usuário Linux.
O servidor não expõe uma porta TCP.

| Componente | Responsabilidade |
|---|---|
| [CLI e pontes](cmd/agent-kit) | Serviço, mensagens de hooks, MCP e verificação de instalação |
| [Palácio](internal/palace) | Arquivos, versões, relações, classificação, busca e snapshots |
| [Coordenação](internal/runtime) | Sessões, descoberta, tarefas, reservas, orçamento e pesquisas |
| [Adaptadores](adapters/runtime) | Instruções dos clientes, indicador, medição e pesquisa por assinatura |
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
`journal`, `profile`, `conflict`, `reminder` e `handoff`. O cliente fornece
fontes e vínculos. Resultados de pesquisas ficam identificados como hipóteses. Pedidos estruturados podem ser enviados à CLI.

~~~sh
agent-kit start
agent-kit focus aurora
echo '{"op":"remember","kind":"goal","text":"Validar protótipo","context":["aurora"],"due":"2027-01-10T10:00:00-03:00"}' | agent-kit request
agent-kit handoff "Falta validar o protótipo no navegador."
agent-kit inbox
~~~

Use `replaces` com um ID anterior para preservar a evolução temporal.
`history: true` inclui versões antigas na busca. `links` liga registros
derivados à origem. Use `read ID`, `related ID` e `ack ID` para consultar e
reconhecer notificações.

Use `claim "Descrição" arquivo...` para reservar arquivos e `release` para
liberá-los. A reserva é cooperativa, expira após 45 minutos de inatividade
e termina ao final do turno. Não bloqueia editores externos. `agent-kit team`
encaminha comandos ao gerente Herdr instalado. Siga o procedimento do gerente
para decidir quando delegar. A ponte não lança auxiliares ao iniciar.

## Pesquisas e consumo

Somente `agent-kit research ASSUNTO` e a operação equivalente no MCP ou na
API local enfileiram pesquisas. Salvar uma preferência, um interesse ou uma
meta e encerrar uma sessão apenas atualiza a memória. Lembretes com prazo
continuam gerando avisos. A fila não prepara alterações no código ou nas skills.

Sem provedor de pesquisa autorizado, as tarefas permanecem em `agent-kit queue`.
O serviço prioriza trabalho interativo, aguarda cinco minutos após a última
mensagem e tenta um lote de até seis pesquisas a cada quinze minutos.
O executor consulta `codex exec --help` antes de enviar dados. Quando a CLI
oferece essas opções, usa esforço médio, busca web e desativa a leitura de
memórias nativas e os resumos de raciocínio. Os perfis do Herdr continuam
escolhendo o esforço conforme a complexidade. Confira as fontes e o conteúdo
dos resultados antes de usá-los.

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
