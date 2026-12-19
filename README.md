# Agent Kit

O Agent Kit reúne minhas instruções, skills e personalizações para assistentes de IA. Inclui a [skill gerente](skills/gerente/SKILL.md) e [27 skills de Matt Pocock](INTEGRATIONS.md#skills-de-matt-pocock) para engenharia e produtividade. Os recursos de automação dependem das ferramentas escolhidas.

[Primeira instalação](#instalação-interativa) · [Componentes](#o-que-instalar) · [Atualização](#atualizar-o-kit) · [Backup](#backup-e-restauração) · [Uso sem instalar](#usar-em-outro-ambiente) · [Solução de problemas](#solução-de-problemas)

## Agente pessoal local

O [guia do serviço](RUNTIME.md) cobre memória compartilhada, integração com os clientes,
fontes, cotas, backup e restauração. O serviço em Go é opcional. Os perfis anteriores
continuam disponíveis sem instalar o serviço.

~~~sh
./install.sh --dry-run --personal --boot
~~~

Confira clientes e fontes na prévia. A opção `--personal` inclui históricos existentes.
Para começar apenas com conversas novas, selecione os clientes explicitamente
com `./install.sh --activate runtime codex opencode`. O processamento autônomo
por assinatura exige a opção adicional `--background-codex`.

## Skills disponíveis

Use `python3 kit.py skills` para consultar o inventário do repositório por origem.
As pastas em [skills/](skills/) incluem os arquivos auxiliares de cada skill.
Por exemplo, `python3 kit.py render grilling` mostra o texto para uma entrevista
e `python3 kit.py render tdd` mostra o fluxo de desenvolvimento orientado a testes.

Os perfis portátil, Codex, Herdr e OpenCode incluem as 28 skills do kit.
Se o plugin de Matt Pocock já estiver configurado no Codex, o instalador mantém
essa escolha e evita instalar cópias avulsas. O OpenCode recebe os arquivos
diretamente. As skills do AI Memory, as de sistema e as fornecidas por plugins
da OpenAI dependem das respectivas [integrações](INTEGRATIONS.md).

## Instalação interativa

Em uma máquina nova, use um terminal Linux com Git e Python 3.11 ou mais recente. O repositório é **privado**. Autentique o Git com uma conta que tenha acesso a `Rafael-Mota-Moraes/agent-kit`. Execute os comandos como usuário comum, sem `sudo`.

~~~sh
git clone https://github.com/Rafael-Mota-Moraes/agent-kit.git
cd agent-kit
./install.sh
~~~

Se já tiver o clone, siga [Atualizar o kit](#atualizar-o-kit). Para explorar as opções sem gravar arquivos pessoais, use `./install.sh --dry-run` dentro do repositório.

### Como escolher

O menu começa com todas as opções desmarcadas. Ao navegar, leia a descrição do item em destaque.

| Etapa | Teclas | Ação |
| --- | --- | --- |
| Menu | **↑** e **↓** | Navegar pelos componentes |
| Menu | **Espaço** | Marcar ou desmarcar o item atual |
| Menu | **A** | Alternar entre todos e nenhum |
| Menu | **Enter** | Revisar os arquivos que serão criados ou atualizados |
| Menu | **Esc** ou **Q** | Sair sem instalar |
| Prévia | **S** e **Enter** | Confirmar a instalação |
| Prévia | **V** e **Enter** | Voltar ao menu mantendo a seleção |
| Prévia | **Enter** com a resposta vazia | Cancelar |

Em um terminal simples, digite os números separados por espaços, por exemplo `1 3`, e pressione **Enter**. Confira as marcações e envie uma linha vazia para revisar.

**O instalador aplica as personalizações do repositório.** Ele avisa sobre comandos ausentes. Instale os programas de terceiros e configure contas, serviços, plugins e conexões MCP separadamente. Os perfis individuais de personalização não baixam modelos nem transferem conversas. A seleção do serviço e suas fontes é descrita no guia do agente pessoal.

### O que instalar

Para começar com um cliente, marque `codex` ou `opencode`. Para usar o gerente completo com o Codex no Herdr, marque `codex` e `herdr`. Acrescente `zsh` se quiser a função de shell. Para ler a skill em outro assistente, escolha `portable`.

| Opção | O que muda nos caminhos padrão |
| --- | --- |
| `runtime` | Compila o núcleo (Go 1.25+, GCC e CGO), prepara o serviço systemd de usuário e integra os clientes selecionados. |
| `indicator` | Inclui o serviço e o [indicador do agente](RUNTIME.md#indicador-do-cinnamon) na bandeja do Cinnamon, com [chat pessoal pelo Codex](RUNTIME.md#conversar-com-o-agente), [fotos, melhorias e ações no computador](RUNTIME.md#ações-do-agente), [microfone com transcrição local](RUNTIME.md#falar-pelo-microfone), [avatar flutuante](RUNTIME.md#avatar-flutuante) e início no login gráfico. |
| `claude` | Inclui o serviço, instruções e hooks para Claude Code. |
| `portable` | Copia `INSTRUCTIONS.md` e `skills/` para `~/.local/share/agent-kit/portable/`, sem escolher cliente ou modelo. |
| `codex` | Integra instruções em `~/.codex/AGENTS.md` e instala as skills em `~/.codex/skills/`. Preserva o gerente completo já instalado. |
| `opencode` | Instala instruções com as [regras do Jev](adapters/opencode/jev.md) e skills em `~/.config/opencode/`. O atalho `~/.opencode/bin/opencode2` espera `opencode` na mesma pasta. |
| `local` | Configura `providers.local` em `~/.config/opencode/opencode.json` para usar Qwen em `127.0.0.1:18080`. Mantém a escolha do modelo principal. |
| `herdr` | Instala no Codex o [gerente completo](adapters/herdr/gerente/HERDR.md), quatro perfis auxiliares e `~/.local/bin/herdr-delegate`. Requer `hc` em `~/.local/bin/` e Zsh em `/usr/bin/zsh`. |
| `zsh` | Adiciona a função `codex` a `~/.zshenv` para os terminais do Herdr. Abra um novo terminal para usá-la. |
| `appearance` | Aplica tema escuro, som, fonte e espaçamento em `~/.config/herdr-app/settings.json`. |
| `memory` | Aplica idioma inglês e limites de consolidação em `~/.local/share/ai-memory/config.toml`. O serviço, os hooks e as seis skills são geridos pelo [AI Memory](INTEGRATIONS.md#ai-memory). |
| `tray` | Adiciona o cartão do OpenCode ao AI Usage Bar 1.48.1. Com `indicator`, o consumo aparece no menu do robô. Requer o painel instalado ou o [código-fonte da versão compatível](INTEGRATIONS.md#ai-usage-bar). |
| `providers` | Desativa Z.ai, OpenRouter e Anthropic em `~/.config/ai-usagebar/config.toml`. É independente do cartão do OpenCode. |
| `qwen` | Instala `~/.local/bin/qwen`, a CLI e exemplos em `~/.local/share/agent-kit/qwen/`. Veja [como preparar o servidor e os pesos](tools/qwen/README.md). |

Os destinos respeitam `CODEX_HOME`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `AI_MEMORY_DATA_DIR` e `ZDOTDIR` quando definidos. Confira os caminhos na prévia. O instalador recusa destinos fora da pasta pessoal ou que passem por links simbólicos.

### Escolher pelo nome e conferir a instalação

Para listar as opções e simular uma combinação antes de instalar, execute na raiz do clone.

~~~sh
./install.sh --list
./install.sh --dry-run codex opencode herdr
~~~

Se a prévia estiver correta, repita sem `--dry-run`. Ao informar os nomes, você pula o menu e ainda pode revisar e confirmar a gravação.

~~~sh
./install.sh codex opencode herdr
~~~

Para conferir o resultado, repita a simulação com os mesmos nomes. Se os arquivos continuam idênticos, a prévia mostra `Arquivos a gravar: 0`. Essa verificação cobre os arquivos do kit. Confirme as dependências e o acesso de cada cliente com o [guia das integrações](INTEGRATIONS.md).

## Atualizar o kit

Abra um terminal na pasta `agent-kit` do clone existente. Confira a branch `main` e eventuais edições locais antes de atualizar. Se houver mudanças próprias, preserve-as antes de continuar.

~~~sh
git status --short --branch
git pull --ff-only
./install.sh
~~~

O `git pull` atualiza o clone. No menu, marque de novo os componentes que deseja atualizar. O instalador ignora arquivos idênticos. Desmarcar um componente mantém a instalação existente. Para atualizar o gerente completo, selecione `herdr`.

## Backup e restauração

Antes de substituir arquivos, o instalador cria um backup privado em `~/.local/state/agent-kit/backups/` e informa o caminho exato. Cada cópia mantém o caminho relativo à pasta pessoal. Por exemplo, a versão anterior de `~/.codex/AGENTS.md` fica em `<pasta-do-backup>/.codex/AGENTS.md`. Arquivos recém-criados não têm versão anterior.

Para desfazer uma mudança, localize o backup da execução, compare o arquivo salvo com o atual e restaure apenas o conteúdo desejado. Preserve edições feitas depois da instalação. Trate os backups como dados privados, pois arquivos de configuração preexistentes podem conter segredos.

O instalador atualiza blocos delimitados em `AGENTS.md` e `.zshenv` e preserva chaves alheias nos ajustes JSON e TOML. Não há desinstalação automática. Para retirar uma integração, remova somente os blocos ou arquivos que identificou como pertencentes ao kit.

## Solução de problemas

| Sintoma | O que conferir |
| --- | --- |
| `Repository not found` ao clonar | Confira se a conta autenticada no Git tem acesso ao repositório privado. Se já usa GitHub CLI com essa conta, pode clonar com `gh repo clone Rafael-Mota-Moraes/agent-kit`. |
| Python incompatível ou Git ausente | Confira `python3 --version` e `git --version`. Use Python 3.11 ou mais recente e um clone Git, pois a exportação lê a lista de arquivos versionados. |
| Apareceu uma lista numerada | Use os números ou amplie o terminal para pelo menos 50 colunas e 12 linhas. A lista também funciona sem suporte a `curses`. |
| Falta o painel Cinnamon | Defina `USAGEBAR_SRC` com a pasta do código-fonte do AI Usage Bar 1.48.1, que contém `linux-mint/`, ou desmarque `tray` e prossiga com os demais itens. |
| Conflito na função `codex` ou na configuração | Confira o arquivo indicado e desmarque a opção em conflito para instalar as demais. Compare o trecho em [codex.zsh](adapters/herdr/codex.zsh) antes de combiná-lo com uma função sua. |
| `git pull --ff-only` recusado | Confira a branch e o histórico local. Se as versões divergiram, resolva a divergência antes de reinstalar. |

## Usar em outro ambiente

Leia [INSTRUCTIONS.md](INSTRUCTIONS.md) e a pasta da skill desejada. Para gerar o material a partir de um clone do repositório, use Python 3.11 ou mais recente e Git.

~~~sh
python3 kit.py list
python3 kit.py render gerente
python3 kit.py export dist/portable
~~~

Em um chat simples, cole a saída de `render gerente` e peça, por exemplo, “Atue como gerente e planeje a revisão desta alteração, sem delegar”. Em um cliente que lê `SKILL.md`, use a pasta `skills/gerente/` e incorpore apenas as instruções gerais aplicáveis ao projeto.

| Perfil de exportação | Conteúdo |
| --- | --- |
| `portable` (padrão) | `INSTRUCTIONS.md` e `skills/` sem seleção de modelo ou dependência de um cliente |
| `codex` | `AGENTS.md`, skills e metadados para ativação explícita do gerente |
| `opencode` | `AGENTS.md` com as orientações pessoais sobre Jev e as skills |
| `herdr` | Gerente com automação para Codex e OpenCode, referências, testes, perfis auxiliares, lançador e trecho de Zsh |

~~~sh
python3 kit.py export dist/codex --profile codex
python3 kit.py export dist/opencode --profile opencode
python3 kit.py export dist/herdr --profile herdr
~~~

Cada exportação exige uma pasta nova. Use outro destino para uma nova versão. Os pacotes são cópias independentes. O comando não instala nada, não abre sessões, não consulta serviços e não sincroniza mudanças com o diretório pessoal. Os perfis são alternativas para uma mesma skill. Evite expor duas versões com o mesmo nome ao mesmo cliente.

## Inventário

O [catálogo](catalog.toml) registra as versões observadas e as dependências de terceiros. Consulte o [guia das integrações](INTEGRATIONS.md) para recuperar a configuração em outra máquina.

| Integração | O que está neste repositório |
| --- | --- |
| AI Memory | [Preferências selecionadas](adapters/ai-memory/preferences.toml) e inventário das seis skills, hooks e MCP |
| AI Usage Bar | [Extensão para o painel do Cinnamon](extensions/usagebar-opencode) com uso e cotas do OpenCode |
| Codex | [Metadados e quatro perfis auxiliares](adapters/codex), inventário dos plugins e servidores MCP |
| OpenCode | [Regras de decisão, atalho e exemplos do provedor local](adapters/opencode) e [CLI local opcional do Qwen](tools/qwen/README.md) |
| Herdr | [Automação de delegação, integração com Zsh e preferências visuais](adapters/herdr) |

## Manter o kit

Edite a versão portátil em `skills/<nome>/SKILL.md`. Coloque integrações específicas em `adapters/` e registre suas dependências em `catalog.toml`. Para uma nova skill, adicione a pasta ao Git antes de exportar. O exportador lê os nomes versionados e usa o conteúdo atual dos arquivos. O comando `render` inclui apenas o texto principal da skill e as instruções gerais. Para referências e scripts, use `export`.

Mantenha ajustes privados em `local/` e as saídas em `dist/`. Revise `git diff --cached` antes de fazer commit. O Git ignora essas duas pastas, mas a seleção do que versionar continua importante. Não importe diretórios pessoais inteiros, credenciais, sessões, memórias, bases de uso, históricos ou pesos de modelos.

~~~sh
python3 -B -m unittest discover -s tests
python3 -B -m unittest discover -s adapters/herdr/gerente/tests
git diff --check
~~~

A primeira suíte cobre catálogo, pacotes, links, instalação em diretórios temporários, cancelamento e recuperação de falhas. A segunda usa PyYAML, Git local e simuladores dos clientes em Linux. Não exige inferência.
