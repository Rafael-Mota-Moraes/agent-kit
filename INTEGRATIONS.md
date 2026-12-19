# Recuperar as integrações

Use o [catálogo](catalog.toml) como referência da máquina de origem. Cada seção é opcional. Os arquivos são fragmentos para conferir e combinar com a configuração existente. Preserve as permissões e os segredos locais.

## AI Memory

A instalação observada usa `ai-memory` com serviço de usuário, MCP no Codex e no OpenCode, hooks do Codex e o plugin gerado `ai-memory-opencode2.ts`. As seis skills em `~/.agents/skills/ai-memory-*/` são mantidas pelo próprio AI Memory. Os nomes constam no catálogo.

Em outra máquina, obtenha o [AI Memory](https://github.com/akitaonrails/ai-memory) e revise as opções de `ai-memory setup` para o serviço e os clientes que deseja conectar. Isso pode alterar a configuração dos clientes e ativar a captura de atividade. Confira `ai-memory status` depois de configurar. Compare [preferences.toml](adapters/ai-memory/preferences.toml) com as seções correspondentes da configuração gerada. Os ajustes de idioma e limites refletem o ambiente de origem.

Gere os hooks, as skills e a autenticação no novo ambiente. O repositório não contém o banco, a wiki, as experiências do gerente, os dados coletados nem o segredo de acesso ao serviço. Clonar o kit não recupera essas memórias.

Para restaurar as seis skills do AI Memory na pasta compartilhada dos clientes,
use `ai-memory install-skills --scope global --agent agents` após instalar o serviço.
O diretório padrão é `~/.agents/skills/`. Não é preciso copiar a wiki para
recuperar essas instruções.

## AI Usage Bar

A [extensão](extensions/usagebar-opencode) acrescenta o cartão do OpenCode, lê métricas do banco local em modo de leitura e consulta cotas pela CLI. O painel base e `tray_model.py` vêm de [AI Usage Bar 1.48.1](https://github.com/akitaonrails/ai-usagebar). A [licença do projeto original](extensions/usagebar-opencode/LICENSE.upstream) acompanha o patch.

No Cinnamon, mantenha a inicialização automática dos dois programas. Com
`./install.sh indicator tray`, o AI Usage Bar publica o resumo e os comandos
de painel, atualização e terminal no barramento D-Bus da sessão. O ícone
separado fica oculto quando o robô assume o menu. Se apenas um dos dois
estiver ativo, ele continua funcionando sozinho.

Para montar uma cópia separada, defina `USAGEBAR_SRC` com a raiz dos fontes dessa versão e rode a partir da raiz do kit.

~~~sh
(
  set -eu
  : "${USAGEBAR_SRC:?Defina a pasta dos fontes do AI Usage Bar}"
  mkdir -p dist
  mkdir dist/tray
  cp "$USAGEBAR_SRC/linux-mint/ai-usagebar-tray" "$USAGEBAR_SRC/linux-mint/tray_model.py" dist/tray/
  cp extensions/usagebar-opencode/ai_usagebar_opencode.py dist/tray/
  git -C dist/tray apply --check "$PWD/extensions/usagebar-opencode/tray.patch"
  git -C dist/tray apply "$PWD/extensions/usagebar-opencode/tray.patch"
  git -C dist/tray apply "$PWD/extensions/usagebar-opencode/indicator.patch"
  git -C dist/tray apply "$PWD/extensions/usagebar-opencode/window.patch"
)
~~~

Mantenha os três arquivos juntos. O painel requer o ambiente gráfico e os recursos do instalador original. O fragmento [providers.toml](extensions/usagebar-opencode/providers.toml) registra os três provedores desativados. Confira essas escolhas antes de aplicá-las.

## Codex

O perfil `codex` fornece a skill com `allow_implicit_invocation` desativado. Compare a pasta exportada com a instalação em `~/.codex/skills/gerente/` antes de escolher a versão. Incorpore as regras pertinentes ao `AGENTS.md` já em uso.

O catálogo identifica as skills do sistema, as dos plugins da OpenAI e os servidores MCP encontrados. Refaça as conexões necessárias no próprio cliente. A lista registra o ambiente observado, sem garantia de acesso em outra conta. O modelo principal, a política de aprovação, o sandbox e a confiança por projeto continuam sob controle da instalação local.

## Skills de Matt Pocock

O kit incorpora as 27 skills do [manifesto 1.3.2](https://github.com/mattpocock/skills/tree/6634aff3416b6cd9cc6ac825ab68349096ff35eb), com a [licença MIT](skills/LICENSE.mattpocock).
O campo `mattpocock.skills` do [catálogo](catalog.toml) contém os nomes.
As pastas de engenharia e produtividade foram reunidas em `skills/<nome>/`.
O exemplo de troca de cliente em `ask-matt/PHASE-BOUNDARIES.md` usa nomes
genéricos. As políticas de invocação ficam em `adapters/codex/skills/` e
acompanham os perfis Codex e Herdr. Os pacotes incluem uma licença por pasta.

Durante a instalação, uma entrada `mattpocock-skills@mattpocock` na tabela
`plugins` do Codex tem precedência, inclusive quando desativada. Uma pasta
local de mesmo nome sem a licença correspondente é preservada. A exportação
para outra máquina sempre inclui o conjunto completo. Para atualizar, confira
os arquivos publicados no manifesto da nova versão, os créditos, a licença
e a revisão registrada no catálogo. Evite importar o cache inteiro.

## OpenCode

O perfil `opencode` reúne as regras de trabalho e [as instruções do Jev](adapters/opencode/jev.md) para comparação com `~/.config/opencode/AGENTS.md`. Essas instruções mencionam uma API experimental usada na versão 2.2.5. A CLI encontrada estava na versão 2.6.4. Confira a disponibilidade antes de uma consulta externa. O [atalho opencode2](adapters/opencode/opencode2) espera o executável `opencode` no mesmo diretório.

O [provedor Qwen](adapters/opencode/qwen-provider.json) é um fragmento para `providers.local` da configuração do OpenCode. O [seletor do projeto](adapters/opencode/qwen-project.json) usa `local/qwen`. O servidor deve estar escutando em `127.0.0.1:18080` ou a URL deve ser adaptada. Veja a [CLI local](tools/qwen/README.md). O modelo, o servidor e o ambiente virtual ficam fora do Git.

## Herdr

A automação original integra o Codex principal, o OpenCode e perfis específicos de auxiliares. Use o perfil `herdr` quando esse for o ambiente desejado. Para coordenação manual, a skill portátil basta.

| Saída em `dist/herdr/` | Uso no ambiente de origem |
| --- | --- |
| `skills/gerente/` | Skill completa com scripts, testes e [procedimento do Herdr](adapters/herdr/gerente/HERDR.md) |
| `bin/herdr-delegate` | Executável em `~/.local/bin/herdr-delegate`, junto de `hc`. Usa `/usr/bin/zsh` |
| `profiles/*.config.toml` | Perfis em `CODEX_HOME` ou `~/.codex/`, correspondentes aos modelos verificados pelo lançador |
| `codex.zsh` | Trecho pessoal de `~/.zshenv` que envolve a chamada do Codex somente dentro do Herdr |
| `AGENTS.md` | Instruções compartilhadas para combinar com as já existentes |

O menu local chama `codex --no-daemon`. O trecho de Zsh também configura instruções de delegação. Revise a função antes de combiná-la com outra definição de `codex`. As [preferências visuais](adapters/herdr/settings.json) ficam à parte. Layouts, mods de fábrica e estado das janelas são geridos pelo aplicativo.

Defina `GERENTE_DIR` com o caminho absoluto de `skills/gerente` do pacote completo ao usar os exemplos das referências. Execute o lançador na raiz do projeto de destino. Os perfis são específicos da conta de origem. Confirme disponibilidade, orçamento e autorização antes de qualquer delegação. Uma exportação não concede permissão para abrir agentes ou consumir uma assinatura.
