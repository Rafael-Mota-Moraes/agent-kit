# Agent Kit

Uma fonte em Markdown para as instruções e skills que uso em diferentes assistentes. As integrações com CLIs, modelos, assinaturas e ambiente gráfico ficam separadas. A [skill gerente](skills/gerente/SKILL.md) funciona até numa conversa sem acesso ao terminal, dentro das capacidades dessa conversa.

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

A primeira suíte cobre catálogo, pacotes, links e preservação do destino. A segunda usa PyYAML, Git local e simuladores dos clientes em Linux. Não exige inferência.
